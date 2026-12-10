import numpy as np
import pytest

from mini3d.render.camera import Camera
from mini3d.render.geometry import clip_triangles, face_quotas, preview_triangles
from mini3d.render.raster import rasterize


def test_depth_occlusion_and_coplanar_ties() -> None:
    xy = np.array([[1., 1.], [7., 1.], [1., 7.]])
    triangles = np.stack([np.column_stack((xy, np.full(3, z))) for z in [-2, 2, 2]])
    owners, depth = rasterize(triangles, 8, 8)
    assert owners[2, 2] == 1 and depth[2, 2] == 2
    assert owners[7, 7] == -1
    reversed_owners, _ = rasterize(triangles[[1, 0]], 8, 8)
    assert reversed_owners[2, 2] == 0


def test_interpolated_depth_and_shared_diagonal_have_no_crack() -> None:
    triangles = np.array([[[1., 1., 0.], [7., 1., 6.], [7., 7., 6.]],
                          [[1., 1., 0.], [7., 7., 6.], [1., 7., 0.]]])
    owners, depth = rasterize(triangles, 8, 8)
    assert (owners[1:7, 1:7] >= 0).all()
    assert np.allclose(depth[1:7, 1:7], np.arange(6) + .5)


def test_large_triangle_crosses_fragment_batches_and_offscreen_vertices() -> None:
    triangles = np.array([[[-512., -512., 1.], [1536., -512., 1.], [-512., 1536., 1.]]])
    owners, depth = rasterize(triangles, 512, 512)
    assert np.all(owners == 0) and np.all(depth == 1)


@pytest.mark.parametrize('name,right,up,toward', [
    ('front', [1, 0, 0], [0, 0, 1], [0, -1, 0]),
    ('right', [0, 1, 0], [0, 0, 1], [1, 0, 0]),
    ('top', [1, 0, 0], [0, 1, 0], [0, 0, 1]),
])
def test_cardinal_views_are_unambiguous(name: str, right: list, up: list, toward: list) -> None:
    camera = Camera.fit(name, np.ones(3), 200, 180)
    center, x, y, z = camera.project(np.array([[0, 0, 0], right, up, toward], dtype=float) * .3)
    assert x[0] > center[0] and x[1] == center[1]
    assert y[1] < center[1] and y[0] == center[0]
    assert np.array_equal(z[:2], center[:2]) and z[2] > center[2]


def test_perspective_foreshortening_and_inverse_depth() -> None:
    camera = Camera.fit('perspective', np.ones(3), 256, 256)
    right, _, eye = camera.basis.T
    points = np.array([-.25*right + depth*eye for depth in (-.4, .4)] +
                      [.25*right + depth*eye for depth in (-.4, .4)])
    screen = camera.project(points)
    assert screen[3, 0] - screen[1, 0] > screen[2, 0] - screen[0, 0]
    assert screen[1, 2] > screen[0, 2] > 0
    assert camera.depth_level(screen[:, 2])[1] > camera.depth_level(screen[:, 2])[0]


def test_clip_preserves_winding_source_ids_and_cut_coordinates() -> None:
    tris = np.array([[[-1., -1., 0.], [1., -1., 0.], [-1., 1., 0.]],
                     [[1., 0., 1.], [2., 0., 1.], [1., 1., 1.]]])
    clipped, ids = clip_triangles(tris, np.array([[1., 0., 0., 0.]]))
    assert ids.tolist() == [0, 0] and np.max(clipped[..., 0]) == 0
    a, b, c = clipped.transpose(1, 0, 2)
    assert (np.cross(b - a, c - a)[:, 2] > 0).all()
    assert np.cross(b - a, c - a)[:, 2].sum() / 2 == 1.5


def test_multiple_planes_clip_an_enclosing_triangle_to_an_exact_square() -> None:
    triangle = np.array([[[-4., -2., 0.], [4., -2., 0.], [0., 4., 0.]]])
    planes = np.array([[1, 0, 0, .5], [-1, 0, 0, .5], [0, 1, 0, .5], [0, -1, 0, .5]])
    clipped, ids = clip_triangles(triangle, planes)
    assert ids.tolist() == [0, 0]
    assert np.allclose(clipped.min(axis=(0, 1)), [-.5, -.5, 0])
    assert np.allclose(clipped.max(axis=(0, 1)), [.5, .5, 0])
    a, b, c = clipped.transpose(1, 0, 2)
    assert np.cross(b - a, c - a)[:, 2].sum() / 2 == pytest.approx(1)


def test_preview_quotas_protect_small_parts() -> None:
    assert face_quotas([12, 2, 1000], 100) == [12, 2, 86]
    assert face_quotas([3, 0, 4, 5], 2) == [1, 0, 1, 0]
    assert face_quotas([12, 7], 20) == [12, 7]


def test_preview_budget_is_deterministic_and_retains_a_surface() -> None:
    from mini3d.core import create_torus

    torus = create_torus(6, 2, 96, 64)
    preview = preview_triangles(torus.vertices.astype(float), torus.faces, 4200)
    assert 2000 < len(preview) <= 4200
    assert np.array_equal(preview, preview_triangles(torus.vertices.astype(float), torus.faces, 4200))
    assert np.ptp(preview, axis=(0, 1)) == pytest.approx([16, 16, 4], rel=.08)
