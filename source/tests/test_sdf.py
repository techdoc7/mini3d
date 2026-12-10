import math

import numpy as np
import pytest

from mini3d.sdf import sdf_combine, sdf_create, sdf_domain, sdf_to_mesh
from mini3d.validate import inspect_mesh


@pytest.mark.parametrize('shape,args,point,expected', [
    ('sphere', {'radius': 2, 'center': [1, 2, 3]}, [1, 2, 3], -2),
    ('box', {'size': [2, 4, 6]}, [2, 3, 0], math.sqrt(2)),
    ('capsule', {'start': [-2, 0, 0], 'end': [2, 0, 0]}, [3, 0, 0], 0),
    ('torus', {'major_radius': 3, 'minor_radius': .5}, [3, 0, 0], -.5),
    ('cylinder', {'radius': 2, 'height': 4}, [3, 0, 3], math.sqrt(2)),
    ('plane', {'normal': [0, 0, 4], 'offset': 2}, [0, 0, 1], -1),
])
def test_distances(shape: str, args: dict, point: list, expected: float) -> None:
    assert sdf_create(shape, **args).evaluate(point) == pytest.approx(expected)


def test_exact_and_smoothed_boolean_signs() -> None:
    a = sdf_create(radius=2)
    b = sdf_create(radius=1, center=[1, 0, 0])
    pts = [[0, 0, 0], [1, 0, 0], [-1.5, 0, 0]]
    assert np.array_equal(sdf_combine(a, b).evaluate(pts), [-2, -1, -.5])
    assert np.array_equal(sdf_combine(a, b, mode='subtract').evaluate(pts), [0, 1, -.5])
    assert np.array_equal(sdf_combine(a, b, mode='intersect').evaluate(pts), [0, -1, 1.5])
    c = sdf_create(center=[-1, 0, 0])
    p = [0, 0, 0]
    assert sdf_combine(c, b, k=2).evaluate(p) == -.5
    assert sdf_combine(c, b, mode='intersect', k=2).evaluate(p) == .5
    assert sdf_combine(c, b, mode='subtract', k=2).evaluate(p) == .5


def test_domain_mappings_and_noise_are_reproducible() -> None:
    field = sdf_create('box', size=[4, 1, 4])
    rotated = sdf_domain(field, mode='twist', amount=90)
    assert rotated.evaluate([0, 1, 1]) < 0 < rotated.evaluate([1, 0, 1])
    k = math.radians(20)
    x, y, z = 1.5, .2, .4
    bent = sdf_domain(field, mode='bend', amount=20)
    world = [(1/k+y)*math.sin(k*x), (1/k+y)*math.cos(k*x)-1/k, z]
    assert bent.evaluate(world) == pytest.approx(field.evaluate([x, y, z]))
    sphere = sdf_create()
    repeat = sdf_domain(sphere, mode='repeat', period=[3, 0, 0])
    assert repeat.bounds() is None and repeat.evaluate([3.5, 0, 0]) == -.5
    noisy = sdf_domain(sphere, mode='noise_displace', frequency=2, amount=.25, seed=90)
    pts = np.random.default_rng(7).uniform(-2, 2, (100, 3))
    values = noisy.evaluate(pts)
    assert np.array_equal(values, np.r_[noisy.evaluate(pts[:13]), noisy.evaluate(pts[13:])])
    assert np.max(np.abs(values - sphere.evaluate(pts))) <= .25
    assert not np.array_equal(values, sdf_domain(sphere, mode='noise_displace', frequency=2, amount=.25, seed=91).evaluate(pts))


def test_chunk_sizes_produce_the_same_watertight_sphere() -> None:
    field = sdf_create(radius=2, center=[.13, -.22, .41])
    first = sdf_to_mesh(field, resolution=[27, 31, 34], chunk_size=6)
    second = sdf_to_mesh(field, resolution=[27, 31, 34], chunk_size=17)
    assert np.array_equal(first.vertices, second.vertices) and np.array_equal(first.faces, second.faces)
    report = inspect_mesh(first, 'full')
    assert report['watertight'] and report['components'] == 1 and not report['issues']
    assert report['signed_volume'] == pytest.approx(32*math.pi/3, rel=.02)
    assert np.allclose(report['bbox'], [[-1.87,-2.22,-1.59],[2.13,1.78,2.41]], atol=.04)


def test_twisted_box_resolves_checkerboard_faces_across_bricks() -> None:
    field = sdf_domain(sdf_create('box', size=[2, 1, 4]), mode='twist', amount=18)
    a = sdf_to_mesh(field, resolution=24, chunk_size=5)
    b = sdf_to_mesh(field, resolution=24, chunk_size=17)
    assert a.vertices.tobytes() == b.vertices.tobytes() and a.faces.tobytes() == b.faces.tobytes()
    report = inspect_mesh(a, 'full')
    assert report['watertight'] and not report['issues']
    assert report['volume'] == pytest.approx(8, rel=.025)


def test_repeat_with_explicit_window_preserves_separate_components() -> None:
    field = sdf_domain(sdf_create(radius=.8), mode='repeat', period=[3, 0, 0])
    mesh = sdf_to_mesh(field, bounds={'min':[-4.25,-1,-1],'max':[4.25,1,1]}, resolution=[64,20,21], chunk_size=9)
    report = inspect_mesh(mesh)
    assert report['watertight'] and report['components'] == 3
    assert report['signed_volume'] == pytest.approx(4 * math.pi * .8**3, rel=.03)


def test_mesher_only_allocates_brick_sized_sample_arrays(monkeypatch: pytest.MonkeyPatch) -> None:
    from mini3d.sdf import meshing

    original = meshing._samples
    observed = set()

    def check(*args: object) -> np.ndarray:
        block = original(*args)
        assert max(block.shape) <= 10 and block.size <= 10**3
        observed.add(block.shape)
        return block

    monkeypatch.setattr(meshing, '_samples', check)
    result = sdf_to_mesh(sdf_create(), resolution=[45,37,29], chunk_size=9)
    assert observed and inspect_mesh(result)['watertight']


def test_subtracted_cavity_winds_inward() -> None:
    field = sdf_combine(sdf_create(radius=2), sdf_create(), mode='subtract')
    mesh = sdf_to_mesh(field, resolution=36, chunk_size=7)
    report = inspect_mesh(mesh)
    assert report['watertight'] and report['components'] == 2
    assert report['signed_volume'] == pytest.approx(4*math.pi/3 * 7, rel=.025)


def test_explicit_clip_and_unbounded_field_policy() -> None:
    plane = sdf_create('plane')
    with pytest.raises(ValueError, match='bounds'):
        sdf_to_mesh(plane)
    region = {'min': [-1,-1,-1], 'max': [1,1,1]}
    with pytest.raises(ValueError, match='boundary'):
        sdf_to_mesh(plane, bounds=region, resolution=16)
    mesh = sdf_to_mesh(plane, bounds=region, resolution=16, allow_open=True)
    report = inspect_mesh(mesh)
    assert not report['watertight'] and any(issue['code'] == 'boundary_edges' for issue in report['issues'])
    assert np.all(mesh.vertices[:, 2] == 0)
    a, b, c = mesh.vertices[mesh.faces].transpose(1,0,2)
    assert np.all(np.cross(b-a,c-a)[:, 2] > 0)


def test_field_reuse_is_bounded_and_invalid_parameters_rejected() -> None:
    field = sdf_create()
    with pytest.raises(ValueError, match='expression'):
        for _ in range(12):
            field = sdf_combine(field, field)
    with pytest.raises(ValueError, match='period'):
        sdf_domain(sdf_create(radius=2), mode='repeat', period=[3,0,0])
    with pytest.raises(ValueError, match='bend'):
        sdf_domain(sdf_create(radius=2), mode='bend', amount=100)
    with pytest.raises(ValueError, match='radius'):
        sdf_create('torus', major_radius=1, minor_radius=2)
