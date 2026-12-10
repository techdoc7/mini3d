import json
import os
import struct
import subprocess
import sys
from pathlib import Path

import pytest

from mini3d.export import encode_glb
from mini3d.scene import Session

ROOT = Path(__file__).resolve().parents[1]


def _cli(workspace: Path, *arguments: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, '-m', 'mini3d', *arguments, '--workspace', str(workspace)],
                          cwd=workspace, env=dict(os.environ, PYTHONPATH=str(ROOT)), capture_output=True, timeout=60)


def test_cli_run_render_inspect_export_from_workspace(tmp_path: Path) -> None:
    ops = [{'op': 'create_box', 'name': 'part', 'size': [2, 3, 4]}]
    (tmp_path / 'ops.json').write_text(json.dumps(ops), encoding='utf-8')
    for args in [('run', 'ops.json'), ('render', 'ops.json', '--size', '128', '-o', 'part.png'),
                 ('inspect', 'ops.json', '--target', 'part', '--level', 'full'),
                 ('export', 'ops.json', 'part.glb', '--units', 'cm')]:
        process = _cli(tmp_path, *args)
        assert process.returncode == 0 and not process.stderr
        report = json.loads(process.stdout)
        assert report['ok'] and 'image' not in report
    png = (tmp_path / 'part.png').read_bytes()
    assert png.startswith(b'\x89PNG') and struct.unpack_from('>II', png, 16) == (128, 128)
    assert (tmp_path / 'part.glb').read_bytes()[:4] == b'glTF'


def test_cli_docs_and_selftest_are_usable_without_a_checkout_cwd(tmp_path: Path) -> None:
    docs = _cli(tmp_path, 'docs', 'tool:render')
    assert docs.returncode == 0 and b'contact_sheet' in docs.stdout
    result = _cli(tmp_path, 'selftest')
    assert result.returncode == 0, result.stdout.decode(errors='replace')
    report = json.loads(result.stdout)
    assert report['faces_before'] == 11 and report['faces_after'] == 12 and report['volume'] == 24
    assert not list(tmp_path.iterdir())


def test_cli_rejects_file_traversal_and_nonfinite_json(tmp_path: Path) -> None:
    src = tmp_path / 'ops.json'
    src.write_text('[{"op":"create_box","name":"p","size":[1,1,1e999]}]', encoding='utf-8')
    result = _cli(tmp_path, 'run', 'ops.json')
    assert result.returncode == 1 and 'finite' in json.loads(result.stdout)['errors'][0]
    result = _cli(tmp_path, 'run', '../other.json')
    assert result.returncode == 1 and 'Unsafe path' in json.loads(result.stdout)['errors'][0]


def _glb(path: Path) -> tuple[dict, bytes]:
    data = path.read_bytes()
    magic, version, total, n, kind = struct.unpack_from('<4sIII4s', data)
    assert (magic, version, total, kind) == (b'glTF', 2, len(data), b'JSON')
    size, tag = struct.unpack_from('<I4s', data, n + 20)
    body = data[n + 28:]
    assert size == len(body) and tag == b'BIN\0'
    return json.loads(data[20:n + 20]), body


def test_scene_glb_preserves_object_names_instances_and_world_units(tmp_path: Path) -> None:
    s = Session(workspace=tmp_path)
    assert s.new_scene('cm')['ok']
    assert s.apply_ops([{'op': 'create_box', 'name': 'body'}, {'op': 'duplicate', 'target': 'body', 'name': 'copy'},
                        {'op': 'create_box', 'name': 'foot', 'size': [2, 3, 4]},
                        {'op': 'group', 'name': 'pair', 'members': ['body', 'copy']}])['ok']
    for dest in ('parts.glb', 'again.glb'):
        result = s.export(path=dest)
        assert result['ok'] and result['watertight'] and result['faces'] == 36
    doc, binary = _glb(tmp_path / 'parts.glb')
    assert [node['name'] for node in doc['nodes']] == ['body', 'copy', 'foot']
    assert [node['mesh'] for node in doc['nodes']] == [0, 0, 1] and doc['nodes'][0]['matrix'][0] == .01
    assert len(doc['meshes']) == 2 and doc['buffers'][0]['byteLength'] == len(binary)
    assert (tmp_path / 'parts.glb').read_bytes() == (tmp_path / 'again.glb').read_bytes()
    assert s.export(path='pair.glb', target='pair')['ok'] and len(_glb(tmp_path / 'pair.glb')[0]['nodes']) == 2
    assert encode_glb(s.scene.objects['body'].mesh).startswith(b'glTF')


@pytest.mark.parametrize('format', ['obj', 'stl', 'stl_ascii', 'ply'])
def test_scene_export_warns_on_open_sheet_and_rebases_indices(tmp_path: Path, format: str) -> None:
    s = Session(workspace=tmp_path)
    assert s.apply_ops([{'op': 'create_box', 'name': 'one'}, {'op': 'create_plane', 'name': 'x\nmtllib outside'}])['ok']
    report = s.export(path='mesh.result', format=format)
    assert report['ok'] and not report['watertight'] and report['faces'] == 14
    assert any('non-watertight' in w for w in report['warnings'])
    data = (tmp_path / 'mesh.result').read_bytes()
    assert report['bytes'] == len(data)
    if format == 'obj':
        assert b'\nmtllib ' not in data and b'f 9 10 11\n' in data
    if format == 'ply':
        _, body = data.split(b'end_header\n')
        assert struct.unpack_from('<B3I', body, 12 * 12 + 12 * 13) == (3, 8, 9, 10)
    if format == 'stl':
        assert struct.unpack_from('<I', data, 80) == (14,)
    if format == 'stl_ascii':
        assert data.count(b'facet normal') == 14


def test_export_refusal_does_not_replace_existing_file(tmp_path: Path) -> None:
    s = Session(workspace=tmp_path)
    p = tmp_path / 'mesh.glb'
    p.write_bytes(b'previous')
    assert not s.export(path='mesh.glb')['ok'] and p.read_bytes() == b'previous'
    assert not s.export(path='../mesh.glb')['ok'] and p.read_bytes() == b'previous'
