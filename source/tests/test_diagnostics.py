import base64
import json
import math
import struct
import subprocess
import sys
import zlib
from pathlib import Path

import numpy as np
import pytest

from benchmarks.m10 import console_ops
from benchmarks.m11 import recipe as final_recipe
from benchmarks.m1_gallery import gallery_pixels
from benchmarks.m2_gallery import stand_pixels
from benchmarks.m3_gallery import housing_pixels
from benchmarks.m4_gallery import wheel_session
from benchmarks.m6 import EXPECTED_VOLUME, bracket_session
from benchmarks.m7 import recipe, vase_volume
from benchmarks.m8 import collar_ops
from benchmarks.m9 import pup_ops
from mini3d.scene import Session

ROOT = Path(__file__).resolve().parents[1]


def _decode_projection(png: bytes) -> np.ndarray:
    width, height = struct.unpack_from('>II', png, 16)
    length, kind = struct.unpack_from('>I4s', png, 33)
    assert kind == b'IDAT'
    rows = np.frombuffer(zlib.decompress(png[41:41 + length]), dtype=np.uint8).reshape(height, width * 3 + 1)
    assert not rows[:, 0].any()
    return rows[:, 1:].reshape(height, width, 3)


def _assert_projection(filename: str, pixels: np.ndarray, *, mean_limit: float = .1) -> None:
    reference = _decode_projection((ROOT / 'docs/images' / filename).read_bytes())
    error = np.abs(reference.astype(np.int16) - pixels)
    # Allow subpixel ties on different CPUs; missing geometry changes whole panels.
    assert error.mean() < mean_limit and np.mean(error > 32) < .001


def test_wire_projection_matches_reference() -> None:
    _assert_projection('m1-primitives.png', gallery_pixels())


def test_scene_projection_and_dimensions_match_the_stand_workflow() -> None:
    pixels, checks = stand_pixels()
    _assert_projection('m2-stand.png', pixels)
    assert checks['bounds'] == ((-20, -11, 0), (20, 11, 24))
    post_area = 16 * 2**2 * math.sin(math.tau / 16) / 2
    assert checks['summed_volume'] == pytest.approx(40*22*4 + 36*6*4 + 2*16*post_area, rel=1e-6)
    assert checks['boundary_edges'] == 0 and '152 triangles' in checks['summary']


def test_housing_workflow_repair_matches_measurements_and_reference_image() -> None:
    pixels, reports = housing_pixels()
    _assert_projection('m3-repair.png', pixels)
    assert reports['before']['volume'] is None and not reports['before']['watertight']
    assert reports['repair']['repairs']['housing']['holes_filled'] == 1
    assert reports['after']['watertight'] and reports['after']['issue_count'] == 0
    assert reports['after']['volume'] == 24 and reports['after']['surface_area'] == 52


def test_labeled_contact_sheet_and_section_match_reference_images() -> None:
    session = wheel_session()
    for filename, options in [('m4-contact-sheet.png', {}), ('m4-section.png', {
            'views': 'perspective', 'size': 384, 'section': {'normal': [1, 0, 0], 'offset': 0}})]:
        result = session.render(**options)
        assert result['ok'], result['errors']
        assert result['faces'] == 2876 and result['watertight'] and result['issue_count'] == 0
        assert np.allclose(result['bbox'], [[-20, -11, 0], [20, 11, 28.85]])
        pixels = _decode_projection(base64.b64decode(result['image']['data']))
        _assert_projection(filename, pixels, mean_limit=.2)


def test_bracket_boolean_dimensions_and_render() -> None:
    session, _ = bracket_session()
    found = session.inspect('bracket', 'full')
    assert found['ok'] and found['watertight'] and found['issue_count'] == 0
    assert found['bbox'] == [[-24, -15, 0], [24, 15, 27]]
    assert found['volume'] == pytest.approx(EXPECTED_VOLUME, rel=2e-6)
    shown = session.render()
    assert shown['ok'], shown['errors']
    png = base64.b64decode(shown['image']['data'], validate=True)
    _assert_projection('m6-bracket.png', _decode_projection(png), mean_limit=.2)


def test_revolved_vase_volume_and_render() -> None:
    ops = recipe('## Revolve a hollow vase')
    session = Session()
    result = session.apply_ops(ops)
    assert result['ok'], result['errors']
    report = session.inspect('vase', 'full')
    assert report['ok'] and report['watertight'] and not report['issue_count']
    assert report['bbox'] == [[-12, -12, 0], [12, 12, 35]]
    assert report['volume'] == pytest.approx(vase_volume(ops), rel=2e-6)
    shown = session.render(focus='vase')
    assert shown['ok'], shown['errors']
    png = base64.b64decode(shown['image']['data'], validate=True)
    _assert_projection('m7-vase.png', _decode_projection(png), mean_limit=.2)


def test_modified_collar_retains_its_bore_and_rendered_silhouette() -> None:
    session = Session()
    applied = session.apply_ops(collar_ops())
    assert applied['ok'], applied['errors']
    simplified = session.inspect('collar', 'full')
    assert simplified['ok'] and simplified['watertight'] and simplified['issue_count'] == 0
    assert simplified['faces'] == 1600 and simplified['volume'] == pytest.approx(3053, rel=.005)
    assert simplified['objects'][0]['checks']['self_intersections']['complete']
    mesh = session.scene.objects['collar'].mesh
    assert 2 * len(mesh.vertices) == len(mesh.faces)  # closed genus-one collar
    shown = session.render(focus='collar')
    assert shown['ok'] and not shown['preview_lod']
    pixels = _decode_projection(base64.b64decode(shown['image']['data'], validate=True))
    reference = _decode_projection((ROOT / 'docs/images/m8-collar.png').read_bytes())
    # Symmetric quadric costs can break ties differently on different CPUs. Compare
    # the silhouette objectively, and allow small shading changes between triangulations.
    background = np.array([22, 31, 43])
    assert np.mean((pixels == background).all(axis=2) != (reference == background).all(axis=2)) < .006
    assert np.abs(reference.astype(np.int16) - pixels).mean() < 1.5


def test_sdf_creature_reference_and_bounded_full_inspection() -> None:
    session = Session()
    made = session.apply_ops(pup_ops())
    assert made['ok'], made['errors']
    report = session.inspect('pup_mesh', 'full')
    assert report['ok'] and report['watertight'] and report['issue_count'] == 0
    assert report['objects'][0]['components'] == 1 and report['volume'] == pytest.approx(99.92, rel=.005)
    image = session.render(focus='pup_mesh')
    assert image['ok'], image['errors']
    pixels = _decode_projection(base64.b64decode(image['image']['data'], validate=True))
    _assert_projection('m9-pup.png', pixels, mean_limit=.3)


def test_control_console_materials_render_in_solid_preview() -> None:
    session = Session()
    made = session.apply_ops(console_ops())
    assert made['ok'], made['errors']
    shown = session.render(focus='console')
    assert shown['ok'] and shown['watertight'] and shown['issue_count'] == 0
    pixels = _decode_projection(base64.b64decode(shown['image']['data'], validate=True))
    _assert_projection('m10-console.png', pixels, mean_limit=.2)


@pytest.mark.parametrize('name,bounds,parts', [
    ('mug', [[-39, -39, 0], [73, 39, 80]], 1),
    ('chair', [[-220, -210, 0], [220, 241, 861]], 9),
    ('gear', [[-27.79129, -27.79129, 0], [27.79129, 27.79129, 9]], 1),
])
def test_final_recipes_match_solid_measurements_and_contact_sheets(name: str, bounds: list, parts: int) -> None:
    ops = final_recipe(name)
    session = Session(cache_entries=0)
    made = session.apply_ops(ops)
    assert made['ok'], made['errors']
    report = session.inspect(name, 'full')
    assert report['ok'] and report['watertight'] and report['issue_count'] == 0
    assert np.allclose(report['bbox'], bounds, atol=1e-4)
    objects = report['objects']
    assert len(objects) == parts and all(obj['components'] == 1 for obj in objects)
    assert all(obj['checks']['self_intersections']['complete'] for obj in objects)
    if name == 'chair':
        expected_leg = 416 / 3 * (34**2 + 34*48 + 48**2)
        legs = [obj for obj in objects if obj['name'].startswith('leg_')]
        assert len(legs) == 4 and all(obj['volume'] == pytest.approx(expected_leg) for obj in legs)
        assert all(obj['bbox'][0][2] == 0 and obj['bbox'][1][2] == 416 for obj in legs)
    else:
        # For a closed connected triangle surface, V = F/2 means one through-hole.
        assert 2 * report['vertices'] == report['faces']
        if name == 'gear':
            root_arc, flank, tip = map(math.radians, (5, 3, 14))
            area = 6 * (2 * 22**2 * math.sin(root_arc) + 2 * 22*28 * math.sin(flank) + 28**2 * math.sin(tip))
            bore = 2 * math.sqrt(3) * 8**2  # hexagon with 8 mm apothem
            assert report['faces'] == 264 and report['volume'] == pytest.approx(9 * (area - bore), rel=3e-6)
        else:
            assert report['volume'] == pytest.approx(98_276.59, rel=3e-5)

    image = session.render(focus=name)
    assert image['ok'], image['errors']
    pixels = _decode_projection(base64.b64decode(image['image']['data'], validate=True))
    _assert_projection(f'm11-{name}.png', pixels, mean_limit=.3)

    if name == 'mug':
        solid = session.scene.objects[name].mesh
        assert session.history('goto', 2)['ok']
        assert session.scene.objects[name].mesh.signed_volume() == pytest.approx(vase_volume(ops), rel=1e-6)
        assert session.history('goto', len(ops))['ok']
        restored = session.scene.objects[name].mesh
        assert restored.vertices.tobytes() == solid.vertices.tobytes()
        assert restored.faces.tobytes() == solid.faces.tobytes()


def test_modifier_host_and_worker_fit_normal_work_target() -> None:
    data = json.loads(subprocess.check_output([sys.executable, '-m', 'benchmarks.m8'], cwd=ROOT, text=True, timeout=90))
    assert not data['numpy_at_idle'] and data['source_faces'] == 960 and data['watertight']
    for name, faces in [('subdivide', 15360), ('smooth', 15360), ('simplify', 1600)]:
        step = data['operations'][name]
        assert step['faces'] == faces and 0 < step['worker_peak_bytes'] < step['peak_upper_bound_bytes'] <= 300_000_000


@pytest.mark.parametrize('scenario,faces,peak_limit', [('normal', 16384, 300_000_000), ('max', 262144, 1_000_000_000)])
def test_process_memory_on_defined_workloads(scenario: str, faces: int, peak_limit: int) -> None:
    data = json.loads(subprocess.check_output([sys.executable, '-m', 'benchmarks.m1', '--probe', scenario],
                                              cwd=ROOT, text=True, timeout=90))
    assert not data['numpy_at_idle'] and data['faces'] == faces
    if data['idle_rss_bytes'] is not None:
        assert 0 < data['idle_rss_bytes'] <= 80_000_000
    assert 0 < data['peak_rss_bytes'] <= peak_limit


@pytest.mark.parametrize('scenario,faces,limit', [('normal', 32768, 300_000_000), ('max', 524288, 1_000_000_000)])
def test_scene_host_and_worker_peak_bound(scenario: str, faces: int, limit: int) -> None:
    data = json.loads(subprocess.check_output([sys.executable, '-m', 'benchmarks.m2', '--probe', scenario],
                                              cwd=ROOT, text=True, timeout=90))
    assert not data['numpy_at_idle'] and data['faces'] == faces and data['cached_navigation_worker_bytes'] == 0
    if data['idle_rss_bytes'] is not None:
        assert 0 < data['idle_rss_bytes'] <= 80_000_000
    assert 0 < data['worker_peak_bytes'] < data['sum_of_peak_bytes'] <= limit


def test_guarded_validation_and_repair_memory_on_normal_workload() -> None:
    data = json.loads(subprocess.check_output([sys.executable, '-m', 'benchmarks.m3', '--probe', 'normal'],
                                              cwd=ROOT, text=True, timeout=90))
    assert not data['numpy_at_idle'] and data['faces'] == 16384
    assert not data['repair']['changed'] and data['full']['issue_count'] == 0
    for operation in ('summary', 'full', 'repair'):
        assert 0 < data[operation]['worker_peak_bytes'] < data[operation]['sum_of_peak_bytes'] <= 300_000_000


def test_512_contact_sheet_memory_on_near_100k_triangles() -> None:
    data = json.loads(subprocess.check_output([sys.executable, '-m', 'benchmarks.m4', '--probe', 'normal'],
                                              cwd=ROOT, text=True, timeout=90))
    assert not data['numpy_at_idle']
    for variant in ('default', 'wire_no_highlights'):
        run = data[variant]
        assert run['width'] == 512 and run['source_faces'] == run['preview_faces'] == 98304
        assert not run['preview_lod'] and 0 < run['worker_peak_bytes'] < run['sum_of_peak_bytes'] <= 300_000_000
