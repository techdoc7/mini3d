import json
import subprocess
from pathlib import Path

import pytest

from mini3d.core import create_box
from mini3d.export import encode_glb
from mini3d.limits import memory_usage
from mini3d.scene import Session


def _broken() -> dict:
    mesh = create_box((2, 3, 4))
    points = mesh.vertices.tolist() + [mesh.vertices[5].tolist(), [0, 0, 0]]
    faces = mesh.faces.tolist()
    del faces[2]
    faces[3].reverse()
    faces[3][0] = 8
    return {'op': 'create_mesh', 'name': 'body', 'vertices': points, 'faces': faces + [faces[0], [0, 0, 1]]}


def _ok(result: dict) -> dict:
    assert result['ok'] and not result['errors'], result
    json.dumps(result, allow_nan=False)
    return result


def test_real_json_inspect_repair_history_and_replay(tmp_path: Path) -> None:
    s = Session(workspace=tmp_path, cache_entries=0)
    data = json.loads(json.dumps([_broken(), {'op': 'duplicate', 'target': 'body', 'name': 'before'},
                                 {'op': 'group', 'name': 'models', 'members': ['body', 'before']}]))
    applied = _ok(s.apply_ops(data))
    assert applied['warnings'] and 'duplicate' in str(applied['warnings'])
    before = s.scene
    report = _ok(s.inspect('models', 'full'))
    assert report['faces'] == 26 and report['volume'] is None and not report['watertight']
    assert s.scene is before and s.history()['step'] == 3
    fixed = _ok(s.repair('body'))
    assert fixed['changed'] == ['body'] and fixed['repairs']['body']['holes_filled'] == 1
    assert fixed['repairs']['body']['faces_flipped'] == 1
    assert fixed['repairs']['body']['vertices_welded'] == 1
    assert s.scene.objects['before'] is before.objects['before']
    after = _ok(s.inspect('body', 'full'))
    assert after['watertight'] and after['volume'] == 24 and after['issue_count'] == 0
    digest = encode_glb(s.scene.objects['body'].mesh)
    _ok(s.history('undo'))
    assert len(s.scene.objects['body'].mesh.faces) == 13
    _ok(s.history('redo'))
    _ok(s.rebuild())
    log = s.history()
    other = Session(workspace=tmp_path)
    _ok(other.replay(log['ops']))
    assert encode_glb(other.scene.objects['body'].mesh) == encode_glb(s.scene.objects['body'].mesh) == digest
    assert not list(tmp_path.iterdir())


def test_variable_repair_geometry_can_feed_later_ops_in_same_batch() -> None:
    s = Session()
    _ok(s.apply_ops([_broken(), {'op': 'repair', 'target': 'body'},
        {'op': 'transform', 'target': 'body', 'move': [0, 0, 5]},
        {'op': 'duplicate', 'target': 'body', 'name': 'new'}]))
    assert s.scene.objects['new'].shape.vertices == 8 and s.scene.objects['new'].shape.faces == 12
    assert _ok(s.inspect())['bbox'] == [[-1, -1.5, 3], [1, 1.5, 7]]


def test_noop_repair_leaves_redo_branch_and_scene_intact() -> None:
    s = Session()
    _ok(s.apply_ops([{'op': 'create_box', 'name': 'b'}, {'op': 'rename', 'target': 'b', 'name': 'a'}]))
    _ok(s.history('undo'))
    before = s.scene
    report = _ok(s.repair('b'))
    assert not report['changed'] and not report['repairs']['b']['changed']
    assert s.scene is before and s.history()['total'] == 2
    _ok(s.history('redo'))


def test_failed_group_repair_is_atomic_and_bad_targets_are_actionable() -> None:
    s = Session()
    _ok(s.apply_ops([_broken(), {'op': 'create_mesh', 'name': 'bad', 'vertices': [[0, 0, 0]], 'faces': [[0, 0, 0]]},
                     {'op': 'group', 'name': 'all', 'members': ['body', 'bad']}]))
    before = s.scene
    failure = s.repair('all')
    assert not failure['ok'] and 'no usable triangles' in failure['errors'][0]
    assert s.scene is before and s.history()['step'] == 3
    assert not s.inspect('missing')['ok'] and not s.inspect(level='everything')['ok']
    assert not s.repair('body', strategy='guess')['ok']
    assert _ok(Session().inspect())['objects'] == []


@pytest.mark.parametrize('vertices,faces', [([[0, 0, 0]], [[0, 1, 0]]), ([[0, 0, float('inf')]], []),
    ([[0, 0, 0]], [(0, 0, 0)]), ([[0, 0, 0]], [[True, 0, 0]])])
def test_inline_mesh_validation(vertices: list, faces: list) -> None:
    s = Session()
    bad = {'op': 'create_mesh', 'name': 'bad', 'vertices': vertices, 'faces': faces}
    result = s.apply_ops([{'op': 'create_box', 'name': 'part'}, bad])
    assert not result['ok'] and 'ops[1]' in result['errors'][0]
    assert not s.scene.objects and s.history()['step'] == 0


def test_full_inspection_refused_before_worker_on_small_budget(monkeypatch: pytest.MonkeyPatch) -> None:
    rss, peak = memory_usage()
    s = Session(memory_budget_bytes=(rss or peak) + 105_000_000)
    _ok(s.apply_ops([{'op': 'create_sphere', 'name': 'b', 'segments': 128, 'rings': 32}]))
    before = s.scene

    def forbidden(*args: object, **kwargs: object) -> None:
        pytest.fail('Over-budget inspection launched a worker')

    monkeypatch.setattr(subprocess, 'Popen', forbidden)
    result = s.inspect(level='full')
    assert not result['ok'] and 'budget' in result['errors'][0] and s.scene is before


def test_repair_memory_refusal_keeps_scene_and_history(monkeypatch: pytest.MonkeyPatch) -> None:
    rss, peak = memory_usage()
    s = Session(memory_budget_bytes=(rss or peak) + 185_000_000)
    _ok(s.apply_ops([{'op': 'create_torus', 'name': 'ring', 'segments': 512, 'sides': 256}]))
    before = s.scene

    def forbidden(*args: object, **kwargs: object) -> None:
        pytest.fail('Over-budget repair launched a worker')

    monkeypatch.setattr(subprocess, 'Popen', forbidden)
    result = s.repair('ring')
    assert not result['ok'] and 'budget' in result['errors'][0] and s.scene is before
    assert s.history()['step'] == 1 and s.history()['total'] == 1
