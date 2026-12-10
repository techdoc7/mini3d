import subprocess
from pathlib import Path

import pytest

from mini3d.export import encode_glb
from mini3d.limits import memory_usage
from mini3d.scene import Session


def _ok(report: dict) -> dict:
    assert report['ok'], report['errors']
    return report


def test_sdf_names_immutable_replay_and_export(tmp_path: Path) -> None:
    scene = Session(workspace=tmp_path, cache_entries=0)
    first = _ok(scene.apply_ops([{'op':'sdf_create','name':'field','radius':2},
        {'op':'duplicate','target':'field','name':'keep'}, {'op':'sdf_create','name':'other','center':[2,0,0]},
        {'op':'sdf_combine','target':'field','other':'other','k':.7},
        {'op':'sdf_domain','target':'field','mode':'noise_displace','amount':.04,'seed':81},
        {'op':'sdf_to_mesh','name':'body','field':'field','resolution':[31,24,24],'chunk_size':7}]))
    assert first['step'] == 6 and set(first['changed']) == {'field','keep','other','body'}
    assert scene.scene.sdfs['keep'].nodes == 1 and scene.scene.sdfs['field'].nodes == 4
    assert _ok(scene.inspect('field'))['sdfs'][0]['nodes'] == 4
    checked = _ok(scene.inspect('body','full'))
    assert checked['watertight'] and not checked['issue_count']
    before = encode_glb(scene.scene.objects['body'].mesh)
    assert _ok(scene.export(path='body.glb'))['faces'] == checked['faces']
    _ok(scene.history('undo'))
    assert not scene.scene.objects and 'field' in scene.scene.sdfs
    _ok(scene.history('redo'))
    _ok(scene.rebuild())
    fresh = Session(workspace=tmp_path)
    _ok(fresh.replay(scene.history()['ops']))
    assert before == encode_glb(fresh.scene.objects['body'].mesh) == encode_glb(scene.scene.objects['body'].mesh)


def test_sdf_name_edits_and_missing_geometry_errors() -> None:
    scene = Session()
    _ok(scene.apply_ops([{'op':'sdf_create','name':'first'}, {'op':'rename','target':'first','name':'ball'},
        {'op':'duplicate','target':'ball','name':'copy'}, {'op':'delete','target':'ball'}]))
    assert list(scene.scene.sdfs) == ['copy']
    assert 'sdf_to_mesh' in scene.render(focus='copy')['errors'][0]
    for op in ({'op':'create_box','name':'copy'}, {'op':'group','name':'g','members':['copy']},
               {'op':'transform','target':'copy','move':[1,0,0]}, {'op':'sdf_to_mesh','name':'m','field':'ball'}):
        assert not scene.apply_ops([op])['ok']


def test_sdf_worker_refusal_keeps_prior_snapshot_and_redo() -> None:
    scene = Session()
    _ok(scene.apply_ops([{'op':'sdf_create','name':'body'}, {'op':'rename','target':'body','name':'old'}]))
    _ok(scene.history('undo'))
    before = scene.scene
    failed = scene.apply_ops([{'op':'sdf_domain','target':'body','mode':'noise_displace','amount':.4},
        {'op':'sdf_to_mesh','name':'tube','field':'body','resolution':16,
         'bounds':{'min':[-.5,-.5,-.5],'max':[.5,.5,.5]}}])
    assert not failed['ok'] and 'boundary' in failed['errors'][0]
    assert scene.scene is before and scene.history()['total'] == 2
    _ok(scene.history('redo'))


def test_budget_and_field_work_refuse_before_spawning_worker(monkeypatch: pytest.MonkeyPatch) -> None:
    rss, peak = memory_usage()
    scene = Session(memory_budget_bytes=(rss or peak) + 130_000_000)
    _ok(scene.apply_ops([{'op':'sdf_create','name':'body'}]))

    def no_worker(*args: object, **kwargs: object) -> None:
        pytest.fail('Over-budget SDF started a worker')

    monkeypatch.setattr(subprocess, 'Popen', no_worker)
    refused = scene.apply_ops([{'op':'sdf_to_mesh','name':'too_dense','field':'body','resolution':512}])
    assert not refused['ok'] and 'resolution' in refused['errors'][0] and 'budget' in refused['errors'][0]
    work = scene.apply_ops([{'op':'sdf_domain','target':'body','mode':'noise_displace','amount':.1},
                            {'op':'sdf_to_mesh','name':'too_dense','field':'body','resolution':512}])
    assert not work['ok'] and 'sampling work' in work['errors'][0]
    assert scene.history()['step'] == 1 and scene.scene.sdfs['body'].nodes == 1
