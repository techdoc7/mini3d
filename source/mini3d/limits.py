"""Per-call deadlines, process memory measurement, and isolated worker limits."""

from __future__ import annotations

import sys
import time
from functools import cache
from collections.abc import Callable

DEFAULT_BUDGET = 1_000_000_000
DEFAULT_TIMEOUT = 30.0


@cache
def _windows_counter() -> Callable[[], tuple[int, int]]:
    import ctypes as c
    from ctypes import wintypes as w

    class Counters(c.Structure):
        _fields_ = [('cb', w.DWORD), ('faults', w.DWORD), ('peak', c.c_size_t), ('rss', c.c_size_t),
                    ('other', c.c_size_t * 6)]

    process = c.windll.kernel32.GetCurrentProcess
    process.restype = w.HANDLE
    read = c.windll.psapi.GetProcessMemoryInfo
    read.argtypes = [w.HANDLE, c.POINTER(Counters), w.DWORD]

    def sample() -> tuple[int, int]:
        counters = Counters()
        counters.cb = c.sizeof(counters)
        if not read(process(), c.byref(counters), counters.cb):
            raise c.WinError()
        return counters.rss, counters.peak

    return sample


def memory_usage() -> tuple[int | None, int]:
    """Return current and peak resident bytes. E.g. ``rss, peak = memory_usage()``."""
    if sys.platform == 'win32':
        return _windows_counter()()
    if sys.platform.startswith('linux'):
        with open('/proc/self/status', encoding='ascii') as file:
            sizes = {row.split(':')[0]: int(row.split()[1]) * 1024 for row in file
                     if row.startswith(('VmRSS:', 'VmHWM:'))}
        return sizes['VmRSS'], sizes['VmHWM']
    import resource

    factor = 1 if sys.platform == 'darwin' else 1024
    return None, resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * factor


class Guard:
    """One deadline and memory ceiling across a transaction. E.g. ``Guard(1_000_000_000, 30).require(1024)``."""

    def __init__(self, budget: int, seconds: float) -> None:
        """Start the clock immediately. E.g. ``Guard(200_000_000, 5)``."""
        self.budget = budget
        self.end = time.monotonic() + seconds
        self.retained_bytes = 0

    def remaining(self) -> float:
        """Seconds left, raising at expiry. E.g. ``guard.remaining()`` before starting a worker."""
        left = self.end - time.monotonic()
        if left <= 0:
            raise TimeoutError('Operation timed out. Split the batch, reduce tessellation, or raise timeout_seconds.')
        return left

    def require(self, extra: int) -> int:
        """Reserve against current process RSS; return headroom. E.g. ``guard.require(8_000_000)``."""
        self.remaining()
        current, peak = memory_usage()
        base = max(current if current is not None else peak, self.retained_bytes)
        if base + extra > self.budget:
            raise MemoryError(f'Memory budget exceeded: estimated {base + extra:,} bytes, limit {self.budget:,}. '
                              'Use fewer segments/rings, split the batch, or increase memory_budget_bytes.')
        return self.budget - base


def _limit_windows_worker(cap: int) -> None:
    import ctypes as c
    from ctypes import wintypes as w

    class BasicLimits(c.Structure):
        _fields_ = [('times', c.c_int64 * 2), ('flags', w.DWORD), ('min_ws', c.c_size_t),
                    ('max_ws', c.c_size_t), ('active', w.DWORD), ('affinity', c.c_size_t),
                    ('priority', w.DWORD), ('scheduling', w.DWORD)]

    class ExtendedLimits(c.Structure):
        _fields_ = [('basic', BasicLimits), ('io', c.c_uint64 * 6), ('process_memory', c.c_size_t),
                    ('job_memory', c.c_size_t), ('peak_process', c.c_size_t), ('peak_job', c.c_size_t)]

    kernel = c.windll.kernel32
    kernel.CreateJobObjectW.restype = w.HANDLE
    kernel.SetInformationJobObject.argtypes = [w.HANDLE, c.c_int, c.c_void_p, w.DWORD]
    kernel.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
    kernel.GetCurrentProcess.restype = w.HANDLE
    limits = ExtendedLimits()
    limits.basic.flags = 0x100  # JOB_OBJECT_LIMIT_PROCESS_MEMORY (committed bytes)
    limits.process_memory = cap
    job = kernel.CreateJobObjectW(None, None)
    if not job or not kernel.SetInformationJobObject(job, 9, c.byref(limits), c.sizeof(limits)):
        raise c.WinError()
    if not kernel.AssignProcessToJobObject(job, kernel.GetCurrentProcess()):
        raise c.WinError()
    # The worker keeps this handle until exit. The host process is never put in a job.


def limit_worker(cap: int) -> None:
    """Install a native allocation ceiling in a disposable worker. E.g. ``limit_worker(200_000_000)``."""
    if sys.platform == 'win32':
        _limit_windows_worker(cap)
    else:
        import resource

        soft, hard = resource.getrlimit(resource.RLIMIT_AS)
        allowed = min([cap] + [n for n in (soft, hard) if n != resource.RLIM_INFINITY])
        resource.setrlimit(resource.RLIMIT_AS, (allowed, hard))
