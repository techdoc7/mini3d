import math
from collections.abc import Callable

import numpy as np
import pytest

from mini3d.core import (
    Mesh, create_box, create_cone, create_cylinder, create_plane, create_sphere,
    create_torus, transform,
)


def _assert_closed(mesh: Mesh) -> None:
    directed = np.concatenate([mesh.faces[:, pair] for pair in ((0, 1), (1, 2), (2, 0))])
    edges, counts = np.unique(np.sort(directed, axis=1), axis=0, return_counts=True)
    assert np.all(counts == 2)
    assert len(np.unique(directed, axis=0)) == 2 * len(edges)
    a, b, c = mesh.vertices[mesh.faces].astype(np.float64).transpose(1, 0, 2)
    assert (np.linalg.norm(np.cross(b - a, c - a), axis=1) > 0).all()
    assert mesh.signed_volume() > 0


@pytest.mark.parametrize(('mesh', 'bounds', 'volume', 'area', 'tol'), [
    (create_box((2, 3, 4)), (1, 1.5, 2), 24, 52, 1e-12),
    (create_sphere(2, 96, 48), (2, 2, 2), 32 * math.pi / 3, 16 * math.pi, .003),
    (create_cylinder(2, 5, 96), (2, 2, 2.5), 20 * math.pi, 28 * math.pi, .001),
    (create_cone(2, 3, 96), (2, 2, 1.5), 4 * math.pi, (4 + 2 * math.sqrt(13)) * math.pi, .001),
    (create_torus(3, 1, 96, 48), (4, 4, 1), 6 * math.pi**2, 12 * math.pi**2, .004),
])
def test_analytic_solids(mesh: Mesh, bounds: tuple, volume: float, area: float, tol: float) -> None:
    _assert_closed(mesh)
    assert np.allclose(mesh.bounds(), [-np.array(bounds), bounds])
    assert mesh.volume() == pytest.approx(volume, rel=tol)
    assert mesh.surface_area() == pytest.approx(area, rel=tol)


def test_plane_is_an_oriented_open_sheet() -> None:
    mesh = create_plane((4, 6))
    assert mesh.bounds() == ((-2, -3, 0), (2, 3, 0))
    assert mesh.surface_area() == 24 and mesh.volume() == 0
    a, b, c = mesh.vertices[mesh.faces].transpose(1, 0, 2)
    assert (np.cross(b - a, c - a)[:, 2] > 0).all()
    assert len(mesh.vertices) == 4 and len(mesh.faces) == 2


def test_mesh_storage_is_owned_and_immutable() -> None:
    source = np.ones((6, 3), dtype=np.float32)[::2]
    indices = np.array([[0, 1, 2]], dtype=np.int64)
    mesh = Mesh(source, indices)
    source[:] = 0
    indices[:] = 0
    assert mesh.vertices.dtype == np.float32 and mesh.faces.dtype == np.uint32
    assert mesh.vertices.flags.c_contiguous and mesh.faces.flags.c_contiguous
    assert np.all(mesh.vertices == 1) and list(mesh.faces[0]) == [0, 1, 2]
    for array in (mesh.vertices, mesh.faces):
        with pytest.raises(ValueError):
            array.setflags(write=True)


@pytest.mark.parametrize(('v', 'f'), [
    ([[1, 2]], []), ([[1, 2, float('nan')]], []), ([[0, 0, 1e100]], []),
    ([[1, 2, 3]], [[-1, 0, 0]]), ([[1, 2, 3]], [[2**32, 0, 0]]),
    ([[1, 2, 3]], [[0, 1, 0]]), ([[1, 2, 3]], [[0., 0., 0.]]),
    ([[True, False, True]], []), ([], [[0, 0, 0]]), ([], np.empty((0, 4))),
])
def test_invalid_storage_rejected_before_cast(v: list, f: list) -> None:
    with pytest.raises(ValueError):
        Mesh(v, f)


def test_empty_mesh() -> None:
    mesh = Mesh([], [])
    assert mesh.bounds() is None and mesh.volume() == mesh.surface_area() == 0
    assert mesh.vertices.shape == mesh.faces.shape == (0, 3)


def test_transform_order_reflection_and_source_integrity() -> None:
    mesh = create_box((2, 4, 6))
    moved = transform(mesh, scale=(-2, 3, 1), rotate=(0, 0, 90), move=(10, 20, 30))
    assert np.allclose(moved.bounds(), ((4, 18, 27), (16, 22, 33)))
    assert moved.signed_volume() == pytest.approx(6 * mesh.volume())
    assert mesh.bounds() == ((-1, -2, -3), (1, 2, 3))
    _assert_closed(moved)


def test_rotation_xyz_fixed_axes() -> None:
    mesh = Mesh([[0, 1, 0]], [])
    assert np.allclose(transform(mesh, rotate=(90, 90, 90)).vertices, [[0, 1, 0]], atol=1e-7)


@pytest.mark.parametrize('size,offset', [(1e-12, 0), (1e12, 0), (2, 1e6)])
def test_measurements_across_scales(size: float, offset: float) -> None:
    mesh = transform(create_box((size, size, size)), move=(offset,) * 3)
    assert mesh.volume() == pytest.approx(size**3, rel=1e-6, abs=0)
    assert mesh.surface_area() == pytest.approx(6 * size**2, rel=1e-6, abs=0)


@pytest.mark.parametrize('build', [
    lambda: create_box((1, 0, 1)), lambda: create_cylinder(height=-1),
    lambda: create_cone(segments=True), lambda: create_sphere(rings=1),
    lambda: create_sphere(segments=10**8), lambda: create_torus(1, 2),
    lambda: create_plane((1, float('inf'))), lambda: transform(create_box(), scale=(1, 1, 0)),
    lambda: transform(create_box(), rotate=(0, 0)),
])
def test_bad_parameters_rejected(build: Callable[[], Mesh]) -> None:
    with pytest.raises(ValueError):
        build()


def test_smallest_tessellations() -> None:
    for mesh in (create_sphere(segments=3, rings=2), create_cylinder(segments=3),
                 create_cone(segments=3), create_torus(segments=3, sides=3)):
        _assert_closed(mesh)


@pytest.mark.parametrize('build', [lambda: create_box((1, 1, 1e-50)),
    lambda: create_torus(1., 1e-12), lambda: transform(create_box(), move=(1e12, 0, 0))])
def test_refuse_silently_collapsed_geometry(build: Callable[[], Mesh]) -> None:
    with pytest.raises(ValueError, match='float32'):
        build()


def test_transform_preserves_existing_degenerate_faces() -> None:
    mesh = Mesh([[0, 0, 0], [1, 0, 0]], [[0, 0, 1]])
    assert np.array_equal(transform(mesh, move=[1, 2, 3]).faces, mesh.faces)


def test_translation_cannot_flatten_a_shell_with_nondegenerate_faces() -> None:
    tetra = Mesh([[0, 0, 0], [1, 1, 1], [0, 2, 0], [-1, 1, 2]],
                 [[0, 1, 2], [0, 2, 3], [0, 3, 1], [1, 3, 2]])
    assert tetra.volume() == 1
    with pytest.raises(ValueError, match='float32'):
        transform(tetra, move=[1e12, 0, 0])


def test_rotating_a_flat_part_onto_a_coordinate_plane_is_valid() -> None:
    flat = transform(create_plane(), rotate=(90, 0, 0), move=(0, 5, 0))
    assert flat.bounds() == ((-.5, 5, -.5), (.5, 5, .5))


def test_tessellation_refused_before_grid_allocation(monkeypatch: pytest.MonkeyPatch) -> None:
    def forbidden(*args: object, **kwargs: object) -> None:
        pytest.fail('Allocated a sampling grid before checking its bounds')

    monkeypatch.setattr(np, 'arange', forbidden)
    with pytest.raises(ValueError, match='3 to 512'):
        create_torus(segments=513)
