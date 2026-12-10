import numpy as np
import pytest

from mini3d.core import Mesh, create_box, create_plane, transform
from mini3d.repair import repair_mesh
from mini3d.validate import inspect_mesh


def test_weld_prune_orient_and_fill_one_local_hole() -> None:
    box = create_box((2, 3, 4))
    faces = np.delete(box.faces, 2, axis=0)
    faces[3] = faces[3, ::-1]
    points = np.vstack((box.vertices, box.vertices[5] + [1e-9, 0, 0], [0, 0, 0]))
    faces[tuple(np.argwhere(faces == 5)[0])] = 8
    broken = Mesh(points, np.vstack((faces, faces[0], [0, 0, 1])))
    repaired, changes = repair_mesh(broken)
    assert changes['vertices_welded'] == changes['unused_vertices_removed'] == 1
    assert changes['duplicate_faces_removed'] == changes['degenerate_faces_removed'] == 1
    assert changes['faces_flipped'] == changes['holes_filled'] == changes['faces_added'] == 1
    assert changes['before'] == {'vertices': 10, 'faces': 13}
    assert changes['after'] == {'vertices': 8, 'faces': 12}
    assert inspect_mesh(repaired, 'full')['issues'] == []
    assert repaired.volume() == 24 and repaired.surface_area() == 52
    assert len(broken.faces) == 13


def test_repairs_are_deterministic_and_remove_only_tiny_parts() -> None:
    main = create_box()
    tiny = transform(create_box((.002, .002, .002)), move=[10, 0, 0])
    normal = transform(create_box((.2, .2, .2)), move=[-2, 0, 0])
    mesh = Mesh(np.vstack((main.vertices, tiny.vertices, normal.vertices)),
                np.vstack((main.faces, tiny.faces + 8, normal.faces + 16)))
    fixed, a = repair_mesh(mesh)
    again, b = repair_mesh(mesh)
    assert a == b and a['tiny_parts_removed'] == 1 and a['tiny_faces_removed'] == 12
    assert fixed.vertices.tobytes() == again.vertices.tobytes() and fixed.faces.tobytes() == again.faces.tobytes()
    assert inspect_mesh(fixed)['components'] == 2


def test_open_sheet_unchanged_and_inward_isolated_box_corrected() -> None:
    sheet = create_plane()
    fixed, changes = repair_mesh(sheet)
    assert fixed is sheet and not changes['changed']
    assert not inspect_mesh(fixed)['watertight']
    box = create_box()
    fixed, changes = repair_mesh(Mesh(box.vertices, box.faces[:, ::-1]))
    assert changes['faces_flipped'] == 12 and fixed.signed_volume() == 1


def test_enclosed_inside_shell_is_not_flipped_as_if_it_were_an_isolated_solid() -> None:
    outer = create_box((4, 4, 4))
    inner = create_box()
    hollow = Mesh(np.vstack((outer.vertices, inner.vertices)), np.vstack((outer.faces, inner.faces[:, ::-1] + 8)))
    fixed, changes = repair_mesh(hollow)
    assert fixed is hollow and changes['faces_flipped'] == 0
    assert inspect_mesh(fixed)['volume'] == 63


def test_preserve_tiny_cavity_and_ignore_unused_outlier_in_weld_scale() -> None:
    outer = create_box()
    void = create_box((.002, .002, .002))
    hollow = Mesh(np.vstack((outer.vertices, void.vertices, [1e30, 0, 0])),
                  np.vstack((outer.faces, void.faces[:, ::-1] + 8)))
    fixed, changes = repair_mesh(hollow)
    assert changes['unused_vertices_removed'] == 1
    assert changes['tiny_parts_removed'] == changes['vertices_welded'] == 0
    assert len(fixed.faces) == 24


def test_weld_searches_neighbor_cells_with_distinct_float32_coordinates() -> None:
    mesh = Mesh([[3e-8, 0, 0], [2, 0, 0], [0, 2, 0], [5e-8, 0, 0], [1, -1, 0]],
                [[0, 1, 2], [1, 3, 4]])
    assert not np.array_equal(mesh.vertices[0], mesh.vertices[3])
    fixed, changes = repair_mesh(mesh)
    assert changes['vertices_welded'] == 1 and len(fixed.vertices) == 4
    assert next(i['count'] for i in inspect_mesh(fixed)['issues'] if i['code'] == 'boundary_edges') == 4


def test_repair_refuses_to_discard_all_triangles() -> None:
    with pytest.raises(ValueError, match='no usable triangles'):
        repair_mesh(Mesh([[0, 0, 0]], [[0, 0, 0]]))


@pytest.mark.parametrize('nonplanar', [False, True])
def test_concave_planar_cap_and_nonplanar_refusal(nonplanar: bool) -> None:
    outline = [(0, 0), (2, 0), (2, 1), (1, 1), (1, 2), (0, 2)]
    points = [(x, y, 0) for x, y in outline] + [(x, y, 2) for x, y in outline]
    if nonplanar:
        points[9] = (1, 1, 2.2)
    faces = [(3, 1, 0), (3, 2, 1), (5, 3, 0), (5, 4, 3)]
    for i in range(6):
        j = (i + 1) % 6
        faces.extend([(i, j, j + 6), (i, j + 6, i + 6)])
    mesh = Mesh(points, faces)
    fixed, changes = repair_mesh(mesh)
    if nonplanar:
        assert fixed is mesh and changes['holes_filled'] == 0
    else:
        assert changes['holes_filled'] == 1 and changes['faces_added'] == 4
        observed = inspect_mesh(fixed, 'full')
        assert observed['issues'] == [] and observed['volume'] == 6
