"""Portable relative paths, no-follow reads, and same-directory atomic publication."""

from __future__ import annotations

import os
import secrets
import stat
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from .jsonio import JSON_HEAP_FACTOR, MAX_JSON_BYTES, decode_json
from .limits import Guard
from .registry import PATH_LIMIT

_CHUNK = 256 * 1024
_FORBIDDEN = frozenset('<>:"|?*')
_DEVICES = {'CON', 'PRN', 'AUX', 'NUL', 'CONIN$', 'CONOUT$', 'CLOCK$'} | {
    stem + suffix for stem in ('COM', 'LPT') for suffix in '123456789¹²³'}


def _path_parts(value: str) -> tuple[str, ...]:
    if type(value) is not str or not 0 < len(value) <= PATH_LIMIT:
        raise ValueError(f'Use a workspace-relative path of 1 to {PATH_LIMIT} characters.')
    parts = value.replace('\\', '/').split('/')
    for part in parts:
        if (not part or part in ('.', '..') or part[-1] in ' .' or part.split('.')[0].rstrip().upper() in _DEVICES
                or any(c in _FORBIDDEN or ord(c) < 32 or 0xD800 <= ord(c) <= 0xDFFF for c in part)):
            raise ValueError('Unsafe path. Use a relative workspace path without traversal, device names, or special characters.')
    return tuple(parts)


@contextmanager
def _win_handle(path: Path, *, directory: bool) -> Iterator[int]:
    import ctypes as c
    from ctypes import wintypes as w

    api = c.WinDLL('kernel32', use_last_error=True)
    api.CreateFileW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID, w.DWORD, w.DWORD, w.HANDLE]
    api.CreateFileW.restype = w.HANDLE
    api.CloseHandle.argtypes = [w.HANDLE]
    api.GetFileInformationByHandleEx.argtypes = [w.HANDLE, c.c_int, w.LPVOID, w.DWORD]
    api.GetFileType.argtypes = [w.HANDLE]
    # Open the component itself and keep a read-sharing handle during the operation.
    # The flags are OPEN_REPARSE_POINT and BACKUP_SEMANTICS (needed for directories).
    handle = api.CreateFileW(str(path), 0x80 if directory else 0x80000000, 1, None, 3, 0x02200000, None)
    if handle == c.c_void_p(-1).value:
        raise c.WinError(c.get_last_error())
    try:
        info = (w.DWORD * 2)()  # FILE_ATTRIBUTE_TAG_INFO (attributes and reparse tag)
        if not api.GetFileInformationByHandleEx(handle, 9, c.byref(info), c.sizeof(info)):
            raise c.WinError(c.get_last_error())
        if info[0] & 0x400 or bool(info[0] & 0x10) != directory or api.GetFileType(handle) != 1:
            raise ValueError('Workspace paths must use regular files and directories, without links or reparse points.')
        yield handle
    finally:
        api.CloseHandle(handle)


@dataclass(slots=True)
class _Directory:
    path: Path
    fd: int | None

    def _name(self, leaf: str) -> str | Path:
        return self.path / leaf if self.fd is None else leaf

    def _check_file(self, leaf: str) -> None:
        try:
            status = os.stat(self._name(leaf), dir_fd=self.fd, follow_symlinks=False)
        except FileNotFoundError:
            return
        if not stat.S_ISREG(status.st_mode) or getattr(status, 'st_file_attributes', 0) & 0x400 or status.st_nlink != 1:
            raise ValueError('Output must be a regular, unlinked workspace file. Choose a different path.')

    @contextmanager
    def _input(self, leaf: str) -> Iterator[BinaryIO]:
        if self.fd is None:
            import ctypes as c
            import msvcrt
            from ctypes import wintypes as w

            # Give Python a duplicate so the verified handle remains owned by its context.
            with _win_handle(self.path / leaf, directory=False) as handle:
                kernel = c.WinDLL('kernel32', use_last_error=True)
                kernel.GetCurrentProcess.restype = w.HANDLE
                kernel.DuplicateHandle.argtypes = [w.HANDLE, w.HANDLE, w.HANDLE, c.POINTER(w.HANDLE), w.DWORD, w.BOOL, w.DWORD]
                kernel.CloseHandle.argtypes = [w.HANDLE]
                process = kernel.GetCurrentProcess()
                result = w.HANDLE()
                if not kernel.DuplicateHandle(process, handle, process, c.byref(result), 0, False, 2):
                    raise c.WinError(c.get_last_error())
                try:
                    fd = msvcrt.open_osfhandle(result.value, os.O_RDONLY | os.O_BINARY)
                except OSError:
                    kernel.CloseHandle(result)
                    raise
        else:
            fd = os.open(leaf, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=self.fd)
        with os.fdopen(fd, 'rb') as inp:
            status = os.fstat(inp.fileno())
            if not stat.S_ISREG(status.st_mode) or status.st_nlink != 1:
                raise ValueError('Input must be a regular workspace file, without hard links.')
            yield inp


class Workspace:
    """Restrict file access to an existing directory. E.g. ``Workspace('.')``."""

    def __init__(self, root: str | Path) -> None:
        """Use a trusted, host-supplied root. E.g. ``Workspace('/home/user/models')``."""
        self.root = Path(root).resolve(strict=True)
        if not self.root.is_dir():
            raise ValueError('Workspace must be an existing directory.')

    @contextmanager
    def _parent(self, path: str) -> Iterator[tuple[_Directory, str]]:
        *parents, leaf = _path_parts(path)
        current = self.root
        with ExitStack() as stack:
            if os.name == 'nt':
                stack.enter_context(_win_handle(current, directory=True))
                for part in parents:
                    current /= part
                    stack.enter_context(_win_handle(current, directory=True))
                fd = None
            else:
                flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
                fd = os.open(current, flags)
                stack.callback(os.close, fd)
                for part in parents:
                    fd = os.open(part, flags, dir_fd=fd)
                    stack.callback(os.close, fd)
            yield _Directory(current, fd), leaf

    def check_output(self, path: str) -> None:
        """Preflight a destination before heavy work. E.g. ``workspace.check_output('preview.png')``."""
        with self._parent(path) as (directory, leaf):
            directory._check_file(leaf)

    def read_input(self, path: str, guard: Guard, *, limit: int, label: str, heap_factor: int = 1) -> bytes:
        """Capture a bounded regular file. E.g. ``workspace.read_input('part.obj', guard, limit=24000000, label='Mesh')``."""
        with self._parent(path) as (directory, leaf), directory._input(leaf) as file:
            before = os.fstat(file.fileno())
            size = before.st_size
            if size > limit:
                raise ValueError(f'{label} file exceeds {limit:,} bytes. Split the input into smaller files.')
            guard.require(heap_factor * size + _CHUNK)
            data = file.read(size + 1)
            after = os.fstat(file.fileno())
            if len(data) != size or after.st_size != size or after.st_mtime_ns != before.st_mtime_ns:
                raise ValueError(f'{label} file changed while reading. Retry with a stable input file.')
        guard.remaining()
        return data

    def read_json(self, path: str, guard: Guard) -> object:
        """Load a bounded local JSON file. E.g. ``workspace.read_json('ops.json', guard)``."""
        data = self.read_input(path, guard, limit=MAX_JSON_BYTES, label='JSON', heap_factor=JSON_HEAP_FACTOR)
        document = decode_json(data)
        guard.require(0)
        return document

    def write(self, path: str, source: BinaryIO, size: int, guard: Guard) -> None:
        """Copy exactly size bytes, replacing the destination atomically. E.g. ``workspace.write('part.glb', file, size, guard)``."""
        if type(size) is not int or size < 0:
            raise ValueError('Output length must be a nonnegative byte count.')
        guard.require(2 * _CHUNK)
        with self._parent(path) as (directory, leaf):
            directory._check_file(leaf)
            scratch = directory._name('.mini3d-' + secrets.token_hex(12))
            dest = directory._name(leaf)
            fd = os.open(scratch, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, 'O_BINARY', 0), 0o600, dir_fd=directory.fd)
            committed = False
            try:
                with os.fdopen(fd, 'wb') as file:
                    left = size
                    while left:
                        guard.remaining()
                        data = source.read(min(_CHUNK, left))
                        if not data:
                            raise ValueError('Incomplete output; the existing destination was kept. Retry the call.')
                        file.write(data)
                        left -= len(data)
                guard.remaining()
                directory._check_file(leaf)
                os.replace(scratch, dest, src_dir_fd=directory.fd, dst_dir_fd=directory.fd)
                committed = True
            finally:
                if not committed:
                    os.unlink(scratch, dir_fd=directory.fd)
