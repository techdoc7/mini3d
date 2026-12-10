"""Measure a runtime-only installation. Run: python benchmarks/m1.py. MB = 1,000,000 bytes."""

from __future__ import annotations

import sys
import time


def _memory() -> tuple[int | None, int]:
    """Return current and lifetime peak process RSS in bytes, including native allocations."""
    from mini3d.limits import memory_usage

    return memory_usage()


def _probe(scenario: str) -> dict:
    start = time.perf_counter()
    import mini3d
    package_ms = (time.perf_counter() - start) * 1000
    from mini3d.core import create_torus, transform
    from mini3d.export import encode_glb
    from mini3d.render import encode_png  # include the public PNG entry point in API idle

    api_ms = (time.perf_counter() - start) * 1000
    idle, peak = _memory()
    result = {'module': mini3d.__file__, 'package_import_ms': package_ms, 'api_import_ms': api_ms,
              'idle_rss_bytes': idle, 'peak_rss_bytes': peak, 'numpy_at_idle': 'numpy' in sys.modules}
    if scenario == 'idle':
        return result
    segments, sides = {'normal': (128, 64), 'max': (512, 256)}[scenario]
    before_numpy = time.perf_counter()
    import numpy  # time the lazy dependency separately from building geometry

    start = time.perf_counter()
    mesh = create_torus(6, 2, segments, sides)
    built = time.perf_counter()
    part = transform(mesh, move=[10, 20, 30], rotate=[15, 20, 25])
    moved = time.perf_counter()
    volume, area = part.volume(), part.surface_area()
    measured = time.perf_counter()
    data = encode_glb(part)
    exported = time.perf_counter()
    rss, peak = _memory()
    result.update(faces=len(part.faces), vertices=len(part.vertices), volume=volume, area=area,
                  glb_bytes=len(data), work_rss_bytes=rss, peak_rss_bytes=peak,
                  numpy_import_ms=(start - before_numpy) * 1000,
                  build_ms=(built - start) * 1000, transform_ms=(moved - built) * 1000,
                  measure_ms=(measured - moved) * 1000, glb_ms=(exported - measured) * 1000)
    return result


def _main() -> None:
    if len(sys.argv) == 3 and sys.argv[1] == '--probe' and sys.argv[2] in ('idle', 'normal', 'max'):
        result = _probe(sys.argv[2])
        import json

        print(json.dumps(result, allow_nan=False))
        return
    if len(sys.argv) != 1:
        raise SystemExit('Usage: python benchmarks/m1.py [--probe idle|normal|max]')

    import importlib.metadata as metadata
    import json
    import platform
    import statistics
    import subprocess
    from pathlib import Path

    def worker(scenario: str) -> dict:
        # -I ensures workers import the installed wheel, even with a checkout in cwd.
        command = [sys.executable, '-I', str(Path(__file__).resolve()), '--probe', scenario]
        return json.loads(subprocess.check_output(command, text=True, timeout=90))

    sizes = {}
    for name in ('mini3d', 'numpy'):
        dist = metadata.distribution(name)
        files = [dist.locate_file(record) for record in dist.files or ()]
        sizes[name] = sum(p.stat().st_size for p in files if p.is_file())
    samples = [worker('idle') for _ in range(5)]
    idle = {key: statistics.median(s[key] for s in samples) for key in ('package_import_ms', 'api_import_ms')}
    if samples[0]['idle_rss_bytes'] is not None:
        idle['idle_rss_bytes'] = statistics.median(s['idle_rss_bytes'] for s in samples)
    report = {'python': platform.python_version(), 'platform': platform.platform(), 'numpy': metadata.version('numpy'),
              'installed_bytes': sizes, 'total_installed_bytes': sum(sizes.values()), 'idle_median_5': idle,
              'normal': worker('normal'), 'max': worker('max')}
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == '__main__':
    _main()
