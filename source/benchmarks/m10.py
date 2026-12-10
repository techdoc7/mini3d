"""Measure the colored-console round trip or a 98,304-triangle import in the installed runtime."""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import sys
import time
from collections.abc import Callable
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from mini3d.scene import Session

ROOT = Path(__file__).resolve().parents[1]


def console_ops() -> list[dict]:
    """Read the published console recipe. E.g. ``session.apply_ops(console_ops())``."""
    docs = (ROOT / 'docs/WORKFLOWS.md').read_text(encoding='utf-8').split('## Color and round-trip a control console', 1)[1]
    return json.loads(re.search(r'```json\n(.*?)\n```', docs, re.S).group(1))


def _timed(action: Callable[[], dict]) -> tuple[dict, dict]:
    from mini3d.limits import memory_usage

    started = time.perf_counter()
    result = action()
    elapsed = (time.perf_counter() - started) * 1000
    if not result['ok']:
        raise RuntimeError(result['errors'])
    _, host = memory_usage()
    worker = result['worker_peak_bytes']
    return result, {'ms': elapsed, 'host_peak_bytes': host, 'worker_peak_bytes': worker,
                    'peak_upper_bound_bytes': host + worker}


def _console(session: Session, workspace: Path, *, gallery: bool) -> dict:
    from mini3d.scene import Session

    _, build = _timed(lambda: session.apply_ops(console_ops()))
    source, inspection = _timed(lambda: session.inspect(level='full'))
    if not source['watertight'] or source['issue_count']:
        raise RuntimeError('Console source failed full inspection.')
    view, render = _timed(lambda: session.render())
    export, export_stats = _timed(lambda: session.export(path='console.glb'))
    names = list(session.scene.objects)
    copied = Session(workspace=workspace, cache_entries=0)
    ops = [{'op': 'import_mesh', 'path': 'console.glb', 'name': name, 'node': name} for name in names]
    _, import_stats = _timed(lambda: copied.apply_ops(ops))
    restored, _ = _timed(lambda: copied.inspect(level='full'))
    if restored['objects'] != source['objects']:
        raise RuntimeError('Console geometry or materials changed during import.')
    (workspace / 'console.glb').unlink()
    _, replay = _timed(copied.rebuild)
    copied_view, _ = _timed(lambda: copied.render())
    if view['image'] != copied_view['image']:
        raise RuntimeError('The reimported console render differs from the original.')
    if gallery:
        (ROOT / 'docs/images/m10-console.png').write_bytes(base64.b64decode(view['image']['data'], validate=True))
    return {'objects': len(names), 'faces': source['faces'], 'volume': source['volume'], 'glb_bytes': export['bytes'],
            'build': build, 'inspect': inspection, 'render': render, 'export': export_stats, 'import': import_stats, 'rebuild': replay}


def _large(session: Session, workspace: Path) -> dict:
    from mini3d.scene import Session

    _timed(lambda: session.apply_ops([{'op': 'create_torus', 'name': 'ring', 'segments': 256, 'sides': 192}]))
    source, _ = _timed(lambda: session.inspect('ring'))
    stored, _ = _timed(lambda: session.export(path='ring.glb'))
    imported = Session(workspace=workspace)
    _, load = _timed(lambda: imported.apply_ops([{'op': 'import_mesh', 'name': 'ring', 'path': 'ring.glb'}]))
    restored, _ = _timed(lambda: imported.inspect('ring'))
    if not restored['watertight'] or restored['objects'] != source['objects']:
        raise RuntimeError('Large GLB did not preserve its mesh measurements.')
    return {'faces': restored['faces'], 'vertices': restored['vertices'], 'volume': restored['volume'],
            'glb_bytes': stored['bytes'], 'import': load}


def _main() -> None:
    from importlib.metadata import PackageNotFoundError, distribution

    from mini3d.limits import memory_usage
    from mini3d.scene import Session

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--scenario', choices=('console', 'large'), default='console')
    parser.add_argument('--gallery', action='store_true')
    args = parser.parse_args()
    if args.gallery and args.scenario != 'console':
        parser.error('--gallery uses the console scenario')
    scratch = Path(os.environ['LOCALAPPDATA']) / 'Temp/opencode' if 'LOCALAPPDATA' in os.environ else None
    with TemporaryDirectory(prefix='mini3d-m10-', dir=scratch if scratch is not None and scratch.is_dir() else None) as directory:
        workspace = Path(directory)
        session = Session(workspace=workspace)
        idle, _ = memory_usage()
        data = {'scenario': args.scenario, 'idle_rss_bytes': idle, 'numpy_at_idle': 'numpy' in sys.modules}
        result = _console(session, workspace, gallery=args.gallery) if args.scenario == 'console' else _large(session, workspace)
    sizes = {}
    for name in ('mini3d', 'numpy'):
        try:
            dist = distribution(name)
        except PackageNotFoundError:
            continue
        sizes[name] = sum(path.stat().st_size for item in dist.files or () if (path := dist.locate_file(item)).is_file())
    print(json.dumps({**data, **result, 'installed_bytes': sizes}, indent=2))


if __name__ == '__main__':
    _main()
