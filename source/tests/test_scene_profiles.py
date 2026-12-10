import json
import subprocess
from pathlib import Path

import pytest

from mini3d.export import encode_glb
from mini3d.scene import Session

OUTLINE = {'op': 'create_polygon_profile', 'name': 'sketch', 'points': [[0,0],[4,0],[4,4],[0,4]],
           'holes': [[[1,1],[3,1],[3,3],[1,3]]]}


def _ok(report: dict) -> dict:
    assert report['ok'], report['errors']
    return report


def test_named_profile_inspection_and_history(tmp_path: Path) -> None:
    session = Session(workspace=tmp_path, cache_entries=0)
    settings = json.loads(json.dumps(OUTLINE))
    only = _ok(session.apply_ops([settings]))
    assert only['changed'] == ['sketch'] and not session.scene.objects
    overview = _ok(session.inspect())
    assert overview['profiles'][0]['area'] == 12
    assert _ok(session.inspect('sketch'))['profiles'][0]['holes'] == 1
    assert not session.render(focus='sketch')['ok'] and not session.export(path='outline.glb', target='sketch')['ok']
    settings['points'][1][0] = 1
    _ok(session.apply_ops([{'op':'duplicate','target':'sketch','name':'copy'}, {'op':'rename','target':'copy','name':'use'},
       {'op':'extrude_profile','name':'tube','profile':'use','height':5}, {'op':'delete','target':'use'}]))
    assert list(session.scene.profiles) == ['sketch'] and list(session.scene.objects) == ['tube']
    assert session.scene.objects['tube'].mesh.volume() == 60
    digest = encode_glb(session.scene.objects['tube'].mesh)
    _ok(session.history('goto', 1))
    assert not session.scene.objects and 'sketch' in session.scene.profiles
    _ok(session.history('goto', 5))
    _ok(session.rebuild())
    replay = Session(workspace=tmp_path)
    _ok(replay.replay(session.history()['ops']))
    assert digest == encode_glb(session.scene.objects['tube'].mesh) == encode_glb(replay.scene.objects['tube'].mesh)


def test_profile_jobs_in_json_batch_can_feed_mesh_operations() -> None:
    session = Session()
    rect = {'op':'create_polygon_profile','name':'square','points':[[-1,-1],[1,-1],[1,1],[-1,1]]}
    _ok(session.apply_ops([rect, {'op':'loft','name':'body','sections':[{'profile':'square','z':0},{'profile':'square','z':4}]},
        {'op':'bevel','target':'body','width':.1}, {'op':'transform','target':'body','move':[0,0,1]},
        {'op':'sweep','name':'beam','profile':'square','path':[[8,0,0],[8,0,5]]}]))
    result = _ok(session.inspect('body','full'))
    assert result['watertight'] and result['issue_count'] == 0
    assert result['volume'] == pytest.approx(16 - 2*(2+2+4)*.1**2 + 6*.1**3)
    assert session.scene.objects['beam'].mesh.volume() == 20


def test_errors_roll_back_both_namespaces_and_preserve_redo() -> None:
    s = Session()
    _ok(s.apply_ops([OUTLINE, {'op':'create_box','name':'stock'}]))
    _ok(s.history('undo'))
    before = s.scene
    failed = s.apply_ops([{'op':'rename','target':'sketch','name':'draft'},
        {'op':'extrude_profile','name':'body','profile':'draft'}, {'op':'bevel','target':'body','width':.1}])
    assert not failed['ok'] and 'ops[2]' in failed['errors'][0] and 'convex' in failed['errors'][0]
    assert s.scene is before and s.history()['total'] == 2
    _ok(s.history('redo'))
    for op in ({'op':'create_box','name':'sketch'}, {'op':'group','name':'sketch','members':['stock']},
               {'op':'transform','target':'sketch','move':[1,0,0]}, {'op':'revolve_profile','name':'bad','profile':'stock'}):
        assert not s.apply_ops([op])['ok']


def test_bevel_input_limit_refuses_before_spawning(monkeypatch: pytest.MonkeyPatch) -> None:
    def forbid(*args: object, **kwargs: object) -> None:
        pytest.fail('Over-limit bevel spawned a geometry worker')
    monkeypatch.setattr(subprocess, 'Popen', forbid)
    s = Session()
    report = s.apply_ops([{'op':'create_sphere','name':'solid','segments':128,'rings':32},
                          {'op':'bevel','target':'solid'}])
    assert not report['ok'] and 'input' in report['errors'][0] and s.history()['step'] == 0
