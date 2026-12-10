import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from mini3d.export import encode_glb
from mini3d.scene import Session

BOX = {'op': 'create_box', 'name': 'body', 'size': [2, 3, 4]}
REPORT = {'ok', 'changed', 'warnings', 'errors', 'summary', 'next_hint'}


def _ok(result: dict) -> dict:
    assert REPORT <= result.keys() and result['ok'] and not result['errors'], result
    json.dumps(result, allow_nan=False)
    return result


def test_scene_groups_copy_on_write_and_topology(tmp_path: Path) -> None:
    session = Session(workspace=tmp_path)
    result = _ok(session.apply_ops([BOX, {'op': 'duplicate', 'target': 'body', 'name': 'copy'},
        {'op': 'create_plane', 'name': 'sheet'}, {'op': 'group', 'name': 'assembly', 'members': ['body', 'sheet']}]))
    assert set(result['changed']) == {'body', 'copy', 'sheet', 'assembly'}
    assert '26 triangles' in result['summary'] and 'sheet' in str(result['warnings'])
    before = session.scene
    assert before.objects['body'].mesh is before.objects['copy'].mesh
    _ok(session.apply_ops([{'op': 'transform', 'target': 'assembly', 'move': [0, 0, 5]},
                           {'op': 'rename', 'target': 'body', 'name': 'stock'}]))
    now = session.scene
    assert now.groups['assembly'] == ('stock', 'sheet')
    assert now.objects['stock'].mesh.bounds() == ((-1, -1.5, 3), (1, 1.5, 7))
    assert now.objects['copy'].mesh is before.objects['body'].mesh
    assert now.objects['sheet'].boundary_edges == 4 and now.objects['stock'].boundary_edges == 0
    assert not list(tmp_path.iterdir())


def test_group_edits_and_deletion() -> None:
    s = Session()
    _ok(s.apply_ops([BOX, {'op': 'create_plane', 'name': 'p'},
        {'op': 'group', 'name': 'g', 'members': ['body', 'p']},
        {'op': 'rename', 'target': 'g', 'name': 'all'}, {'op': 'delete', 'target': 'body'}]))
    assert s.scene.groups['all'] == ('p',)
    _ok(s.apply_ops([{'op': 'delete', 'target': 'all'}]))
    assert list(s.scene.objects) == ['p'] and not s.scene.groups
    _ok(s.apply_ops([{'op': 'group', 'name': 'g', 'members': ['p']}, {'op': 'delete', 'target': 'p'}]))
    assert not s.scene.groups and not s.scene.objects


@pytest.mark.parametrize('ops', ['print(1)', [], (BOX,), [None], [{'op': 'unknown'}],
    [{'op': 'create_box'}], [{'op': 'create_box', 'name': 'x', 'path': '../outside'}],
    [{'op': 'create_box', 'name': 'x', 'size': (1, 1, 1)}],
    [{'op': 'create_box', 'name': 'x', 'size': [1, float('nan'), 2]}],
    [{'op': 'create_cone', 'name': 'x', 'segments': True}], [BOX, BOX],
    [BOX, {'op': 'group', 'name': 'g', 'members': ['body', 'body']}],
    [BOX, {'op': 'group', 'name': 'g', 'members': ['missing']}],
    [BOX, {'op': 'rename', 'target': 'nope', 'name': 'b'}]])
def test_bad_json_and_conflicts_are_atomic(ops: object) -> None:
    s = Session()
    result = s.apply_ops(ops)
    assert REPORT <= result.keys() and not result['ok'] and not result['changed']
    assert result['errors'] and result['next_hint'] and s.history('list')['step'] == 0
    assert not s.scene.objects


def test_failed_geometry_even_if_deleted_is_rolled_back(tmp_path: Path) -> None:
    s = Session(workspace=tmp_path)
    _ok(s.apply_ops([BOX, {'op': 'rename', 'target': 'body', 'name': 'stock'}]))
    _ok(s.history('undo'))
    before = s.scene
    result = s.apply_ops([{'op': 'create_sphere', 'name': 'new'},
        {'op': 'transform', 'target': 'body', 'move': [1e12, 0, 0]}, {'op': 'delete', 'target': 'body'}])
    assert not result['ok'] and 'ops[1]' in result['errors'][0] and 'float32' in result['errors'][0]
    assert s.scene is before and s.history('list')['total'] == 2
    _ok(s.history('redo'))
    assert not list(tmp_path.iterdir())


def test_history_cursor_branch_replay_and_independent_log_data() -> None:
    s = Session(cache_entries=0)
    ops = [dict(BOX, size=[2, 3, 4]), {'op': 'transform', 'target': 'body', 'scale': [-2, 1, 1]},
           {'op': 'rename', 'target': 'body', 'name': 'part'}]
    _ok(s.replay(ops, units='cm'))
    ops[0]['size'][0] = 999
    full = _ok(s.history('list'))
    assert (full['step'], full['total'], full['units']) == (3, 3, 'cm')
    data = encode_glb(s.scene.objects['part'].mesh, units='cm')
    _ok(s.history('goto', 1))
    assert s.scene.objects['body'].mesh.volume() == 24
    _ok(s.history('redo'))
    assert s.scene.objects['body'].mesh.signed_volume() == 48
    _ok(s.history('goto', 3))
    _ok(s.rebuild())
    assert encode_glb(s.scene.objects['part'].mesh, units='cm') == data
    other = Session()
    _ok(other.replay(full['ops'], units=full['units']))
    assert encode_glb(other.scene.objects['part'].mesh, units='cm') == data
    full['ops'].clear()
    _ok(s.history('undo'))
    _ok(s.apply_ops([{'op': 'delete', 'target': 'body'}]))
    assert not s.history('redo')['ok'] and s.history('list')['total'] == 3
    assert not s.replay([{'op': 'delete', 'target': 'unknown'}])['ok']
    assert s.history('list')['units'] == 'cm'
    _ok(s.history('goto', 0))
    assert not s.history('undo')['ok']


def test_reset_and_bad_history_actions() -> None:
    s = Session()
    _ok(s.apply_ops([BOX]))
    for action, step in [('goto', True), ('goto', -1), ('goto', 2), ('goto', None), ('redo', 1), ('other', None)]:
        assert not s.history(action, step)['ok']
    assert not s.new_scene('parsecs')['ok'] and 'body' in s.scene.objects
    _ok(s.new_scene('in'))
    assert s.scene.units == 'in' and not s.scene.objects and not s.history('list')['ops']


def test_competing_writes_do_not_lose_updates() -> None:
    s = Session()
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(lambda name: s.apply_ops([dict(BOX, name=name)]), ['a', 'b', 'a']))
    assert sum(r['ok'] for r in results) == 2
    assert set(s.scene.objects) == {'a', 'b'} and s.history('list')['step'] == 2


def test_public_snapshot_cannot_modify_history_or_shared_mesh() -> None:
    s = Session()
    _ok(s.apply_ops([BOX]))
    scene = s.scene
    with pytest.raises(TypeError):
        scene.objects['extra'] = scene.objects['body']
    points = scene.objects['body'].mesh.vertices
    points.shape = (24,)
    assert s.scene.objects['body'].mesh.vertices.shape == (8, 3)


def test_replacing_overlapping_group_only_changes_membership() -> None:
    s = Session()
    _ok(s.apply_ops([BOX, {'op': 'duplicate', 'target': 'body', 'name': 'copy'},
        {'op': 'group', 'name': 'g', 'members': ['body']}, {'op': 'group', 'name': 'h', 'members': ['body', 'copy']}]))
    edited = _ok(s.apply_ops([{'op': 'group', 'name': 'g', 'members': ['copy']}]))
    assert edited['changed'] == ['g'] and s.scene.groups['h'] == ('body', 'copy')
    renamed = _ok(s.apply_ops([{'op': 'rename', 'target': 'copy', 'name': 'spare'}]))
    assert renamed['changed'] == ['copy', 'g', 'h', 'spare']


def test_failed_restore_keeps_cursor_and_redo(monkeypatch: pytest.MonkeyPatch) -> None:
    s = Session(cache_entries=0)
    _ok(s.apply_ops([BOX, {'op': 'transform', 'target': 'body', 'scale': [2, 1, 1]}]))
    _ok(s.history('undo'))
    before = s.scene

    def refused(*args: object) -> None:
        raise MemoryError('Worker memory budget exhausted. Reduce tessellation.')

    monkeypatch.setattr('mini3d.scene.session.execute', refused)
    assert not s.history('redo')['ok'] and not s.rebuild()['ok']
    assert s.scene is before and (s.history()['step'], s.history()['total']) == (1, 2)
