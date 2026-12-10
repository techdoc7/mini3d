"""Measure the installed modifier workflow. Example: python -m benchmarks.m8 --gallery."""

from __future__ import annotations

import argparse
import base64
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def collar_ops() -> list[dict]:
    """Read the published collar operations. E.g. ``session.apply_ops(collar_ops())``."""
    docs = (ROOT / 'docs/WORKFLOWS.md').read_text(encoding='utf-8').split('## Refine a grooved collar', 1)[1]
    return json.loads(re.search(r'```json\n(.*?)\n```', docs, re.S).group(1))


def _checked(report: dict) -> dict:
    if not report['ok']:
        raise RuntimeError(report['errors'])
    return report


def _main() -> None:
    from importlib.metadata import PackageNotFoundError, distribution
    from mini3d.limits import memory_usage
    from mini3d.scene import Session

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--gallery', action='store_true', help='regenerate the collar contact-sheet fixture')
    parser.add_argument('--scenario', choices=('collar', 'large'), default='collar')
    args = parser.parse_args()
    if args.gallery and args.scenario != 'collar':
        parser.error('--gallery uses the collar scenario')
    session = Session()
    idle, _ = memory_usage()
    numpy_at_idle = 'numpy' in sys.modules
    if args.scenario == 'collar':
        name = 'collar'
        ops = collar_ops()
        seed, modifiers = ops[:2], ops[2:]
    else:
        name = 'ring'
        seed = [{'op': 'create_torus', 'name': name, 'major_radius': 6, 'minor_radius': 2, 'segments': 128, 'sides': 64}]
        modifiers = [{'op': 'subdivide', 'target': name, 'levels': 2},
                     {'op': 'smooth', 'target': name, 'method': 'taubin', 'iterations': 2, 'strength': .4},
                     {'op': 'simplify', 'target': name, 'target_faces': 65_536}]
    _checked(session.apply_ops(seed))
    mesh = session.scene.objects[name].mesh
    result = {'scenario': args.scenario, 'source_faces': len(mesh.faces), 'source_volume': mesh.volume(), 'idle_rss_bytes': idle,
              'numpy_at_idle': numpy_at_idle, 'operations': {}}
    for op in modifiers:
        start = time.perf_counter()
        applied = _checked(session.apply_ops([op]))
        elapsed = time.perf_counter() - start
        _, host = memory_usage()
        mesh = session.scene.objects[name].mesh
        result['operations'][op['op']] = {'faces': len(mesh.faces), 'volume': mesh.volume(), 'wall_ms': elapsed*1000,
            'host_peak_bytes': host, 'worker_peak_bytes': applied['worker_peak_bytes'],
            'peak_upper_bound_bytes': host + applied['worker_peak_bytes']}
    start = time.perf_counter()
    checked = _checked(session.inspect(name, 'full'))
    measured = time.perf_counter()
    rendered = _checked(session.render(focus=name))
    done = time.perf_counter()
    result.update(volume=checked['volume'], bbox=checked['bbox'], issue_count=checked['issue_count'],
                  watertight=checked['watertight'], complete=checked['objects'][0]['checks']['self_intersections']['complete'],
                  inspect_ms=1000*(measured-start), render_ms=1000*(done-measured))
    if not checked['watertight'] or checked['faces'] != modifiers[-1]['target_faces'] or checked['issue_count']:
        raise RuntimeError(f'Unexpected {name} inspection: {checked["objects"][0]}')
    if args.gallery:
        (ROOT / 'docs/images/m8-collar.png').write_bytes(base64.b64decode(rendered['image']['data'], validate=True))
    sizes = {}
    for name in ('mini3d', 'numpy'):
        try:
            dist = distribution(name)
        except PackageNotFoundError:
            continue
        sizes[name] = sum(p.stat().st_size for item in dist.files or () if (p := dist.locate_file(item)).is_file())
    result['installed_bytes'] = sizes
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    _main()
