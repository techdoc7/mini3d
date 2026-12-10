"""Measure the installed scene session. Run the runtime venv's Python on benchmarks/m2.py."""

from __future__ import annotations

import sys
import time


def _probe(scenario: str) -> dict:
    start = time.perf_counter()
    from mini3d.scene import Session
    from mini3d.limits import memory_usage

    session = Session()
    init_ms = (time.perf_counter() - start) * 1000
    idle, _ = memory_usage()
    result = {'session_import_and_init_ms': init_ms, 'idle_rss_bytes': idle, 'numpy_at_idle': 'numpy' in sys.modules}
    if scenario == 'idle':
        return result
    segments, sides = {'normal': (128, 64), 'max': (512, 256)}[scenario]
    ops = [{'op': 'create_torus', 'name': 'left', 'major_radius': 6, 'minor_radius': 2, 'segments': segments, 'sides': sides},
           {'op': 'duplicate', 'target': 'left', 'name': 'right'},
           {'op': 'transform', 'target': 'right', 'move': [18, 0, 0]},
           {'op': 'group', 'name': 'pair', 'members': ['left', 'right']}]
    start = time.perf_counter()
    built = session.apply_ops(ops)
    applied = time.perf_counter()
    undo = session.history('undo')
    redo = session.history('redo')
    restored = time.perf_counter()
    fresh = session.rebuild()
    rebuilt = time.perf_counter()
    for response in (built, undo, redo, fresh):
        if not response['ok']:
            raise RuntimeError(response['errors'])
    current, host_peak = memory_usage()
    worker_peak = max(r['worker_peak_bytes'] for r in (built, undo, redo, fresh))
    result.update(faces=sum(obj.shape.faces for obj in session.scene.objects.values()), summary=built['summary'],
                  apply_ms=1000 * (applied - start), undo_redo_ms=1000 * (restored - applied),
                  rebuild_ms=1000 * (rebuilt - restored), cached_navigation_worker_bytes=undo['worker_peak_bytes'] + redo['worker_peak_bytes'],
                  work_rss_bytes=current, host_peak_bytes=host_peak, worker_peak_bytes=worker_peak,
                  sum_of_peak_bytes=host_peak + worker_peak)
    return result


def _main() -> None:
    if len(sys.argv) == 3 and sys.argv[1] == '--probe' and sys.argv[2] in ('idle', 'normal', 'max'):
        result = _probe(sys.argv[2])
        import json

        print(json.dumps(result, allow_nan=False))
        return
    if len(sys.argv) != 1:
        raise SystemExit('Usage: python benchmarks/m2.py [--probe idle|normal|max]')
    import importlib.metadata as metadata
    import json
    import platform
    import statistics
    import subprocess
    from pathlib import Path

    def run(scenario: str) -> dict:
        command = [sys.executable, '-I', str(Path(__file__).resolve()), '--probe', scenario]
        return json.loads(subprocess.check_output(command, text=True, timeout=120))

    sizes = {}
    for name in ('numpy', 'mini3d'):
        dist = metadata.distribution(name)
        paths = [dist.locate_file(record) for record in dist.files or ()]
        sizes[name] = sum(path.stat().st_size for path in paths if path.is_file())
    idle = [run('idle') for _ in range(5)]
    medians = {key: statistics.median(s[key] for s in idle) for key in ('session_import_and_init_ms', 'idle_rss_bytes')
               if idle[0][key] is not None}
    print(json.dumps({'python': platform.python_version(), 'platform': platform.platform(), 'numpy': metadata.version('numpy'),
                      'installed_bytes': sizes, 'idle_median_5': medians, 'normal': run('normal'), 'max': run('max')}, indent=2))


if __name__ == '__main__':
    _main()
