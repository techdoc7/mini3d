"""Installed benchmark and end-to-end smoke test for the normal scene entry points."""

from __future__ import annotations

from .limits import memory_usage
from .scene import Session
from .scene.session import _report


def _checked(result: dict) -> dict:
    if not result['ok']:
        raise ValueError(result['errors'][0])
    return result


def benchmark(session: Session, scenario: str = 'normal') -> dict:
    """Measure build, render and inspect in the installed runtime. E.g. ``benchmark(Session())``."""
    import platform
    import time
    from importlib.metadata import PackageNotFoundError, distribution

    idle, _ = memory_usage()
    installed = {}
    for name in ('mini3d', 'numpy'):
        try:
            dist = distribution(name)
        except PackageNotFoundError:
            installed[name] = None
        else:
            installed[name] = sum(path.stat().st_size for record in dist.files or () if (path := dist.locate_file(record)).is_file())
    segments, sides = (384, 128) if scenario == 'normal' else (512, 256)
    ops = [{'op': 'create_torus', 'name': 'benchmark', 'major_radius': 6, 'minor_radius': 2,
            'segments': segments, 'sides': sides}]
    timings, peaks = {}, {}
    try:
        start = time.perf_counter()
        build = _checked(session.replay(ops))
        timings['build'] = 1000 * (time.perf_counter() - start)
        start = time.perf_counter()
        preview = _checked(session.render())
        timings['render'] = 1000 * (time.perf_counter() - start)
        start = time.perf_counter()
        inspection = _checked(session.inspect('benchmark'))
        timings['inspect'] = 1000 * (time.perf_counter() - start)
        for name, report in [('build', build), ('render', preview), ('inspect', inspection)]:
            peaks[name] = report['worker_peak_bytes']
    except ValueError as exc:
        return _report('Benchmark failed.', 'Use the normal workload or review the host budget.', error=str(exc))
    _, host_peak = memory_usage()
    result = _report(f"512 px render of {preview['faces']:,} triangles took {timings['render'] / 1000:.2f} s.",
                     'Compare the same scenario and platform when measuring changes.', warnings=preview['warnings'])
    result.update(scenario=scenario, python=platform.python_version(), platform=platform.platform(), installed_bytes=installed,
                  idle_rss_bytes=idle, host_peak_bytes=host_peak, worker_peak_bytes=peaks, wall_ms=timings,
                  peak_upper_bound_bytes=host_peak + max(peaks.values()), faces=preview['faces'],
                  preview_faces=preview['preview_faces'], preview_lod=preview['preview_lod'],
                  intersection_search_complete=preview['intersection_search_complete'])
    return result


def selftest(session: Session) -> dict:
    """Run the build/render/inspect/repair/export loop. E.g. ``selftest(Session())['ok']``."""
    import base64
    import json
    import struct
    from pathlib import Path
    from tempfile import TemporaryDirectory

    vertices = [[-1, -1.5, -2], [1, -1.5, -2], [1, 1.5, -2], [-1, 1.5, -2],
                [-1, -1.5, 2], [1, -1.5, 2], [1, 1.5, 2], [-1, 1.5, 2]]
    faces = [[0, 3, 2], [0, 2, 1], [4, 6, 7], [0, 1, 5], [0, 5, 4], [1, 2, 6], [1, 6, 5],
             [2, 3, 7], [2, 7, 6], [3, 0, 4], [3, 4, 7]]
    try:
        _checked(session.replay([{'op': 'create_mesh', 'name': 'housing', 'vertices': vertices, 'faces': faces}]))
        first = _checked(session.render(size=128))
        before = _checked(session.inspect('housing', 'full'))
        repair = _checked(session.repair('housing'))
        after = _checked(session.inspect('housing', 'full'))
        final = _checked(session.render(size=128))
        if before['watertight'] or not after['watertight'] or after['volume'] != 24 or after['issue_count']:
            raise ValueError('Housing measurements did not match the repair fixture.')
        a, b = (base64.b64decode(r['image']['data'], validate=True) for r in (first, final))
        if a == b or not all(png.startswith(b'\x89PNG\r\n\x1a\n') for png in (a, b)):
            raise ValueError('Before and after PNGs did not match the expected behavior.')
        with TemporaryDirectory(prefix='mini3d-selftest-', dir=session._workspace) as temp:
            root = Path(temp)
            saved = _checked(session.export(path=f'{root.name}/housing.glb', target='housing'))
            data = (root / 'housing.glb').read_bytes()
            magic, version, total, n, kind = struct.unpack_from('<4sIII4s', data)
            document = json.loads(data[20:20 + n])
            if (magic, version, total, kind) != (b'glTF', 2, len(data), b'JSON') or document['accessors'][1]['count'] != 36:
                raise ValueError('The exported GLB has an inconsistent header or triangle count.')
    except (ValueError, OSError, struct.error, KeyError, IndexError) as exc:
        return _report('End-to-end self-test failed.', 'Check the reported stage and rerun selftest.', error=str(exc))
    result = _report('Build → render → inspect → repair → export passed: 12 triangles, watertight, 24 mm³.',
                     'Use docs workflow to reproduce this with your own model.')
    result.update(faces_before=before['faces'], faces_after=after['faces'], volume=after['volume'],
                  issues_before=before['issue_count'], issues_after=after['issue_count'],
                  repairs=repair['repairs'], png_bytes=len(b), glb_bytes=saved['bytes'])
    return result
