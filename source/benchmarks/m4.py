"""Measure the 512 px contact sheet through the guarded session API."""

from __future__ import annotations

import sys
import time


def _probe(scenario: str, workspace: str) -> dict:
    start = time.perf_counter()
    from mini3d.limits import memory_usage
    from mini3d.scene import Session

    session = Session(workspace=workspace)
    init_ms = 1000 * (time.perf_counter() - start)
    idle, _ = memory_usage()
    result = {'session_import_and_init_ms': init_ms, 'idle_rss_bytes': idle, 'numpy_at_idle': 'numpy' in sys.modules}
    if scenario == 'idle':
        return result
    segments, sides = {'normal': (384, 128), 'max': (512, 256)}[scenario]
    built = session.apply_ops([{'op': 'create_torus', 'name': 'spool', 'major_radius': 6, 'minor_radius': 2,
                                'segments': segments, 'sides': sides}])
    if not built['ok']:
        raise RuntimeError(built['errors'])
    for label, options in [('default', {}), ('wire_no_highlights', {'wireframe': True, 'highlight_issues': False})]:
        start = time.perf_counter()
        report = session.render(**options)
        elapsed = 1000 * (time.perf_counter() - start)
        if not report['ok']:
            raise RuntimeError(report['errors'])
        current, peak = memory_usage()
        worker = report['worker_peak_bytes']
        result[label] = {'wall_ms': elapsed, 'host_rss_bytes': current, 'host_peak_bytes': peak,
                         'worker_peak_bytes': worker, 'sum_of_peak_bytes': peak + worker,
                         'width': report['width'], 'source_faces': report['faces'], 'preview_faces': report['preview_faces'],
                         'preview_lod': report['preview_lod'], 'intersection_search_complete': report['intersection_search_complete'],
                         'base64_bytes': len(report['image']['data']), 'summary': report['summary']}
    return result


def _main() -> None:
    import argparse
    import importlib.metadata as metadata
    import json
    import platform

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--probe', choices=['idle', 'normal', 'max'], default='normal')
    parser.add_argument('--workspace', default='.')
    args = parser.parse_args()
    outcome = _probe(args.probe, args.workspace)
    sizes = {}
    for name in ('mini3d', 'numpy'):
        dist = metadata.distribution(name)
        sizes[name] = sum(path.stat().st_size for record in dist.files or () if (path := dist.locate_file(record)).is_file())
    print(json.dumps({'python': platform.python_version(), 'platform': platform.platform(),
                      'numpy': metadata.version('numpy'), 'installed_bytes': sizes, **outcome}, indent=2))


if __name__ == '__main__':
    _main()
