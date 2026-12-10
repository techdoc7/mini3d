import base64
import json
import os
import subprocess
import sys
from pathlib import Path

from mini3d.registry import TOOL_REGISTRY

ROOT = Path(__file__).resolve().parents[1]


def _request(method: str, ident: int | str, params: dict | None = None) -> dict:
    message = {'jsonrpc': '2.0', 'id': ident, 'method': method}
    if params is not None:
        message['params'] = params
    return message


def _invoke(tmp: Path, *requests: dict | bytes) -> list[dict]:
    lines = [r if type(r) is bytes else json.dumps(r).encode() for r in requests]
    env = dict(os.environ, PYTHONPATH=str(ROOT))
    result = subprocess.run([sys.executable, '-m', 'mini3d', 'serve', '--workspace', str(tmp)],
                            input=b'\n'.join(lines) + b'\n', capture_output=True, cwd=tmp, env=env, timeout=60, check=True)
    assert not result.stderr, result.stderr.decode(errors='replace')
    return [json.loads(line) for line in result.stdout.splitlines()]


def _initialize(version: str = '2025-11-25') -> dict:
    return _request('initialize', 1, {'protocolVersion': version, 'capabilities': {},
                                      'clientInfo': {'name': 'pytest', 'version': '1'}})


def _tool(ident: int, name: str, **arguments: object) -> dict:
    return _request('tools/call', ident, {'name': name, 'arguments': arguments})


def _report(reply: dict) -> dict:
    return json.loads(reply['result']['content'][0]['text'])


def test_mcp_stdio_lifecycle_tools_help_and_image(tmp_path: Path) -> None:
    ready = {'jsonrpc': '2.0', 'method': 'notifications/initialized'}
    replies = _invoke(tmp_path, _initialize(), ready, _request('tools/list', 'tools'),
                      _tool(2, 'new_scene', units='cm'), _tool(3, 'apply_ops', ops=[{'op':'create_box', 'name':'part'}]),
                      _tool(4, 'render', size=128), _tool(5, 'inspect', target='part'),
                      _tool(6, 'history', action='list'), _tool(7, 'repair', target='part'),
                      _tool(8, 'help', topic='op:create_box'), _tool(9, 'export', path='part.glb'))
    assert [r['id'] for r in replies] == [1, 'tools', 2, 3, 4, 5, 6, 7, 8, 9]
    assert all(r['jsonrpc'] == '2.0' for r in replies)
    assert replies[0]['result']['protocolVersion'] == '2025-11-25'
    tools = replies[1]['result']['tools']
    assert len(tools) == 8 and {t['name'] for t in tools} == set(TOOL_REGISTRY)
    assert all(t['inputSchema'] == TOOL_REGISTRY[t['name']]['schema'] for t in tools)
    assert _report(replies[3])['changed'] == ['part']
    image = replies[4]['result']['content'][1]
    assert (image['type'], image['mimeType']) == ('image', 'image/png')
    assert base64.b64decode(image['data'], validate=True).startswith(b'\x89PNG')
    assert 'image' not in _report(replies[4])
    assert _report(replies[5])['volume'] == 1 and _report(replies[5])['units'] == 'cm'
    assert _report(replies[6])['step'] == 1 and not _report(replies[7])['changed']
    assert 'create_box' in replies[8]['result']['content'][1]['text']
    assert _report(replies[9])['ok'] and (tmp_path / 'part.glb').read_bytes()[:4] == b'glTF'


def test_protocol_errors_recover_and_do_not_mutate_scene(tmp_path: Path) -> None:
    replies = _invoke(tmp_path, b'{', _request('tools/list', 0), _initialize('9999-12-31'),
        _request('ping', 'alive'), _request('missing', 2), _tool(3, 'no_such_tool'),
        _tool(4, 'apply_ops', ops=[{'op': 'create_box', 'name': 'b', 'x': 1}]),
        _tool(5, 'history'), b'{"id":6,"jsonrpc":"2.0","method":"ping","method":"tools/list"}',
        b'{"id":6,"jsonrpc":"2.0","method":"ping","params":{"x":NaN}}', _request('ping', 7))
    assert replies[0]['error']['code'] == -32700
    assert replies[1]['error']['code'] == -32000
    assert replies[2]['result']['protocolVersion'] == '2025-11-25'
    assert replies[3]['result'] == {} and replies[4]['error']['code'] == -32601
    assert replies[5]['error']['code'] == -32602
    assert replies[6]['result']['isError'] and 'ops[0]' in _report(replies[6])['errors'][0]
    assert _report(replies[7])['ops'] == []
    assert all(r['error']['code'] == -32700 for r in replies[8:10]) and replies[10]['result'] == {}


def test_request_frame_limit_rejects_large_lines_and_keeps_framing(tmp_path: Path) -> None:
    from mini3d.server import MAX_FRAME_BYTES

    replies = _invoke(tmp_path, b' ' * (MAX_FRAME_BYTES + 4), _initialize('2024-11-05'), _request('ping', 2))
    assert replies[0]['error']['code'] == -32700
    assert replies[1]['result']['protocolVersion'] == '2024-11-05' and replies[2]['result'] == {}


def test_legacy_batches_are_negotiated_not_treated_as_modeling_batches(tmp_path: Path) -> None:
    batch = json.dumps([{'jsonrpc': '2.0', 'method': 'notifications/initialized'}, _request('ping', 2),
                        _tool(3, 'new_scene', units='cm'), _tool(4, 'history')]).encode()
    replies = _invoke(tmp_path, _initialize('2025-03-26'), batch)
    assert [message['id'] for message in replies[1]] == [2, 3, 4]
    assert _report(replies[1][-1])['units'] == 'cm'
    result = _invoke(tmp_path, _initialize(), batch, _tool(5, 'history'))
    assert result[1]['error']['code'] == -32600 and _report(result[2])['units'] == 'mm'


def test_interactive_requests_flush_before_the_client_closes_stdin(tmp_path: Path) -> None:
    from queue import Queue
    from threading import Thread

    env = dict(os.environ, PYTHONPATH=str(ROOT))
    cmd = [sys.executable, '-m', 'mini3d', 'serve', '--workspace', str(tmp_path)]
    with subprocess.Popen(cmd, cwd=tmp_path, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE) as process:
        replies: Queue[bytes] = Queue()

        def read() -> None:
            for line in process.stdout:
                replies.put(line)

        reader = Thread(target=read, daemon=True)
        reader.start()
        try:
            for message in (_initialize(), _tool(2, 'help', topic='ops'), _request('ping', 3)):
                process.stdin.write(json.dumps(message).encode() + b'\n')
                process.stdin.flush()
                assert json.loads(replies.get(timeout=15))['id'] == message['id']
            process.stdin.close()
            assert process.wait(timeout=10) == 0 and process.stderr.read() == b''
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=10)
            reader.join(timeout=10)


def test_boolean_mirror_and_array_via_existing_apply_ops_tool(tmp_path: Path) -> None:
    ops = [{'op': 'create_box', 'name': 'a'}, {'op': 'create_box', 'name': 'b'},
           {'op': 'transform', 'target': 'b', 'move': [0.5, 0, 0]},
           {'op': 'boolean', 'target': 'a', 'other': 'b', 'mode': 'intersect', 'backend': 'builtin'},
           {'op': 'mirror', 'target': 'a'}, {'op': 'array', 'target': 'a', 'count': 2, 'step': [2, 0, 0]}]
    replies = _invoke(tmp_path, _initialize(), _tool(2, 'apply_ops', ops=ops), _tool(3, 'inspect', target='a'))
    report = _report(replies[1])
    assert report['ok'] and report['boolean_backends'] == [{'index': 3, 'backend': 'builtin'}]
    measured = _report(replies[2])
    assert measured['watertight'] and measured['volume'] == 1 and measured['objects'][0]['components'] == 2


def test_extrusion_with_holes_through_the_existing_tools(tmp_path: Path) -> None:
    ops = [{'op':'create_polygon_profile','name':'template','points':[[0,0],[4,0],[4,4],[0,4]],
            'holes':[[[1,1],[3,1],[3,3],[1,3]]]},
           {'op':'extrude_profile','name':'tile','profile':'template','height':2}]
    replies = _invoke(tmp_path, _initialize(), _tool(2, 'apply_ops', ops=ops), _tool(3, 'inspect', target='template'),
                      _tool(4, 'inspect', target='tile'), _tool(5, 'export', path='tile.glb', target='tile'))
    assert _report(replies[1])['ok'] and _report(replies[2])['profiles'][0]['area'] == 12
    assert _report(replies[3])['watertight'] and _report(replies[3])['volume'] == 24
    assert _report(replies[4])['ok'] and (tmp_path / 'tile.glb').read_bytes().startswith(b'glTF')


def test_subdivide_smooth_simplify_through_mcp(tmp_path: Path) -> None:
    ops = [{'op':'create_sphere','name':'shape','segments':16,'rings':8},
           {'op':'subdivide','target':'shape'}, {'op':'smooth','target':'shape','iterations':2},
           {'op':'simplify','target':'shape','target_faces':128}]
    replies = _invoke(tmp_path, _initialize(), _tool(2, 'apply_ops', ops=ops), _tool(3, 'inspect', target='shape'),
                      _tool(4, 'export', path='shape.glb'))
    assert _report(replies[1])['ok'] and _report(replies[1])['warnings']
    assert _report(replies[2])['watertight'] and _report(replies[2])['faces'] == 128
    assert _report(replies[3])['ok'] and (tmp_path / 'shape.glb').read_bytes().startswith(b'glTF')


def test_chunked_sdf_workflow_through_mcp(tmp_path: Path) -> None:
    ops = [{'op':'sdf_create','name':'field','radius':2},
           {'op':'sdf_create','name':'lobe','center':[2,0,0]},
           {'op':'sdf_combine','target':'field','other':'lobe','k':.5},
           {'op':'sdf_to_mesh','field':'field','name':'shape','resolution':24,'chunk_size':7}]
    replies = _invoke(tmp_path, _initialize(), _tool(2, 'apply_ops', ops=ops), _tool(3, 'inspect', target='shape'),
                      _tool(4, 'export', path='shape.glb'))
    assert _report(replies[1])['ok'] and _report(replies[2])['watertight']
    assert _report(replies[3])['ok'] and (tmp_path / 'shape.glb').read_bytes().startswith(b'glTF')


def test_material_and_import_via_existing_apply_ops_tool(tmp_path: Path) -> None:
    (tmp_path / 'sheet.obj').write_bytes(b'v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n')
    ops = [{'op': 'import_mesh', 'name': 'panel', 'path': 'sheet.obj', 'units': 'cm'},
           {'op': 'set_material', 'target': 'panel', 'material': {'base_color': [.9, .5, .1]}}]
    replies = _invoke(tmp_path, _initialize(), _tool(2, 'apply_ops', ops=ops), _tool(3, 'inspect', target='panel'),
                      _tool(4, 'export', path='panel.glb'), _tool(5, 'history'))
    assert _report(replies[1])['ok'] and _report(replies[2])['surface_area'] == 50
    assert _report(replies[2])['objects'][0]['material']['base_color'] == [.9, .5, .1]
    assert _report(replies[3])['ok'] and (tmp_path / 'panel.glb').read_bytes().startswith(b'glTF')
    assert _report(replies[4])['ops'][0]['snapshot']['face_count'] == 1
