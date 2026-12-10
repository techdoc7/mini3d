"""Run the documented housing repair and generate its before/after projection."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def housing_pixels() -> tuple[np.ndarray, dict]:
    """Generate the documented before/after fixture. E.g. ``pixels, reports = housing_pixels()``."""
    import numpy as np
    from mini3d.scene import Session
    from .m1_gallery import _panel

    text = (ROOT / 'docs/WORKFLOWS.md').read_text(encoding='utf-8').split('## Inspect and repair a damaged housing', 1)[1]
    ops = json.loads(re.search(r'```json\n(.*?)\n```', text, re.S).group(1))
    s = Session()
    applied = s.apply_ops(ops)
    if not applied['ok']:
        raise RuntimeError(applied['errors'])
    before = s.scene.objects['housing'].mesh
    observed = s.inspect('housing', 'full')
    repaired = s.repair('housing')
    after = s.scene.objects['housing'].mesh
    checked = s.inspect('housing', 'full')
    for report in (observed, repaired, checked):
        if not report['ok']:
            raise RuntimeError(report['errors'])
    left = _panel(before, (247, 126, 121), 282, 250)
    right = _panel(after, (129, 225, 211), 282, 250)
    divider = np.broadcast_to(np.array([44, 56, 70], dtype=np.uint8), (250, 4, 3))
    return np.concatenate((left, divider, right), axis=1), {'before': observed, 'repair': repaired, 'after': checked}


if __name__ == '__main__':
    from mini3d.render import encode_png

    pixels, reports = housing_pixels()
    path = ROOT / 'docs/images/m3-repair.png'
    height, width, _ = pixels.shape
    path.write_bytes(encode_png(width, height, memoryview(pixels)))
    print(f'{path.name}: {width} x {height}')
    print(reports['before']['summary'])
    print(json.dumps(reports['repair']['repairs']['housing'], sort_keys=True))
    print(reports['after']['summary'], 'volume:', reports['after']['volume'], 'area:', reports['after']['surface_area'])
