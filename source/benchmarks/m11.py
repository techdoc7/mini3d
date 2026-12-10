"""Measure the final recipe gallery and optionally save its JSON, PNG, and GLB files."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from base64 import b64decode
from contextlib import nullcontext
from importlib.metadata import PackageNotFoundError, distribution
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
RECIPES = {
    'mug': ('Revolve a coffee mug with a solid handle', 'mug'),
    'chair': ('Assemble a chair with tapered legs', 'chair'),
    'gear': ('Extrude a twelve-tooth gear', 'gear'),
    'creature': ('Blend an organic creature with SDFs', 'pup_mesh'),
}


def recipe(name: str) -> list[dict]:
    """Read one operation array from bundled help. E.g. ``session.apply_ops(recipe('mug'))``."""
    from mini3d.reference import help_text

    heading, _ = RECIPES[name]
    section = help_text('recipes').split(f'\n## {heading}\n', 1)[1].split('\n## ', 1)[0]
    return json.loads(re.search(r'```json\n(.*?)\n```', section, re.S).group(1))


def _measure(name: str, workspace: Path, *, save: bool, gallery: bool) -> dict:
    from mini3d.limits import memory_usage
    from mini3d.scene import Session

    _, target = RECIPES[name]
    session = Session(workspace=workspace)
    ops = recipe(name)
    reports, times, peaks = {}, {}, {}
    actions = {
        'build': lambda: session.apply_ops(ops),
        'inspect': lambda: session.inspect(target, level='full'),
        'render': lambda: session.render(focus=target),
        'export': lambda: session.export(path=f'{name}.glb', target=target),
    }
    for phase, action in actions.items():
        start = time.perf_counter()
        result = action()
        times[phase] = (time.perf_counter() - start) * 1000
        if not result['ok']:
            raise RuntimeError(f'{name} {phase}: {result["errors"]}')
        if phase == 'inspect' and (not result['watertight'] or result['issue_count'] or (result['volume'] or 0) <= 0):
            raise RuntimeError(f'{name} failed solid inspection: {result["warnings"]}')
        reports[phase], peaks[phase] = result, result['worker_peak_bytes']
    _, host = memory_usage()
    png = b64decode(reports['render']['image']['data'], validate=True)
    if save:
        (workspace / f'{name}.json').write_text(json.dumps(ops, indent=2) + '\n', encoding='utf-8', newline='\n')
        (workspace / f'{name}.png').write_bytes(png)
    if gallery and name != 'creature':
        (ROOT / 'docs/images' / f'm11-{name}.png').write_bytes(png)
    data = reports['inspect']
    return {'objects': len(data['objects']), 'vertices': data['vertices'], 'faces': data['faces'],
            'bbox': data['bbox'], 'volume': data['volume'], 'watertight': data['watertight'],
            'issue_count': data['issue_count'],
            'intersection_search_complete': all(o['checks']['self_intersections']['complete'] for o in data['objects']),
            'glb_bytes': reports['export']['bytes'], 'wall_ms': times, 'worker_peak_bytes': peaks,
            'host_peak_bytes': host, 'peak_upper_bound_bytes': host + max(peaks.values())}


def _main() -> None:
    from mini3d.limits import memory_usage
    from mini3d.scene import Session

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, help='save the four standalone recipes, renders, and GLBs in this directory')
    parser.add_argument('--gallery', action='store_true', help='update the three new reference PNGs under docs/images')
    args = parser.parse_args()
    scratch = Path(os.environ['LOCALAPPDATA']) / 'Temp/opencode' if 'LOCALAPPDATA' in os.environ else None
    scratch = scratch if scratch is not None and scratch.is_dir() else None
    output = nullcontext(args.output) if args.output is not None else TemporaryDirectory(prefix='mini3d-m11-', dir=scratch)
    with output as directory:
        workspace = Path(directory).resolve()
        workspace.mkdir(parents=True, exist_ok=True)
        idle_session = Session(workspace=workspace)
        idle, _ = memory_usage()
        del idle_session
        data = {'idle_rss_bytes': idle, 'numpy_at_idle': 'numpy' in sys.modules}
        data['recipes'] = {name: _measure(name, workspace, save=args.output is not None, gallery=args.gallery)
                           for name in RECIPES}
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
