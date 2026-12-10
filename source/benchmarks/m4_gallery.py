"""Build the documented wheel stand and render visual reference PNGs through Session."""

from __future__ import annotations

import base64
import json
import re
from pathlib import Path

from mini3d.scene import Session

ROOT = Path(__file__).resolve().parents[1]


def _recipe(heading: str) -> list[dict]:
    text = (ROOT / 'docs/WORKFLOWS.md').read_text(encoding='utf-8').split(heading, 1)[1]
    return json.loads(re.search(r'```json\n(.*?)\n```', text, re.S).group(1))


def wheel_session() -> Session:
    """Build the two documented feature batches. E.g. ``wheel_session().render()``."""
    session = Session()
    for heading in ('## Two-post stand:', '## Render a wheel stand'):
        report = session.apply_ops(_recipe(heading))
        if not report['ok']:
            raise RuntimeError(report['errors'])
    return session


def _main() -> None:
    session = wheel_session()
    image_dir = ROOT / 'docs/images'
    for filename, options in (
        ('m4-contact-sheet.png', {}),
        ('m4-section.png', {'views': 'perspective', 'size': 384, 'section': {'normal': [1, 0, 0], 'offset': 0}}),
    ):
        report = session.render(**options)
        if not report['ok']:
            raise RuntimeError(report['errors'])
        data = base64.b64decode(report['image']['data'])
        (image_dir / filename).write_bytes(data)
        print(f'{filename}: {len(data):,} bytes; {report["summary"]}')
    broken = Session()
    assert broken.apply_ops(_recipe('## Inspect and repair a damaged housing'))['ok']
    report = broken.render('perspective', size=320)
    if not report['ok']:
        raise RuntimeError(report['errors'])
    data = base64.b64decode(report['image']['data'])
    (image_dir / 'm4-issues.png').write_bytes(data)
    print(f'm4-issues.png: {len(data):,} bytes; {report["summary"]}')


if __name__ == '__main__':
    _main()
