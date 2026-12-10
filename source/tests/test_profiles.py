import math
import random

import numpy as np
import pytest

from mini3d.core import create_polygon_profile, extrude_profile, loft, revolve_profile, sweep
from mini3d.validate import inspect_mesh


def _checked(mesh, volume: float) -> dict:
    result = inspect_mesh(mesh, 'full')
    assert result['watertight'], result['issues']
    assert not any(i['code'] in ('self_intersections', 'inconsistent_winding', 'inward_shells') for i in result['issues'])
    assert result['volume'] == pytest.approx(volume, rel=2e-6)
    return result


def test_extrusion_of_concave_outline_with_two_holes_and_negative_height() -> None:
    outer = [[0,0],[8,0],[8,7],[4,7],[4,4],[0,4],[0,0]][::-1]
    holes = [[[1,1],[2,1],[2,2],[1,2]], [[5,2],[7,2],[7,3],[5,3]]]
    profile = create_polygon_profile(outer, holes=holes)
    assert profile.area == pytest.approx(41) and len(profile.loops) == 3
    mesh = extrude_profile(profile, height=-3)
    result = _checked(mesh, 123)
    assert result['bbox'] == [[0,0,-3],[8,7,0]] and result['components'] == 1
    assert result['surface_area'] == pytest.approx(2*41 + (30+4+6)*3)


@pytest.mark.parametrize('points,holes', [
    ([[0,0],[3,3],[0,3],[3,0]], []),
    ([[0,0],[3,0],[3,3],[0,3]], [[[0,1],[1,1],[1,2],[0,2]]]),
    ([[0,0],[3,0],[3,3],[0,3]], [[[5,5],[6,5],[5,6]]]),
    ([[0,0],[5,0],[5,5],[0,5]], [[[1,1],[4,1],[4,4],[1,4]], [[2,2],[3,2],[3,3],[2,3]]]),
    ([[0,0],[1,0],[0.5,0],[1,1],[0,1]], []),
])
def test_invalid_profile_boundaries(points: list, holes: list) -> None:
    with pytest.raises(ValueError, match='[Pp]rofile|[Hh]ole'):
        create_polygon_profile(points, holes=holes)


@pytest.mark.parametrize('angle', [90,180,360])
def test_revolve_welds_axis_caps_and_seam(angle: int) -> None:
    profile = create_polygon_profile([[0,0],[2,0],[2,3],[0,3]])
    sections = angle // 15
    mesh = revolve_profile(profile, angle=angle, segments=sections)
    expected = sections * 2**2 * math.sin(math.radians(15)) * 3 / 2
    result = _checked(mesh, expected)
    assert result['components'] == 1
    assert np.count_nonzero(np.all(mesh.vertices[:, :2] == 0, axis=1)) == 2
    assert result['bbox'][1] == [2,2,3]


def test_annular_revolve_and_negative_radius_refusal() -> None:
    profile = create_polygon_profile([[1,0],[2,0],[2,4],[1,4]])
    mesh = revolve_profile(profile, segments=24)
    _checked(mesh, 24 * (4-1) * math.sin(math.tau/24) * 4 / 2)
    with pytest.raises(ValueError, match='[Rr]adi'):
        revolve_profile(create_polygon_profile([[-1,0],[2,0],[2,2],[-1,2]]))


def test_loft_between_matching_sections_and_caps_with_holes() -> None:
    a = create_polygon_profile([[-2,-2],[2,-2],[2,2],[-2,2]], holes=[[[-1,-1],[1,-1],[1,1],[-1,1]]])
    b = create_polygon_profile([[-4,-4],[4,-4],[4,4],[-4,4]], holes=[[[-2,-2],[2,-2],[2,2],[-2,2]]])
    _checked(loft([(a,0),(b,5)]), 5 * (12 + 24 + 48) / 3)
    wrong = create_polygon_profile([[0,0],[1,0],[0,1]])
    with pytest.raises(ValueError, match='[Mm]atching'):
        loft([(a,0),(wrong,5)])
    with pytest.raises(ValueError, match='[Ii]ncreasing'):
        loft([(a,5),(a,0)])


def test_loft_rejects_a_shifted_seam_that_collapses_an_edge() -> None:
    square = [[0,0],[2,0],[2,2],[0,2]]
    a = create_polygon_profile(square)
    b = create_polygon_profile(square[2:] + square[:2])
    with pytest.raises(ValueError, match='correspondence'):
        loft([(a,0),(b,3)])


def test_sweep_straight_elbow_and_closed_loop() -> None:
    profile = create_polygon_profile([[-.5,-.5],[.5,-.5],[.5,.5],[-.5,.5]])
    straight = sweep(profile, path=[[0,0,0],[0,0,5]])
    result = _checked(straight, 5)
    assert result['bbox'] == [[-.5,-.5,0],[.5,.5,5]]
    elbow = sweep(profile, path=[[0,0,0],[0,0,5],[5,0,5]])
    result = inspect_mesh(elbow,'full')
    assert result['watertight'] and not result['issues'] and 8 < result['volume'] < 11
    path = [[4*math.cos(i*math.tau/24),4*math.sin(i*math.tau/24),0] for i in range(24)]
    closed = sweep(profile, path=path, closed=True)
    _checked(closed, 24*4*math.sin(math.tau/24))
    with pytest.raises(ValueError, match='revers|turn'):
        sweep(profile, path=[[0,0,0],[0,0,1],[0,0,0]])


def test_profiles_are_immutable_and_rebuild_identically() -> None:
    raw = [[0,0],[2,0],[2,2],[1,2],[0,2]]
    profile = create_polygon_profile(raw)
    raw[0][0] = 100
    first, second = extrude_profile(profile), extrude_profile(profile)
    assert first.vertices.tobytes() == second.vertices.tobytes() and first.faces.tobytes() == second.faces.tobytes()
    _checked(first, 4)


def test_multiple_hole_bridges_use_the_correct_wedge_at_shared_vertices() -> None:
    rng = random.Random(718)
    for _ in range(16):
        loops = []
        for slot in rng.sample(range(25), rng.randint(0, 13)):
            x, y = 1 + (slot % 5) * 4 + rng.uniform(-.2, .2), 1 + (slot // 5) * 4 + rng.uniform(-.2, .2)
            dx, dy = rng.uniform(.3, 2), rng.uniform(.3, 2)
            hole = [[x, y], [x+dx, y], [x+dx, y+dy], [x, y+dy]]
            loops.append(hole if rng.getrandbits(1) else hole[::-1])
        outline = create_polygon_profile([[0,0],[21,0],[21,21],[0,21]], holes=loops)
        result = inspect_mesh(extrude_profile(outline, height=3))
        assert result['watertight'] and result['volume'] == pytest.approx(3 * outline.area, rel=2e-6)
