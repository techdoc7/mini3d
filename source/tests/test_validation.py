import math

import numpy as np
import pytest

from mini3d.core import Mesh, create_box, create_plane, create_sphere, transform
from mini3d.validate import inspect_mesh


def _issues(report: dict) -> dict:
    return {issue['code']: issue for issue in report['issues']}


def test_closed_measurements_and_open_sheet() -> None:
    box = inspect_mesh(create_box((2, 3, 4)), 'full')
    assert box['watertight'] and box['issues'] == []
    assert box['volume'] == 24 and box['surface_area'] == 52
    assert box['bbox'] == [[-1, -1.5, -2], [1, 1.5, 2]]
    sheet = inspect_mesh(transform(create_plane((2, 3)), rotate=[28, 17, 0]), 'full')
    assert not sheet['watertight'] and sheet['volume'] is None
    assert sheet['surface_area'] == pytest.approx(6)
    assert _issues(sheet)['boundary_edges']['count'] == 4
    assert _issues(sheet)['zero_thickness']['count'] == 1


def test_duplicate_degenerate_and_nonmanifold_edges_are_located() -> None:
    box = create_box()
    faces = np.vstack((box.faces, box.faces[0, ::-1], [0, 0, 1]))
    result = inspect_mesh(Mesh(box.vertices, faces))
    issues = _issues(result)
    assert not result['watertight'] and result['volume'] is None
    assert issues['duplicate_faces']['count'] == issues['degenerate_faces']['count'] == 1
    assert issues['non_manifold_edges']['count'] > 0
    assert all(len(p) == 3 and all(math.isfinite(x) for x in p)
               for issue in issues.values() for p in issue['locations'])


def test_inconsistent_and_globally_inward_winding() -> None:
    box = create_box()
    faces = box.faces.copy()
    faces[0] = faces[0, ::-1]
    inconsistent = inspect_mesh(Mesh(box.vertices, faces))
    assert inconsistent['watertight'] and inconsistent['volume'] is None
    assert _issues(inconsistent)['inconsistent_winding']['count'] == 3
    inward = inspect_mesh(Mesh(box.vertices, box.faces[:, ::-1]))
    assert inward['signed_volume'] == -1 and _issues(inward)['inward_shells']['count'] == 1


def test_coincident_faces_with_split_indices_are_duplicates() -> None:
    xyz = [[0, 0, 0], [1, 0, 0], [0, 1, 0]]
    report = inspect_mesh(Mesh(xyz * 2, [[0, 1, 2], [5, 4, 3]]))
    assert _issues(report)['duplicate_faces']['faces'] == [1]


def test_vertex_pinch_is_nonmanifold_even_when_edges_are_closed() -> None:
    points = [[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1], [-1, 0, 0], [0, -1, 0], [0, 0, -1]]
    faces = [[0, 2, 1], [0, 1, 3], [1, 2, 3], [2, 0, 3], [0, 4, 5], [0, 6, 4], [4, 6, 5], [5, 6, 0]]
    result = inspect_mesh(Mesh(points, faces))
    issues = _issues(result)
    assert not result['watertight'] and 'boundary_edges' not in issues and 'non_manifold_edges' not in issues
    assert issues['non_manifold_vertices']['locations'] == [[0, 0, 0]]
    assert issues['disconnected_parts']['count'] == 1


@pytest.mark.parametrize('other,expected', [
    ([[0.4, 0.3, -1], [0.4, 0.3, 1], [0.6, 0.3, 0]], True),
    ([[0.3, 0.3, 0], [0.9, 0.3, 0], [0.3, 0.9, 0]], True),
    ([[0.65, 0.65, 0], [1.1, 0.65, 0], [0.65, 1.1, 0]], False),
    ([[0.3, 0.3, 0.01], [0.9, 0.3, 0.01], [0.3, 0.9, 0.01]], False),
])
def test_exact_narrow_phase_including_coplanar_triangles(other: list, expected: bool) -> None:
    mesh = Mesh([[0, 0, 0], [1, 0, 0], [0, 1, 0], *other], [[0, 1, 2], [3, 4, 5]])
    result = inspect_mesh(mesh, 'full')
    assert ('self_intersections' in _issues(result)) == expected
    assert result['checks']['self_intersections']['complete']
    if expected:
        issue = _issues(result)['self_intersections']
        assert issue['approximate'] and issue['face_pairs'] == [[0, 1]] and len(issue['locations']) == 1


@pytest.mark.parametrize('scale', [1e-10, 1, 1e10])
def test_scaled_rotated_thin_closed_wall(scale: float) -> None:
    thin = transform(create_box((scale, scale, scale / 100)), rotate=[28, 9, 12])
    report = inspect_mesh(thin, 'full')
    issue = _issues(report)['thin_walls']
    assert issue['approximate'] and issue['minimum'] == pytest.approx(scale / 100, rel=1e-5)
    assert report['watertight'] and report['volume'] == pytest.approx(scale**3 / 100, rel=1e-5)


def test_capped_search_says_what_it_did_not_examine(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr('mini3d.validate.spatial.PAIR_LIMIT', 1)
    result = inspect_mesh(create_sphere(1, 32, 16), 'full')
    assert not result['checks']['self_intersections']['complete']
    assert result['checks']['self_intersections']['candidate_visits'] <= 1


@pytest.mark.parametrize('extra,face,expected', [
    ([[1, 1, -1], [1, 1, 1]], [0, 3, 4], True),
    ([[-1, 1, -1], [-1, 1, 1]], [0, 3, 4], False),
    ([[1, 0.25, 0], [0.25, 1, 0]], [0, 3, 4], True),
    ([[-1, 0.25, 0], [0.25, -1, 0]], [0, 3, 4], False),
    ([[1, 1, 0]], [1, 0, 3], True),
    ([[1, -1, 0]], [1, 0, 3], False),
    ([[1, 1, 1]], [1, 0, 3], False),
])
def test_incident_faces_may_touch_only_along_shared_feature(extra: list, face: list, expected: bool) -> None:
    mesh = Mesh([[0, 0, 0], [2, 0, 0], [0, 2, 0], *extra], [[0, 1, 2], face])
    assert ('self_intersections' in _issues(inspect_mesh(mesh, 'full'))) == expected
