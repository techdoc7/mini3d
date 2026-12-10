import os
import subprocess
from pathlib import Path

import pytest

from mini3d.core import create_box
from mini3d.export import encode_glb, encode_obj
from mini3d.limits import memory_usage
from mini3d.material import Material
from mini3d.registry import MAX_IMPORT_FILE_BYTES
from mini3d.scene import Session


def _ok(report: dict) -> dict:
    assert report['ok'], report['errors']
    return report


def test_import_and_appearance_survive_history_without_source(tmp_path: Path) -> None:
    source = tmp_path / 'source.glb'
    box = create_box([2, 3, 5])
    matte = Material([.2, .45, .75], .1, .8)
    source.write_bytes(encode_glb(box, units='cm', material=matte))
    session = Session(workspace=tmp_path, cache_entries=0)
    _ok(session.new_scene('in'))
    _ok(session.apply_ops([
        {'op': 'import_mesh', 'name': 'base', 'path': source.name},
        {'op': 'duplicate', 'target': 'base', 'name': 'sibling'},
        {'op': 'set_material', 'target': 'sibling', 'material': {'base_color': [.9, .1, .05]}},
        {'op': 'transform', 'target': 'sibling', 'move': [3, 0, 0]},
        {'op': 'rename', 'target': 'sibling', 'name': 'accent'},
    ]))
    base, accent = session.scene.objects.values()
    assert base.mesh.signed_volume() == pytest.approx(30 * (1 / 2.54)**3)
    assert base.material == matte and accent.material == Material((.9, .1, .05))
    report = _ok(session.inspect())
    assert [obj['material'] for obj in report['objects']] == [base.material.as_dict(), accent.material.as_dict()]
    _ok(session.export(path='before.glb'))
    assert any('geometry only' in w for w in _ok(session.export(path='model.obj', format='obj'))['warnings'])
    source.unlink()
    log = _ok(session.history())
    assert log['ops'][0]['path'] is None and log['ops'][0]['snapshot']['vertex_count'] == 8
    other = Session(workspace=tmp_path / '.', cache_entries=0)
    _ok(other.replay(log['ops'], units=log['units']))
    _ok(session.history('goto', 0))
    _ok(session.history('goto', 5))
    _ok(session.rebuild())
    for copy in (session, other):
        _ok(copy.export(path='after.glb'))
        assert (tmp_path / 'before.glb').read_bytes() == (tmp_path / 'after.glb').read_bytes()


def test_group_material_edit_reuses_mesh_and_clears_on_undo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    session = Session(workspace=tmp_path)
    _ok(session.apply_ops([
        {'op': 'create_box', 'name': 'a'}, {'op': 'duplicate', 'target': 'a', 'name': 'b'},
        {'op': 'group', 'name': 'assembly', 'members': ['a', 'b']},
    ]))
    mesh = session.scene.objects['a'].mesh

    def no_worker(*args: object, **kwargs: object) -> None:
        pytest.fail('A material-only edit started a geometry worker')

    monkeypatch.setattr(subprocess, 'Popen', no_worker)
    edit = _ok(session.apply_ops([{'op': 'set_material', 'target': 'assembly', 'material': {'metallic': 1}}]))
    assert edit['changed'] == ['a', 'b'] and not edit['worker_peak_bytes']
    assert all(obj.mesh is mesh and obj.material == Material(metallic=1) for obj in session.scene.objects.values())
    assert _ok(session.history('undo'))['changed'] == ['a', 'b']
    assert all(obj.material is None for obj in session.scene.objects.values())
    _ok(session.history('redo'))
    _ok(session.apply_ops([{'op': 'set_material', 'target': 'a', 'material': None},
                          {'op': 'delete', 'target': 'b'}, {'op': 'duplicate', 'target': 'a', 'name': 'b'}]))
    assert all(obj.material is None for obj in session.scene.objects.values())


def test_failed_import_retains_scene_and_redo(tmp_path: Path) -> None:
    (tmp_path / 'bad.obj').write_bytes(b'v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 9\n')
    source = tmp_path / 'box.obj'
    source.write_bytes(encode_obj(create_box()))
    session = Session(workspace=tmp_path)
    _ok(session.apply_ops([{'op': 'create_box', 'name': 'original'},
                          {'op': 'rename', 'target': 'original', 'name': 'renamed'}]))
    _ok(session.history('undo'))
    before = session.scene
    imported = {'op': 'import_mesh', 'name': 'imported', 'path': source.name}
    failed = session.apply_ops([{'op': 'set_material', 'target': 'original', 'material': {}}, imported,
                              {'op': 'import_mesh', 'name': 'bad', 'path': 'bad.obj'}])
    assert not failed['ok'] and 'ops[2]' in failed['errors'][0] and 'index out of range' in failed['errors'][0]
    assert session.scene is before and _ok(session.history())['total'] == 2
    _ok(session.history('redo'))


def test_import_path_and_budget_refusals_happen_before_spawn(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / 'shape.obj'
    source.write_bytes(encode_obj(create_box()))
    with (tmp_path / 'large.stl').open('wb') as file:
        file.truncate(MAX_IMPORT_FILE_BYTES + 1)
    os.link(source, tmp_path / 'hardlink.obj')
    rss, peak = memory_usage()
    session = Session(workspace=tmp_path, memory_budget_bytes=(rss or peak) + 32_000_000)

    def no_worker(*args: object, **kwargs: object) -> None:
        pytest.fail('Import started a worker before path or budget validation')

    monkeypatch.setattr(subprocess, 'Popen', no_worker)
    for path, reason in (('../shape.obj', 'Unsafe path'), ('hardlink.obj', 'hard links'),
                         ('large.stl', 'file exceeds'), ('missing.obj', 'not found')):
        report = session.apply_ops([{'op': 'import_mesh', 'name': 'x', 'path': path}])
        assert not report['ok'] and reason in report['errors'][0]
    (tmp_path / 'hardlink.obj').unlink()
    report = session.apply_ops([{'op': 'import_mesh', 'name': 'x', 'path': source.name}])
    assert not report['ok'] and 'Memory budget exceeded' in report['errors'][0]
    assert _ok(session.history())['step'] == 0


def test_import_worker_deadline_keeps_scene_and_reaps_worker(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from mini3d.limits import Guard
    from mini3d.scene import runner

    source = tmp_path / 'shape.obj'
    source.write_bytes(encode_obj(create_box()))
    session = Session(workspace=tmp_path)
    before = session.scene
    wait = runner._wait
    workers = []

    def expire(process: subprocess.Popen, guard: Guard) -> None:
        workers.append(process)
        guard.end = 0
        wait(process, guard)

    monkeypatch.setattr(runner, '_wait', expire)
    report = session.apply_ops([{'op': 'import_mesh', 'name': 'x', 'path': source.name}])
    assert not report['ok'] and 'timed out' in report['errors'][0]
    assert len(workers) == 1 and workers[0].poll() is not None
    assert session.scene is before and _ok(session.history())['step'] == 0
