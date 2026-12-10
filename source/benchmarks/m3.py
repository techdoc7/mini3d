"""Measure guarded inspection and repair: python benchmarks/m3.py --probe normal|max|idle."""

from __future__ import annotations

import sys
import time


def _probe(scenario: str, workspace: str) -> dict:
    start = time.perf_counter()
    from mini3d.limits import memory_usage
    from mini3d.scene import Session

    session = Session(workspace=workspace)
    elapsed = time.perf_counter() - start
    idle, _ = memory_usage()
    measured = {'session_import_and_init_ms': elapsed * 1000, 'idle_rss_bytes': idle,
                'numpy_at_idle': 'numpy' in sys.modules}
    if scenario == 'idle':
        return measured
    n, k = {'normal': (128, 64), 'max': (512, 256)}[scenario]
    built = session.apply_ops([{'op': 'create_torus', 'name': 'ring', 'major_radius': 6, 'minor_radius': 2,
                                'segments': n, 'sides': k}])
    if not built['ok']:
        raise RuntimeError(built['errors'])
    for label, action in [('summary', lambda: session.inspect('ring')), ('full', lambda: session.inspect('ring', 'full')),
                          ('repair', lambda: session.repair('ring'))]:
        start = time.perf_counter()
        report = action()
        elapsed = time.perf_counter() - start
        if not report['ok']:
            raise RuntimeError(report['errors'])
        current, peak = memory_usage()
        worker = report['worker_peak_bytes']
        measured[label] = {'wall_ms': elapsed * 1000, 'host_rss_bytes': current, 'host_peak_bytes': peak,
                           'worker_peak_bytes': worker, 'sum_of_peak_bytes': peak + worker}
        if label == 'full':
            measured[label].update(checks=report['objects'][0]['checks'], issue_count=report['issue_count'])
        if label == 'repair':
            measured[label]['changed'] = report['changed']
    measured.update(faces=session.scene.objects['ring'].shape.faces, units=session.scene.units)
    return measured


def _main() -> None:
    import argparse
    import importlib.metadata as metadata
    import json
    import platform

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--probe', choices=('idle', 'normal', 'max'), default='normal')
    parser.add_argument('--workspace', default='.')
    args = parser.parse_args()
    result = _probe(args.probe, args.workspace)
    sizes = {}
    for name in ('mini3d', 'numpy'):
        dist = metadata.distribution(name)
        sizes[name] = sum(path.stat().st_size for record in dist.files or () if (path := dist.locate_file(record)).is_file())
    print(json.dumps({'python': platform.python_version(), 'platform': platform.platform(),
                      'numpy': metadata.version('numpy'), 'installed_bytes': sizes, **result}, indent=2))


if __name__ == '__main__':
    _main()
