"""Project the documented two-post stand using the same fixed-camera edge diagnostic as M1."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def stand_pixels() -> tuple[np.ndarray, dict]:
    """Build the workflow and project its meshes. E.g. ``image, checks = stand_pixels()``."""
    import numpy as np
    from mini3d.core import Mesh
    from mini3d.scene import Session
    from .m1_gallery import _panel

    text = (ROOT / 'docs/WORKFLOWS.md').read_text(encoding='utf-8').split('## Two-post stand:', 1)[1]
    ops = json.loads(re.search(r'```json\n(.*?)\n```', text, re.S).group(1))
    session = Session()
    report = session.apply_ops(ops)
    if not report['ok']:
        raise RuntimeError(report['errors'])
    vertices, faces = [], []
    offset = 0
    for name in session.scene.groups['stand']:
        mesh = session.scene.objects[name].mesh
        vertices.append(mesh.vertices)
        faces.append(mesh.faces + offset)
        offset += len(mesh.vertices)
    assembly = Mesh(np.concatenate(vertices), np.concatenate(faces))
    checks = {'summary': report['summary'], 'bounds': assembly.bounds(), 'summed_volume': assembly.volume(),
              'boundary_edges': sum(obj.boundary_edges for obj in session.scene.objects.values())}
    return _panel(assembly, (143, 222, 230), 440, 300), checks


if __name__ == '__main__':
    from mini3d.render import encode_png

    pixels, measurements = stand_pixels()
    path = ROOT / 'docs/images/m2-stand.png'
    path.write_bytes(encode_png(440, 300, memoryview(pixels)))
    print(path.name, json.dumps(measurements))
