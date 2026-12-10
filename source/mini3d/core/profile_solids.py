"""Solid meshes built from profiles, rings and transported section frames."""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import TYPE_CHECKING

from mini3d import registry
from .mesh import Mesh, _geometry_mesh
from .primitives import _quads
from .profile import Profile, cap_triangles
from .transforms import _sincos

if TYPE_CHECKING:
    import numpy as np

_FRAME_EPS = 64 * 2.0**-52


def section_bounds(lengths: tuple[int, ...], stations: int, *, closed: bool = False) -> tuple[int, int]:
    """Bound indexed section output. E.g. ``section_bounds((4,), 2) == (8, 12)``."""
    count = sum(lengths)
    triangles = 2 * count * (stations if closed else stations - 1)
    if not closed:
        triangles += 2 * (count + 2 * (len(lengths) - 1) - 2)
    if max(count * stations, triangles) > registry.MAX_PROFILE_MESH_ELEMENTS:
        raise ValueError(f'Profile mesh exceeds {registry.MAX_PROFILE_MESH_ELEMENTS:,} vertices or triangles. '
                         'Use fewer outline points or stations.')
    return count * stations, triangles


def _points(profile: Profile) -> np.ndarray:
    import numpy as np

    return np.asarray([point for loop in profile.loops for point in loop], dtype=np.float64)


def _following(lengths: tuple[int, ...]) -> np.ndarray:
    import numpy as np

    rings = np.split(np.arange(sum(lengths)), np.cumsum(lengths[:-1], dtype=np.intp))
    return np.concatenate([np.roll(ring, -1) for ring in rings])


def _walls(grid: np.ndarray, lengths: tuple[int, ...], *, closed: bool, radial: bool = False) -> np.ndarray:
    import numpy as np

    nxt = _following(lengths)
    a, b = (grid, np.roll(grid, -1, axis=0)) if closed else (grid[:-1], grid[1:])
    return _quads(a, b, b[:, nxt], a[:, nxt]) if radial else _quads(a, a[:, nxt], b[:, nxt], b)


def _positive_solid(points: np.ndarray, faces: np.ndarray, op: str) -> Mesh:
    mesh = _geometry_mesh(points, faces)
    if not mesh.signed_volume() > 0:
        raise ValueError(f'{op} did not produce positive material volume. Check the profile and section placement.')
    return mesh


def _stack(rings: np.ndarray, start: Profile, end: Profile | None, op: str) -> Mesh:
    import numpy as np

    grid = np.arange(rings.shape[0] * rings.shape[1], dtype=np.uint32).reshape(rings.shape[:2])
    walls = _walls(grid, start.lengths, closed=end is None)
    if end is None:
        faces = walls
    else:
        cap = cap_triangles(start)
        final = cap if end is start else cap_triangles(end)
        faces = np.vstack((walls, grid[0, cap[:, ::-1]], grid[-1, final]))
    return _positive_solid(rings.reshape(-1, 3), faces, op)


def extrude_profile(profile: Profile, *, height: float = registry.EXTRUSION_HEIGHT) -> Mesh:
    """Extrude from Z=0 to a signed height. E.g. ``extrude_profile(outline, height=4)``."""
    import numpy as np

    registry.check_parameters('extrude_profile', height=height)
    section_bounds(profile.lengths, 2)
    xy = _points(profile)
    rows = [np.column_stack((xy, np.full(len(xy), z))) for z in sorted((0., height))]
    return _stack(np.stack(rows), profile, profile, 'Extrude')


def revolve_profile(profile: Profile, *, angle: float = registry.REVOLVE_ANGLE,
                    segments: int = registry.REVOLVE_SEGMENTS) -> Mesh:
    """Turn an (r,z) region around +Z. E.g. ``revolve_profile(section, angle=180, segments=32)``."""
    import numpy as np

    registry.check_parameters('revolve_profile', angle=angle, segments=segments)
    closed = angle == 360
    stations = segments if closed else segments + 1
    section_bounds(profile.lengths, stations, closed=closed)
    # Adjacent angular samples must span less than a half-turn for a positive solid.
    radius, z = _points(profile).T
    if (radius < 0).any():
        raise ValueError('Revolve radius cannot be negative. Put the section on the positive side of the Z axis.')
    axis = radius == 0
    if closed and axis.any():
        previous = np.argsort(_following(profile.lengths))
        if (axis & ~axis[previous] & ~axis[_following(profile.lengths)]).any():
            raise ValueError('A full revolve touches the axis at an isolated point. Use an edge on the axis or add clearance.')
    trig = np.asarray([_sincos(angle * i / segments) for i in range(stations)])
    r, h = radius[~axis], z[~axis]
    off_axis = np.stack((trig[:, 1, None] * r, trig[:, 0, None] * r, np.broadcast_to(h, (stations, len(h)))), axis=2)
    n_axis = int(axis.sum())
    xyz = np.vstack((np.column_stack((np.zeros((n_axis, 2)), z[axis])), off_axis.reshape(-1, 3)))
    grid = np.empty((stations, len(radius)), dtype=np.uint32)
    grid[:, axis] = np.arange(n_axis)
    grid[:, ~axis] = np.arange(stations * len(r)).reshape(stations, len(r)) + n_axis
    faces = _walls(grid, profile.lengths, closed=closed, radial=True)
    if not closed:
        cap = cap_triangles(profile)
        faces = np.vstack((faces, grid[0, cap], grid[-1, cap[:, ::-1]]))
    valid = (faces[:, 0] != faces[:, 1]) & (faces[:, 1] != faces[:, 2]) & (faces[:, 2] != faces[:, 0])
    used, mapping = np.unique(faces[valid], return_inverse=True)
    return _positive_solid(xyz[used], mapping.reshape(-1, 3), 'Revolve')


def loft(sections: Sequence[tuple[Profile, float]]) -> Mesh:
    """Join matching profiles at increasing heights. E.g. ``loft([(lower, 0), (upper, 8)])``."""
    import numpy as np

    if not 2 <= len(sections) <= registry.MAX_LOFT_SECTIONS:
        raise ValueError(f'Loft needs 2 to {registry.MAX_LOFT_SECTIONS} sections.')
    profiles, z = zip(*sections)
    first = profiles[0]
    if any(p.lengths != first.lengths for p in profiles):
        raise ValueError('Loft needs matching loop and vertex counts in every section.')
    if any(not math.isfinite(h) or abs(h) > 2 * registry._FLOAT32_MAX for h in z) or any(a >= b for a, b in zip(z, z[1:])):
        raise ValueError('Loft needs finite, strictly increasing Z heights within float32 range.')
    nv, _ = section_bounds(first.lengths, len(profiles))
    points = np.stack([_points(p) for p in profiles])
    # A misplaced seam can collapse otherwise valid matching outlines between two levels.
    edges = points[:, _following(first.lengths)] - points
    before, change = edges[:-1], edges[1:] - edges[:-1]
    length2 = np.einsum('...i,...i->...', change, change)
    times = np.divide(-np.einsum('...i,...i->...', before, change), length2,
                      out=np.zeros_like(length2), where=length2 > 0)
    nearby = before + np.clip(times, 0, 1)[..., None] * change
    if (np.hypot.reduce(nearby, axis=2) <= _FRAME_EPS * np.max(np.ptp(points, axis=1))).any():
        raise ValueError('Loft vertex correspondence collapses an edge between stations. Align the first vertex of each loop.')
    vertical = np.broadcast_to(np.asarray(z)[:, None, None], (len(profiles), nv // len(profiles), 1))
    return _stack(np.concatenate((points, vertical), axis=2), first, profiles[-1], 'Loft')


def _transport(x: np.ndarray, a: np.ndarray, b: np.ndarray) -> np.ndarray:
    import numpy as np

    axis = np.cross(a, b)
    cosine = float(a @ b)
    if cosine <= -1 + _FRAME_EPS:
        raise ValueError('Sweep frame reversal. Split the path at a U-turn or add intermediate stations.')
    moved = x + np.cross(axis, x) + np.cross(axis, np.cross(axis, x)) / (1 + cosine)
    moved -= (moved @ b) * b
    return moved / np.linalg.norm(moved)


def _frames(path: np.ndarray, up: Sequence[float], closed: bool) -> tuple[np.ndarray, np.ndarray]:
    import numpy as np

    ends = np.roll(path, -1, axis=0) - path if closed else np.diff(path, axis=0)
    lengths = np.hypot.reduce(ends, axis=1)
    if (lengths <= _FRAME_EPS * np.ptp(path, axis=0).max()).any():
        raise ValueError('Sweep path has a repeated or collapsed station. Remove duplicate points.')
    segments = ends / lengths[:, None]
    steps = segments + np.roll(segments, 1, axis=0) if closed else segments[:-1] + segments[1:]
    directions = steps if closed else np.vstack((segments[0], steps, segments[-1]))
    norms = np.linalg.norm(directions, axis=1)
    if (norms <= _FRAME_EPS).any():
        raise ValueError('Sweep path reverses at a station. Split the U-turn or curve it through more stations.')
    tangent = directions / norms[:, None]
    hint = np.asarray(up, dtype=np.float64)
    scale = np.max(np.abs(hint))
    if not scale:
        raise ValueError('Sweep up must be a nonzero direction.')
    hint = hint / scale
    x = np.cross(hint, tangent[0])
    magnitude = np.linalg.norm(x)
    if magnitude <= _FRAME_EPS:
        x = np.cross(np.eye(3)[np.argmin(np.abs(tangent[0]))], tangent[0])
        magnitude = np.linalg.norm(x)
    xs = [x / magnitude]
    for a, b in zip(tangent, tangent[1:]):
        xs.append(_transport(xs[-1], a, b))
    axes = np.asarray(xs)
    if closed:
        end = _transport(xs[-1], tangent[-1], tangent[0])
        correction = math.atan2(float(np.cross(end, xs[0]) @ tangent[0]), float(end @ xs[0]))
        fraction = np.r_[0, np.cumsum(lengths[:-1])] / lengths.sum()
        angles = (fraction * correction)[:, None]
        axes = axes * np.cos(angles) + np.cross(tangent, axes) * np.sin(angles)
    return axes, np.cross(tangent, axes)


def sweep(profile: Profile, *, path: Sequence[Sequence[float]], up: Sequence[float] = registry.SWEEP_UP,
          closed: bool = registry.SWEEP_CLOSED) -> Mesh:
    """Sweep a section along a polyline. E.g. ``sweep(section, path=[(0,0,0),(0,0,10)])``."""
    import numpy as np

    registry.check_parameters('sweep', path=path, up=up, closed=closed)
    positions = np.asarray(path, dtype=np.float64)
    if closed and np.array_equal(positions[0], positions[-1]):
        positions = positions[:-1]
    if closed and len(positions) < 3:
        raise ValueError('Closed sweep needs at least three distinct stations.')
    section_bounds(profile.lengths, len(positions), closed=closed)
    x, y = _frames(positions, up, closed)
    xy = _points(profile)
    rings = positions[:, None, :] + x[:, None, :] * xy[None, :, 0, None] + y[:, None, :] * xy[None, :, 1, None]
    return _stack(rings, profile, None if closed else profile, 'Sweep')
