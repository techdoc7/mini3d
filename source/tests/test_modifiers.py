import math
from collections.abc import Callable

import numpy as np
import pytest

from mini3d.core import Mesh, create_box, create_sphere, create_torus, simplify, smooth, subdivide
from mini3d.validate import inspect_mesh


def _tetra() -> Mesh:
    return Mesh([[1,1,1], [1,-1,-1], [-1,1,-1], [-1,-1,1]],
                [[0,1,2], [0,3,1], [0,2,3], [1,3,2]])


def _patch() -> Mesh:
    return Mesh([[-1,-1,0], [1,-1,0], [1,1,0], [-1,1,0], [0,0,1], [9,7,5]],
                [[0,1,4], [1,2,4], [2,3,4], [3,0,4]])


def test_loop_tetrahedron_shares_edges_and_uses_exact_stencils() -> None:
    source = _tetra()
    result = subdivide(source)
    assert (len(result.faces), len(result.vertices)) == (16, 10)
    assert np.array_equal(result.vertices[:4], source.vertices * .25)
    a, b, c, d = source.vertices
    assert np.array_equal(result.vertices[4], 3/8 * (a+b) + 1/8 * (c+d))
    assert result.vertices.dtype == np.float32 and result.faces.dtype == np.uint32
    assert inspect_mesh(result)['watertight'] and result.signed_volume() > 0
    assert len(subdivide(source, levels=4).faces) == 4 * 4**4


def test_loop_boundary_and_extraordinary_valence() -> None:
    mesh = _patch()
    result = subdivide(mesh)
    assert np.array_equal(result.vertices[0], [-.75,-.75,0])
    assert np.array_equal(result.vertices[6], [0,-1,0])  # first (0,1) boundary edge
    assert np.array_equal(result.vertices[5], mesh.vertices[5])  # isolated data
    beta = (5/8 - (3/8 + math.cos(math.tau / 4)/4)**2) / 4
    assert result.vertices[4,2] == pytest.approx(1 - 4*beta)
    report = inspect_mesh(result)
    assert {i['code']:i['count'] for i in report['issues']} == {'boundary_edges':8}


def test_laplacian_is_simultaneous_and_respects_pinned_or_sliding_rim() -> None:
    mesh = _patch()
    result = smooth(mesh, method='laplacian', strength=.5, iterations=1)
    assert np.array_equal(result.faces, mesh.faces) and np.array_equal(result.vertices[:4], mesh.vertices[:4])
    assert result.vertices[4,2] == .5 and np.array_equal(result.vertices[5], mesh.vertices[5])
    free = smooth(mesh, method='laplacian', preserve_boundary=False, iterations=1, strength=.5)
    assert np.array_equal(free.vertices[0], [-.5,-.5,0])
    assert np.array_equal(free.vertices[4], [0,0,.5])
    assert mesh.vertices[4,2] == 1


def test_taubin_weights_and_reduced_shrinkage() -> None:
    mesh = _patch()
    result = smooth(mesh, iterations=1, strength=.5)
    assert result.vertices[4,2] == pytest.approx(.5 * (1 + .5/(1-.1*.5)))
    sphere = create_sphere(3, 24, 12)
    lap = smooth(sphere, method='laplacian', iterations=4)
    taubin = smooth(sphere, method='taubin', iterations=4)
    assert abs(taubin.volume() - sphere.volume()) < abs(lap.volume() - sphere.volume()) / 4
    assert not inspect_mesh(taubin, 'full')['issues']


def test_simplify_sphere_preserves_topology_and_geometry() -> None:
    mesh = create_sphere(2, 32, 16)
    out = simplify(mesh, target_faces=240)
    assert len(out.faces) == 240 and len(out.vertices) == 122
    report = inspect_mesh(out, 'full')
    assert report['watertight'] and report['components'] == 1 and not report['issues']
    assert out.volume() == pytest.approx(mesh.volume(), rel=.07)
    assert np.allclose(out.bounds(), mesh.bounds(), atol=.1)
    assert len(mesh.faces) == 960


def test_simplify_preserves_torus_handle_and_is_deterministic() -> None:
    torus = create_torus(3, 1, 32, 16)
    a, b = (simplify(torus, ratio=.35) for _ in range(2))
    assert len(a.faces) <= math.ceil(.35 * len(torus.faces))
    assert 2 * len(a.vertices) == len(a.faces)  # Euler characteristic of this closed genus-one mesh = 0
    assert a.vertices.tobytes() == b.vertices.tobytes() and a.faces.tobytes() == b.faces.tobytes()
    assert not inspect_mesh(a, 'full')['issues']


def test_simplify_open_patch_pins_boundary_positions() -> None:
    source = _patch()
    reduced = simplify(source, target_faces=2)
    assert len(reduced.faces) == 2
    assert {tuple(p) for p in reduced.vertices} == {tuple(p) for p in source.vertices[:4]}
    assert reduced.surface_area() == 4
    with pytest.raises(ValueError, match='target|boundary'):
        simplify(reduced, target_faces=1)
    assert len(simplify(reduced, target_faces=1, preserve_boundary=False).faces) == 1


def test_cannot_collapse_a_closed_tetrahedron_or_erase_a_component() -> None:
    with pytest.raises(ValueError, match='target'):
        simplify(_tetra(), target_faces=2)
    box, tetra = create_box(), _tetra()
    joined = Mesh(np.vstack((box.vertices, tetra.vertices + 5)), np.vstack((box.faces, tetra.faces + 8)))
    out = simplify(joined, target_faces=10)
    assert inspect_mesh(out)['components'] == 2 and inspect_mesh(out)['watertight']


@pytest.mark.parametrize('build', [lambda m: subdivide(m), lambda m: smooth(m), lambda m: simplify(m, target_faces=1)])
def test_modifiers_reject_nonmanifold_and_pinched_inputs(build: Callable[[Mesh], Mesh]) -> None:
    fan = Mesh([[0,0,0], [1,0,0], [0,1,0], [0,-1,0], [0,0,1]], [[0,1,2],[1,0,3],[0,1,4]])
    pinch = Mesh([[0,0,0], [1,0,0], [0,1,0], [-1,0,0], [0,-1,0]], [[0,1,2],[0,3,4]])
    for damaged in (fan, pinch):
        with pytest.raises(ValueError, match='[Rr]epair'):
            build(damaged)


@pytest.mark.parametrize('scale,offset', [(1e-12,0), (1e12,0), (1,100_000)])
def test_modifiers_work_at_scene_scale(scale: float, offset: float) -> None:
    base = create_torus(3, 1, 24, 12)
    mesh = Mesh(base.vertices.astype(np.float64)*scale + offset, base.faces)
    for part in (subdivide(mesh), smooth(mesh, iterations=2), simplify(mesh, ratio=.6)):
        assert inspect_mesh(part)['watertight']
        assert part.signed_volume() == pytest.approx(mesh.volume(), rel=.14, abs=0)


def test_empty_and_explicit_noops() -> None:
    mesh = Mesh([], [])
    for result in (subdivide(mesh), smooth(mesh), simplify(mesh)):
        assert not len(result.faces) and result.vertices.shape == (0, 3)
    original = create_box()
    assert subdivide(original, levels=0) is original
    assert simplify(original, target_faces=32) is original


@pytest.mark.parametrize('invalid', [lambda m: subdivide(m, levels=5), lambda m: smooth(m, method='blur'),
    lambda m: smooth(m, method='taubin', strength=.9), lambda m: simplify(m, ratio=0),
    lambda m: simplify(m, target_faces=True), lambda m: simplify(m, target_faces=10, ratio=.5)])
def test_invalid_options_are_rejected(invalid: Callable[[Mesh], Mesh]) -> None:
    with pytest.raises(ValueError):
        invalid(create_box())


def test_smoothing_detects_fold_during_a_pass_not_only_at_the_endpoint() -> None:
    # A full Laplacian step takes the tetrahedron through its center. Endpoint normals alone miss this.
    with pytest.raises(ValueError, match='collapse|flip'):
        smooth(_tetra(), method='laplacian', strength=1)


def test_inner_cavity_remains_inward_and_is_not_merged_with_outer_shell() -> None:
    outer = create_sphere(4, 16, 8)
    inner = create_sphere(1, 16, 8)
    hollow = Mesh(np.vstack((outer.vertices, inner.vertices)),
                  np.vstack((outer.faces, inner.faces[:, ::-1] + len(outer.vertices))))
    base_volume = hollow.signed_volume()
    for result in (subdivide(hollow), smooth(hollow, iterations=2), simplify(hollow, ratio=.6)):
        report = inspect_mesh(result)
        assert report['watertight'] and report['components'] == 2
        assert any(i['code'] == 'ambiguous_shell_orientation' for i in report['issues'])  # the negative inner shell
        assert result.signed_volume() == pytest.approx(base_volume, rel=.13)
