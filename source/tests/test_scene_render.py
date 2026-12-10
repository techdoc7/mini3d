import base64
import hashlib
import json
import struct
import subprocess
import zlib
from pathlib import Path

import numpy as np
import pytest

from mini3d.limits import memory_usage
from mini3d.render.overlay import AXIS, CUT, ISSUE
from mini3d.scene import Session


def _ok(result: dict) -> dict:
    assert result['ok'], result['errors']
    json.dumps(result, allow_nan=False)
    return result


def _pixels(result: dict) -> np.ndarray:
    assert result['image']['mime_type'] == 'image/png'
    buf = base64.b64decode(result['image']['data'], validate=True)
    assert buf[:8] == b'\x89PNG\r\n\x1a\n'
    w, h, depth, color = struct.unpack_from('>IIBB', buf, 16)
    assert (depth, color) == (8, 2) and (w, h) == (result['width'], result['height'])
    size, tag = struct.unpack_from('>I4s', buf, 33)
    assert tag == b'IDAT'
    rows = np.frombuffer(zlib.decompress(buf[41:41 + size]), dtype=np.uint8).reshape(h, 3*w + 1)
    assert (rows[:, 0] == 0).all()
    return rows[:, 1:].reshape(h, w, 3)


def test_default_sheet_and_source_measurements_preserve_scene(tmp_path: Path) -> None:
    s = Session(workspace=tmp_path)
    _ok(s.apply_ops([{'op': 'create_box', 'name': 'block', 'size': [2, 3, 4]}]))
    snapshot = s.scene
    result = _ok(s.render())
    image = _pixels(result)
    assert image.shape == (512, 512, 3)
    assert result['views'] == ['front', 'right', 'top', 'perspective']
    assert result['bbox'] == [[-1, -1.5, -2], [1, 1.5, 2]] and result['volume'] == 24
    assert result['watertight'] and result['faces'] == 12 and result['issue_count'] == 0
    assert not result['preview_lod'] and 'watertight: yes' in result['summary']
    for tile in (image[:255, :255], image[:255, 257:], image[257:, :255], image[257:, 257:]):
        assert all(np.any((tile == color).all(axis=2)) for color in AXIS)
        assert np.unique(tile.reshape(-1, 3), axis=0).shape[0] >= 7
    assert s.scene is snapshot and s.history()['step'] == 1 and result['changed'] == []
    assert not list(tmp_path.iterdir())


def test_depth_normals_wire_and_section_are_distinct() -> None:
    s = Session()
    _ok(s.apply_ops([{'op': 'create_box', 'name': 'b', 'size': [3, 2, 4]}]))
    solid = _pixels(_ok(s.render('front', size=201, highlight_issues=False)))
    normals = _pixels(_ok(s.render('front', size=201, mode='normals', highlight_issues=False)))
    depth = _pixels(_ok(s.render('front', size=201, mode='depth', highlight_issues=False)))
    wire = _pixels(_ok(s.render('front', size=201, wireframe=True, highlight_issues=False)))
    assert np.any((normals == [128, 0, 128]).all(axis=2))
    assert np.any((depth == [255, 255, 255]).all(axis=2))
    assert np.count_nonzero((solid != wire).any(axis=2)) > 30
    clipped = _ok(s.render('front', size=201, section={'normal': [7, 0, 0], 'offset': 0}))
    image = _pixels(clipped)
    assert clipped['volume'] == 24 and clipped['bbox'] == [[-1.5, -1, -2], [1.5, 1, 2]]
    rim = image[30:150, :, :].astype(np.int16)
    assert np.any((rim[..., 0] >= CUT[0] - 45) & (rim[..., 2] <= CUT[2] + 30))
    assert np.count_nonzero((image[56:130, 105:170] != [22, 31, 43]).any(axis=2)) == 0


def test_focus_object_group_preserves_color_and_region_clips_world_geometry() -> None:
    s = Session()
    _ok(s.apply_ops([{'op': 'create_box', 'name': 'b', 'size': [4, 4, 4]},
                     {'op': 'create_box', 'name': 'c'}, {'op': 'transform', 'target': 'c', 'move': [30, 0, 0]},
                     {'op': 'group', 'name': 'fixture', 'members': ['b']}]))
    isolated = _ok(s.render('top', focus='b', size=160))
    grouped = _ok(s.render('top', focus='fixture', size=160))
    assert grouped['image'] == isolated['image'] and isolated['volume'] == 64
    region = {'min': [-1, -1, 1], 'max': [1, 1, 3]}
    focused = _ok(s.render('top', focus=region, size=160))
    assert focused['frame_bbox'] == [region['min'], region['max']]
    assert focused['faces'] == 24 and 0 < focused['drawn_faces'] < 24
    assert np.any((_pixels(focused)[50:100] != [22, 31, 43]).any(axis=2))


def test_issue_highlight_and_bounded_spatial_report() -> None:
    s = Session()
    _ok(s.apply_ops([{'op': 'create_mesh', 'name': 'crossing',
                     'vertices': [[-1,-1,0],[1,-1,0],[0,1,0],[-1,0,-1],[1,0,-1],[0,0,1]],
                     'faces': [[0,1,2],[3,4,5]]}]))
    shown = _ok(s.render('perspective', size=192))
    hidden = _ok(s.render('perspective', size=192, highlight_issues=False))
    assert shown['intersection_search_complete'] and any('self_intersections' in w for w in shown['warnings'])
    assert hidden['intersection_search_complete'] is None
    assert np.any((_pixels(shown) == ISSUE).all(axis=2))
    assert not np.any((_pixels(hidden) == ISSUE).all(axis=2))


def test_preview_budget_preserves_source_mesh_and_png_is_stable_across_workers() -> None:
    s = Session(preview_face_cap=2000)
    _ok(s.apply_ops([{'op': 'create_torus', 'name': 'ring', 'segments': 80, 'sides': 40}]))
    a = _ok(s.render(size=257, highlight_issues=False))
    b = _ok(s.render(size=257, highlight_issues=False))
    assert a['preview_lod'] and a['preview_faces'] <= 2000 < a['faces'] == 6400
    assert a['volume'] == pytest.approx(s.scene.objects['ring'].mesh.volume())
    assert len(s.scene.objects['ring'].mesh.faces) == 6400
    assert hashlib.sha256(base64.b64decode(a['image']['data'])).digest() == hashlib.sha256(base64.b64decode(b['image']['data'])).digest()


@pytest.mark.parametrize('args', [{'size': 1025}, {'size': True}, {'views': 'back'}, {'mode': 'light'},
    {'wireframe': 1}, {'section': {'normal': [0, 0, 0], 'offset': 0}}, {'focus': 'missing'},
    {'focus': {'min': [1, 0, 0], 'max': [0, 1, 1]}}, {'section': {'normal': [1, 0, 0], 'offset': float('nan')}}])
def test_invalid_render_options_are_agent_readable(args: dict) -> None:
    result = Session().render(**args)
    assert not result['ok'] and result['errors'] and not result['changed'] and 'image' not in result


def test_empty_render_is_a_valid_png_and_does_not_claim_a_solid() -> None:
    report = _ok(Session().render(size=128))
    assert _pixels(report).shape == (128, 128, 3)
    assert not report['watertight'] and report['faces'] == 0 and report['volume'] is None


def test_render_memory_refusal_happens_before_worker(monkeypatch: pytest.MonkeyPatch) -> None:
    rss, peak = memory_usage()
    session = Session(memory_budget_bytes=(rss or peak) + 110_000_000)
    _ok(session.apply_ops([{'op': 'create_sphere', 'name': 'b', 'segments': 128, 'rings': 32}]))

    def forbidden(*args: object, **kwargs: object) -> None:
        pytest.fail('Over-budget render launched a worker')

    monkeypatch.setattr(subprocess, 'Popen', forbidden)
    result = session.render()
    assert not result['ok'] and 'budget' in result['errors'][0] and session.history()['step'] == 1


def test_memory_guard_can_choose_a_smaller_preview_without_changing_resolution() -> None:
    rss, peak = memory_usage()
    s = Session(memory_budget_bytes=(rss or peak) + 149_000_000)
    _ok(s.apply_ops([{'op': 'create_torus', 'name': 'ring', 'segments': 128, 'sides': 96}]))
    report = _ok(s.render('top', size=1024, focus={'min': [-3, -3, -1], 'max': [3, 3, 1]},
                         section={'normal': [0, 0, 1], 'offset': .25}, highlight_issues=False))
    assert report['preview_lod'] and 0 < report['preview_faces'] <= report['preview_face_cap'] < report['faces']
    assert any('budget lowered' in warning for warning in report['warnings'])
    assert _pixels(report).shape == (1024, 1024, 3) and s.history()['step'] == 1


@pytest.mark.parametrize('scale', [1e-20, 1e20])
def test_autoframe_is_scale_independent(scale: float) -> None:
    s = Session()
    _ok(s.apply_ops([{'op': 'create_box', 'name': 'part', 'size': [scale, scale, scale]}]))
    image = _pixels(_ok(s.render('front', size=176, mode='normals')))
    row, col = np.nonzero((image == [128, 0, 128]).all(axis=2))
    assert len(row) > 5000 and col.min() >= 8 and col.max() < 168 and row.min() > 14 and row.max() < 150
