"""Drive the installed console server through a real modeling loop; stdlib only."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import struct
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _call(ident: int, name: str, **args: object) -> dict:
    return {'jsonrpc': '2.0', 'id': ident, 'method': 'tools/call', 'params': {'name': name, 'arguments': args}}


def run_demo(command: str, workspace: Path) -> dict:
    """Build, render, inspect, repair and export over MCP. E.g. ``run_demo('mini3d', Path('demo'))``."""
    workspace = workspace.resolve(strict=True)
    recipes = (ROOT / 'docs/WORKFLOWS.md').read_text(encoding='utf-8').split('## Inspect and repair a damaged housing', 1)[1]
    inputs = json.loads(re.search(r'```json\n(.*?)\n```', recipes, re.S).group(1))
    requests = [
        {'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {'protocolVersion': '2025-11-25',
          'capabilities': {}, 'clientInfo': {'name': 'mini3d-demo', 'version': '1'}}},
        {'jsonrpc': '2.0', 'method': 'notifications/initialized'},
        {'jsonrpc': '2.0', 'id': 2, 'method': 'tools/list'},
        _call(3, 'help', topic='workflow'), _call(4, 'new_scene', units='mm'), _call(5, 'apply_ops', ops=inputs),
        _call(6, 'render'), _call(7, 'inspect', target='housing', level='full'), _call(8, 'repair', target='housing'),
        _call(9, 'render'), _call(10, 'inspect', target='housing', level='full'), _call(11, 'export', path='housing.glb'),
    ]
    data = ''.join(json.dumps(item, allow_nan=False) + '\n' for item in requests).encode('utf-8')
    start = time.perf_counter()
    run = subprocess.run([command, 'serve', '--workspace', str(workspace)], input=data, capture_output=True,
                         cwd=workspace, timeout=120, check=True)
    elapsed = time.perf_counter() - start
    replies = {item['id']: item['result'] for item in map(json.loads, run.stdout.splitlines())}
    if set(replies) != set(range(1, 12)) or run.stderr:
        raise RuntimeError(f'Unexpected MCP transcript or server stderr: {run.stderr!r}')
    reports = {key: json.loads(replies[key]['content'][0]['text']) for key in range(3, 12)}
    if not all(report['ok'] for report in reports.values()):
        raise RuntimeError([report['errors'] for report in reports.values() if not report['ok']])
    pngs = {}
    for key, name in ((6, 'before.png'), (9, 'after.png')):
        image = replies[key]['content'][1]
        png = base64.b64decode(image['data'], validate=True)
        if image['mimeType'] != 'image/png' or png[:8] != b'\x89PNG\r\n\x1a\n':
            raise RuntimeError('Invalid render content from MCP')
        (workspace / name).write_bytes(png)
        pngs[name] = len(png)
    glb = (workspace / 'housing.glb').read_bytes()
    magic, version, length, n, kind = struct.unpack_from('<4sIII4s', glb)
    header = json.loads(glb[20:20 + n])
    if (magic, version, length, kind) != (b'glTF', 2, len(glb), b'JSON') or header['accessors'][1]['count'] != 36:
        raise RuntimeError('Invalid exported scene GLB')
    return {'protocol': replies[1]['protocolVersion'], 'tools': len(replies[2]['tools']), 'wall_seconds': elapsed,
            'before': reports[7]['summary'], 'repair': reports[8]['repairs']['housing'],
            'after': reports[10]['summary'], 'volume_mm3': reports[10]['volume'], 'area_mm2': reports[10]['surface_area'],
            'png_bytes': pngs, 'glb_bytes': len(glb), 'glb_sha256': hashlib.sha256(glb).hexdigest()}


def _main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace', type=Path, required=True)
    parser.add_argument('--command', default='mini3d', help='installed mini3d executable (PATH or absolute)')
    args = parser.parse_args()
    print(json.dumps(run_demo(args.command, args.workspace), indent=2))


if __name__ == '__main__':
    _main()
