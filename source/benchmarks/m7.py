"""Build and measure the published M7 profiles. Example: python -m benchmarks.m7 --gallery."""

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


def recipe(heading: str) -> list[dict]:
    """Read the first operation block under a known recipe heading. E.g. ``recipe('## Revolve a hollow vase')``."""
    text = (ROOT / 'docs/WORKFLOWS.md').read_text(encoding='utf-8').split(heading, 1)[1]
    return json.loads(re.search(r'```json\n(.*?)\n```', text, re.S).group(1))


def _require(report: dict) -> dict:
    if not report['ok']:
        raise RuntimeError(report['errors'])
    return report


def vase_volume(ops: list[dict]) -> float:
    """Compute the lathe fixture's polygonal wedge volume analytically from the input section."""
    ring = ops[0]['points']
    first_moment = sum((a[0] + b[0]) * (a[0]*b[1] - a[1]*b[0]) for a, b in zip(ring, ring[1:] + ring[:1])) / 6
    n = ops[1]['segments']
    return abs(first_moment) * n * math.sin(math.tau / n)


def _model(heading: str, target: str) -> tuple[Session, dict, dict]:
    from mini3d.limits import memory_usage
    from mini3d.scene import Session

    s = Session()
    ops = recipe(heading)
    start = time.perf_counter()
    applied = _require(s.apply_ops(ops))
    built = time.perf_counter()
    measured = _require(s.inspect(target, level='full'))
    inspected = time.perf_counter()
    rendered = _require(s.render(focus=target))
    done = time.perf_counter()
    expected = vase_volume(ops) if target == 'vase' else (30 * 20 - 2 * 4 * 4) * 3
    part = measured if target == 'vase' else next(o for o in measured['objects'] if o['name'] == 'plate')
    if not measured['watertight'] or not math.isclose(part['volume'], expected, rel_tol=2e-6):
        raise RuntimeError('Profile workflow measurements did not match the expected solid')
    _, host = memory_usage()
    peaks = {name: r['worker_peak_bytes'] for name, r in [('build', applied), ('inspect', measured), ('render', rendered)]}
    info = {'faces': measured['faces'], 'bbox': measured['bbox'], 'volume': measured['volume'],
            'reference_part_volume': part['volume'], 'analytic_reference': expected,
            'surface_area': measured['surface_area'], 'issue_count': measured['issue_count'],
            'checks_complete': all(o['checks']['self_intersections']['complete'] for o in measured['objects']),
            'host_peak_bytes': host, 'worker_peak_bytes': peaks, 'peak_upper_bound_bytes': host + max(peaks.values()),
            'wall_ms': {'build': (built-start) * 1000, 'inspect': (inspected-built) * 1000, 'render': (done-inspected) * 1000}}
    return s, rendered, info


def _main() -> None:
    from importlib.metadata import PackageNotFoundError, distribution
    from mini3d.limits import memory_usage

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--gallery', action='store_true', help='write the two reference PNGs under docs/images')
    args = parser.parse_args()
    idle, _ = memory_usage()
    data = {'idle_rss_bytes': idle, 'numpy_at_idle': 'numpy' in sys.modules}
    for heading, target in [('## Revolve a hollow vase', 'vase'), ('## Extrude a mounting plate', 'mount')]:
        _, image, info = _model(heading, target)
        data[target] = info
        if args.gallery:
            png = base64.b64decode(image['image']['data'], validate=True)
            (ROOT / f'docs/images/m7-{target}.png').write_bytes(png)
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
