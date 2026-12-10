import subprocess
from pathlib import Path

import pytest

from mini3d.core.boolean import resolve_backend
from mini3d.export import encode_glb
from mini3d.limits import memory_usage
from mini3d.scene import Session


def _apply(session: Session, *ops: dict) -> dict:
    result = session.apply_ops(list(ops))
    assert result['ok'], result['errors']
    return result


def test_join_cut_and_pattern_in_one_batch_replay_byte_identical(tmp_path: Path) -> None:
    s = Session(workspace=tmp_path, cache_entries=0)
    result = _apply(s, {'op':'create_box','name':'stock','size':[6, 4, 2]},
                    {'op':'create_box','name':'cut','size':[1, 1, 4]},
                    {'op':'boolean','target':'stock','other':'cut','mode':'subtract','backend':'builtin'},
                    {'op':'transform','target':'cut','move':[2,0,0]},
                    {'op':'boolean','target':'stock','other':'cut','mode':'subtract','backend':'builtin'},
                    {'op':'delete','target':'cut'}, {'op':'mirror','target':'stock'},
                    {'op':'array','target':'stock','count':2,'step':[8,0,0]})
    assert result['boolean_backends'] == [{'index':2,'backend':'builtin'}, {'index':4,'backend':'builtin'}]
    mesh = s.scene.objects['stock'].mesh
    assert mesh.volume() == pytest.approx(88)
    check = s.inspect('stock')
    assert check['ok'] and check['watertight'] and check['objects'][0]['components'] == 2
    original = encode_glb(mesh)
    assert s.history('undo')['ok'] and s.scene.objects['stock'].mesh.volume() == pytest.approx(44)
    assert s.history('redo')['ok'] and s.rebuild()['ok']
    other = Session(workspace=tmp_path)
    assert other.replay(s.history()['ops'])['ok']
    assert encode_glb(other.scene.objects['stock'].mesh) == encode_glb(s.scene.objects['stock'].mesh) == original


def test_auto_backend_is_fixed_in_history_and_both_operands_remain(tmp_path: Path) -> None:
    s = Session(workspace=tmp_path)
    result = _apply(s, {'op':'create_box','name':'a'}, {'op':'duplicate','target':'a','name':'b'},
                    {'op':'transform','target':'b','move':[.5,0,0]},
                    {'op':'boolean','target':'a','other':'b','mode':'intersect'})
    backend = resolve_backend('auto')
    assert result['boolean_backends'] == [{'index': 3, 'backend': backend}]
    assert s.history()['ops'][-1]['backend'] == backend
    assert s.scene.objects['a'].mesh.volume() == pytest.approx(.5) and s.scene.objects['b'].mesh.volume() == 1
    assert not list(tmp_path.iterdir())


def test_failed_boolean_rolls_back_prior_operations_and_keeps_redo(tmp_path: Path) -> None:
    s = Session(workspace=tmp_path)
    _apply(s, {'op':'create_box','name':'a'}, {'op':'rename','target':'a','name':'old'})
    assert s.history('undo')['ok']
    snapshot = s.scene
    failed = s.apply_ops([{'op':'create_plane','name':'sheet'},
                          {'op':'boolean','target':'a','other':'sheet','backend':'builtin'}])
    assert not failed['ok'] and 'ops[1]' in failed['errors'][0] and 'watertight' in failed['errors'][0]
    assert s.scene is snapshot and s.history()['total'] == 2 and s.history('redo')['ok']
    assert not list(tmp_path.iterdir())


def test_large_built_in_operand_and_array_are_refused_before_geometry_worker(monkeypatch: pytest.MonkeyPatch) -> None:
    def forbidden(*args, **kwargs):
        pytest.fail('Oversized operation started a worker')

    monkeypatch.setattr(subprocess, 'Popen', forbidden)
    s = Session()
    large = {'op':'create_sphere','name':'a','segments':128,'rings':64}
    limit = s.apply_ops([large, {'op':'create_box','name':'b'},
                         {'op':'boolean','target':'a','other':'b','backend':'builtin'}])
    assert not limit['ok'] and 'input limit' in limit['errors'][0]
    limit = s.apply_ops([large, {'op':'array','target':'a','count':512}])
    assert not limit['ok'] and 'Array exceeds' in limit['errors'][0]
    assert s.history()['step'] == 0


def test_boolean_checks_memory_budget_without_starting_worker(monkeypatch: pytest.MonkeyPatch) -> None:
    rss, peak = memory_usage()
    s = Session(memory_budget_bytes=(rss or peak) + 105_000_000)
    _apply(s, {'op': 'create_box', 'name': 'a'}, {'op': 'create_box', 'name': 'b'})
    before = s.scene

    def forbidden(*args: object, **kwargs: object) -> None:
        pytest.fail('Oversized Boolean started a worker')

    monkeypatch.setattr(subprocess, 'Popen', forbidden)
    result = s.apply_ops([{'op': 'boolean', 'target': 'a', 'other': 'b', 'backend': 'builtin'}])
    assert not result['ok'] and 'budget' in result['errors'][0] and s.scene is before


def test_identical_leaf_is_released_only_once_and_empty_can_be_reused() -> None:
    s = Session()
    result = _apply(s, {'op':'create_box','name':'a'}, {'op':'duplicate','target':'a','name':'b'},
                    {'op':'boolean','target':'a','other':'b','mode':'subtract','backend':'builtin'},
                    {'op':'boolean','target':'a','other':'b','mode':'union','backend':'builtin'})
    assert result['step'] == 4 and s.scene.objects['a'].mesh.volume() == 1
    assert s.history('undo')['ok'] and not s.scene.objects['a'].shape.faces


def test_group_mirror_and_array_change_members_without_renaming() -> None:
    s = Session()
    _apply(s, {'op':'create_box','name':'a'}, {'op':'create_box','name':'b','size':[2, 3, 4]},
           {'op':'group','name':'pair','members':['a','b']}, {'op':'mirror','target':'pair','offset':3},
           {'op':'array','target':'pair','pattern':'grid','count':[1,2,1],'step':[0,5,0]})
    assert s.scene.groups['pair'] == ('a','b')
    assert s.scene.objects['a'].mesh.bounds() == ((5.5,-.5,-.5),(6.5,5.5,.5))
    assert s.scene.objects['b'].mesh.volume() == 48
