import subprocess
from pathlib import Path

import pytest

from mini3d.export import encode_glb
from mini3d.limits import memory_usage
from mini3d.scene import Session


def _ok(report: dict) -> dict:
    assert report['ok'], report['errors']
    return report


def test_modifier_batch_and_uncached_replay_are_byte_identical(tmp_path: Path) -> None:
    session = Session(workspace=tmp_path, cache_entries=0)
    _ok(session.apply_ops([{'op': 'create_sphere', 'name': 'body', 'segments': 20, 'rings': 10}]))
    original = session.scene
    result = _ok(session.apply_ops([
        {'op': 'subdivide', 'target': 'body', 'levels': 1},
        {'op': 'smooth', 'target': 'body', 'iterations': 2},
        {'op': 'simplify', 'target': 'body', 'target_faces': 320},
    ]))
    assert result['changed'] == ['body'] and any('4' in w and 'level' in w for w in result['warnings'])
    assert original.objects['body'].shape.faces == 360
    assert session.scene.objects['body'].shape.faces == 320
    checked = _ok(session.inspect('body', 'full'))
    assert checked['watertight'] and not checked['issue_count']
    data = encode_glb(session.scene.objects['body'].mesh)
    _ok(session.history('undo'))
    assert session.scene.objects['body'].shape.faces == 1440
    _ok(session.history('redo'))
    _ok(session.rebuild())
    other = Session(workspace=tmp_path)
    _ok(other.replay(session.history()['ops']))
    assert encode_glb(session.scene.objects['body'].mesh) == encode_glb(other.scene.objects['body'].mesh) == data


def test_group_modifiers_do_not_change_shared_mesh_outside_group() -> None:
    s = Session()
    _ok(s.apply_ops([{'op':'create_box','name':'a'},{'op':'duplicate','target':'a','name':'b'},
                     {'op':'duplicate','target':'a','name':'untouched'}, {'op':'group','name':'pair','members':['a','b']},
                     {'op':'subdivide','target':'pair'},{'op':'smooth','target':'pair','iterations':2},
                     {'op':'simplify','target':'pair','ratio':.5}]))
    assert s.scene.objects['a'].mesh is s.scene.objects['b'].mesh
    assert s.scene.objects['a'].shape.faces == 24 and s.scene.objects['untouched'].shape.faces == 12


def test_failed_simplification_keeps_prior_scene_and_redo_tail() -> None:
    s = Session()
    _ok(s.apply_ops([{'op':'create_plane','name':'sheet'}, {'op':'rename','target':'sheet','name':'other'}]))
    _ok(s.history('undo'))
    before = s.scene
    r = s.apply_ops([{'op':'create_box','name':'extra'}, {'op':'simplify','target':'sheet','target_faces':1}])
    assert not r['ok'] and 'ops[1]' in r['errors'][0] and not r['changed']
    assert s.scene is before and s.history()['total'] == 2
    _ok(s.history('redo'))


def test_subdivision_and_collapse_scratch_are_preflighted(monkeypatch: pytest.MonkeyPatch) -> None:
    rss, peak = memory_usage()
    s = Session(memory_budget_bytes=(rss or peak) + 125_000_000)

    def forbidden(*args: object, **kwargs: object) -> None:
        pytest.fail('Over-limit modifier launched a geometry worker')

    monkeypatch.setattr(subprocess, 'Popen', forbidden)
    large = {'op':'create_torus','name':'ring','segments':512,'sides':256}
    exploded = s.apply_ops([large, {'op':'subdivide','target':'ring','levels':4}])
    assert not exploded['ok'] and 'subdiv' in exploded['errors'][0].lower()
    small_result = s.apply_ops([large, {'op':'simplify','target':'ring','target_faces':120}])
    assert not small_result['ok'] and 'budget' in small_result['errors'][0] and not s.scene.objects


def test_known_identity_modifiers_reuse_buffers_and_skip_the_worker(monkeypatch: pytest.MonkeyPatch) -> None:
    s = Session()
    _ok(s.apply_ops([{'op': 'create_box', 'name': 'part'}]))
    previous = s.scene.objects['part']

    def forbidden(*args: object, **kwargs: object) -> None:
        pytest.fail('A known no-op requested a geometry worker')

    monkeypatch.setattr(subprocess, 'Popen', forbidden)
    r = _ok(s.apply_ops([{'op':'subdivide','target':'part','levels':0}, {'op':'simplify','target':'part','ratio':1}]))
    assert not r['changed'] and r['step'] == 3 and not r['worker_peak_bytes']
    assert s.scene.objects['part'] is previous
