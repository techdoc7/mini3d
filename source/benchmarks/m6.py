"""Measure and render the M6 workflows, e.g. python -m benchmarks.m6 --gallery."""

from __future__ import annotations

import argparse
import base64
import json
import math
import re
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from mini3d.scene import Session

ROOT = Path(__file__).resolve().parents[1]
EXPECTED_VOLUME = 14688 - 2 * 6 * (24 / 2 * 9 * math.sin(math.tau / 24))


def _recipe(heading: str) -> list[dict]:
    docs = (ROOT / 'docs/WORKFLOWS.md').read_text(encoding='utf-8').split(heading, 1)[1]
    return json.loads(re.search(r'```json\n(.*?)\n```', docs, re.S).group(1))


def _checked(report: dict) -> dict:
    if not report['ok']:
        raise RuntimeError(report['errors'])
    return report


def bracket_session(backend: str = 'builtin') -> tuple[Session, dict]:
    """Run the published bracket recipe. E.g. ``session, report = bracket_session()``."""
    from mini3d.scene import Session

    scene = Session()
    ops = _recipe('## Mechanical bracket')
    for item in ops:
        if item['op'] == 'boolean':
            item['backend'] = backend
    return scene, _checked(scene.apply_ops(ops))


def _main() -> None:
    from importlib.metadata import PackageNotFoundError, distribution
    from mini3d.limits import memory_usage

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--backend', choices=('auto', 'builtin', 'manifold3d'), default='builtin')
    parser.add_argument('--gallery', action='store_true', help='generate the two documentation PNGs')
    args = parser.parse_args()
    idle, _ = memory_usage()
    lazy = not {'numpy', 'manifold3d'}.intersection(sys.modules)
    start = time.perf_counter()
    scene, applied = bracket_session(args.backend)
    built = time.perf_counter()
    report = _checked(scene.inspect('bracket', 'full'))
    inspected = time.perf_counter()
    image = _checked(scene.render())
    rendered = time.perf_counter()
    if not report['watertight'] or not math.isclose(report['volume'], EXPECTED_VOLUME, rel_tol=2e-6):
        raise RuntimeError('Bracket measurements differ from the expected solid')
    _, peak = memory_usage()
    workers = {name: r['worker_peak_bytes'] for name, r in [('build', applied), ('inspect', report), ('render', image)]}
    sizes = {}
    for name in ('mini3d', 'numpy', 'manifold3d'):
        try:
            dist = distribution(name)
        except PackageNotFoundError:
            continue
        sizes[name] = sum(p.stat().st_size for item in dist.files or () if (p := dist.locate_file(item)).is_file())
    print(json.dumps({'backends': applied['boolean_backends'], 'faces': report['faces'], 'bbox': report['bbox'],
                      'volume': report['volume'], 'area': report['surface_area'], 'issues': report['issue_count'],
                      'lazy_at_idle': lazy, 'idle_rss_bytes': idle, 'host_peak_bytes': peak, 'worker_peak_bytes': workers,
                      'peak_upper_bound_bytes': peak + max(workers.values()), 'installed_bytes': sizes,
                      'wall_ms': {'build': 1000 * (built - start), 'inspect': 1000 * (inspected - built),
                                  'render': 1000 * (rendered - inspected)}}, indent=2))
    if args.gallery:
        (ROOT / 'docs/images/m6-bracket.png').write_bytes(base64.b64decode(image['image']['data']))
        from mini3d.scene import Session

        pattern = Session()
        _checked(pattern.apply_ops(_recipe('## Repeating pattern')))
        shown = _checked(pattern.render(highlight_issues=False))
        (ROOT / 'docs/images/m6-pattern.png').write_bytes(base64.b64decode(shown['image']['data']))


if __name__ == '__main__':
    _main()
