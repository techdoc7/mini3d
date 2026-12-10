"""Measure the SDF workflow. Example: python -m benchmarks.m9 --scenario creature --gallery."""

from __future__ import annotations

import argparse
import base64
import json
import re
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from mini3d.scene import Session

ROOT = Path(__file__).resolve().parents[1]


def pup_ops() -> list[dict]:
    """Read the published organic creature recipe. E.g. ``session.apply_ops(pup_ops())``."""
    docs = (ROOT / 'docs/WORKFLOWS.md').read_text(encoding='utf-8').split('## Blend an organic creature', 1)[1]
    return json.loads(re.search(r'```json\n(.*?)\n```', docs, re.S).group(1))


def _checked(result: dict) -> dict:
    if not result['ok']:
        raise RuntimeError(result['errors'])
    return result


def _mesh(session: Session, operation: dict, *, render: bool = True) -> tuple[dict, bytes | None]:
    from mini3d.limits import memory_usage

    name = operation['name']
    start = time.perf_counter()
    made = _checked(session.apply_ops([operation]))
    built = time.perf_counter()
    _, host = memory_usage()
    inspected = _checked(session.inspect(name, 'full'))
    observed = time.perf_counter()
    drawing = _checked(session.render(focus=name)) if render else None
    drawn = time.perf_counter()
    if not inspected['watertight'] or inspected['issue_count'] or inspected['objects'][0]['components'] != 1:
        raise RuntimeError(f'Unexpected {name} inspection: {inspected["objects"][0]}')
    info = {'resolution': operation['resolution'], 'faces': inspected['faces'], 'vertices': inspected['vertices'],
            'volume': inspected['volume'], 'bbox': inspected['bbox'], 'watertight': inspected['watertight'],
            'intersection_search_complete': inspected['objects'][0]['checks']['self_intersections']['complete'],
            'mesh_ms': (built-start)*1000, 'inspect_ms': (observed-built)*1000, 'render_ms': (drawn-observed)*1000 if render else None,
            'host_peak_bytes': host, 'mesh_worker_peak_bytes': made['worker_peak_bytes'],
            'peak_upper_bound_bytes': host + made['worker_peak_bytes']}
    return info, base64.b64decode(drawing['image']['data'], validate=True) if drawing is not None else None


def _main() -> None:
    from importlib.metadata import PackageNotFoundError, distribution
    from mini3d.limits import memory_usage
    from mini3d.scene import Session

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--gallery', action='store_true')
    parser.add_argument('--scenario', choices=('creature', 'large'), default='creature')
    args = parser.parse_args()
    if args.gallery and args.scenario != 'creature':
        parser.error('--gallery uses the creature scenario')
    session = Session()
    idle, _ = memory_usage()
    data = {'scenario': args.scenario, 'idle_rss_bytes': idle, 'numpy_at_idle': 'numpy' in sys.modules}
    if args.scenario == 'creature':
        ops = pup_ops()
        _checked(session.apply_ops(ops[:-1]))
        data['standard'], image = _mesh(session, ops[-1])
        data['fine'], _ = _mesh(session, {**ops[-1], 'name': 'pup_fine', 'resolution': [96,64,76]})
        if args.gallery:
            assert image is not None
            (ROOT / 'docs/images/m9-pup.png').write_bytes(image)
    else:
        _checked(session.apply_ops([{'op':'sdf_create','name':'ball_field','radius':1.5}]))
        data['grid_512'], _ = _mesh(session, {'op':'sdf_to_mesh','name':'ball','field':'ball_field','resolution':512,
            'bounds':{'min':[-12,-12,-12],'max':[12,12,12]},'chunk_size':32}, render=False)
    sizes = {}
    for name in ('mini3d', 'numpy'):
        try:
            dist = distribution(name)
        except PackageNotFoundError:
            continue
        sizes[name] = sum(path.stat().st_size for item in dist.files or () if (path := dist.locate_file(item)).is_file())
    data['installed_bytes'] = sizes
    print(json.dumps(data, indent=2))


if __name__ == '__main__':
    _main()
