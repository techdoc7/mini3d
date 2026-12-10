"""Validated 2D outlines and bounded, deterministic cap triangulation."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

from mini3d import registry

if TYPE_CHECKING:
    import numpy as np

Point2 = tuple[float, float]
Loop = tuple[Point2, ...]
_EPS = 64 * 2.0**-52  # dimensionless, after bounding-box normalization


@dataclass(frozen=True, slots=True)
class Profile:
    """A CCW outline and CW holes. E.g. ``create_polygon_profile([(0,0),(1,0),(0,1)]).area``."""

    loops: tuple[Loop, ...]
    area: float
    bounds: tuple[Point2, Point2]

    @property
    def lengths(self) -> tuple[int, ...]:
        """Get the vertex counts in loop order. E.g. a square with a triangular hole has ``(4, 3)``."""
        return tuple(map(len, self.loops))

    def as_args(self) -> dict[str, tuple]:
        """Get immutable constructor data. E.g. ``create_polygon_profile(**profile.as_args())``."""
        return {'points': self.loops[0], 'holes': self.loops[1:]}


def _cross(u: np.ndarray, v: np.ndarray) -> np.ndarray:
    return u[..., 0] * v[..., 1] - u[..., 1] * v[..., 0]


def _area(points: np.ndarray) -> float:
    import numpy as np

    centered = points - points[0]
    return float(_cross(centered, np.roll(centered, -1, axis=0)).sum() / 2)


def _intersects(a: np.ndarray, b: np.ndarray, c: np.ndarray, d: np.ndarray) -> np.ndarray:
    import numpy as np

    ab, cd = b - a, d - c
    ab0, ab1 = _cross(ab, c - a), _cross(ab, d - a)
    cd0, cd1 = _cross(cd, a - c), _cross(cd, b - c)
    e1, e2 = _EPS * np.max(np.abs(ab), axis=-1), _EPS * np.max(np.abs(cd), axis=-1)
    near = ((np.maximum(a, b) + _EPS >= np.minimum(c, d)) &
            (np.maximum(c, d) + _EPS >= np.minimum(a, b))).all(axis=-1)
    return (near & (np.minimum(ab0, ab1) <= e1) & (np.maximum(ab0, ab1) >= -e1) &
            (np.minimum(cd0, cd1) <= e2) & (np.maximum(cd0, cd1) >= -e2))


def _inside(point: np.ndarray, loop: np.ndarray) -> bool:
    import numpy as np

    x, y = point
    following = np.roll(loop, -1, axis=0)
    spans = (loop[:, 1] > y) != (following[:, 1] > y)
    a, b = loop[spans], following[spans]
    crossing = a[:, 0] + (y - a[:, 1]) * (b[:, 0] - a[:, 0]) / (b[:, 1] - a[:, 1])
    return bool(np.count_nonzero(x < crossing) % 2)


def _normalized(loops: tuple[Loop, ...]) -> tuple[np.ndarray, list[np.ndarray], float]:
    import numpy as np

    xyz = np.asarray([p for loop in loops for p in loop], dtype=np.float64)
    low, high = xyz.min(axis=0), xyz.max(axis=0)
    scale = float((high - low).max())
    if not scale:
        raise ValueError('Profile has zero extent. Supply a nonzero-area outline.')
    points = (xyz - low) / scale
    return points, list(np.split(points, np.cumsum([len(loop) for loop in loops[:-1]], dtype=np.intp))), scale


def create_polygon_profile(points: Sequence[Sequence[float]], *,
                           holes: Sequence[Sequence[Sequence[float]]] = ()) -> Profile:
    """Create a reusable outline. E.g. ``create_polygon_profile([(0,0),(4,0),(4,2),(0,2)])``."""
    import numpy as np

    registry.check_parameters('create_polygon_profile', points=points, holes=holes)
    raw = []
    for ring in (points, *holes):
        loop = tuple((float(x), float(y)) for x, y in ring)
        if loop[-1] == loop[0]:
            loop = loop[:-1]
        if len(loop) < 3:
            raise ValueError('Profile loops need at least three distinct points.')
        raw.append(loop)
    lengths = tuple(map(len, raw))
    if sum(lengths) > registry.MAX_PROFILE_POINTS:
        raise ValueError(f'Profile exceeds {registry.MAX_PROFILE_POINTS} total vertices. Remove outline samples.')
    normalized, sections, scale = _normalized(tuple(raw))
    ids = np.arange(len(normalized))
    next_ids = np.concatenate([np.roll(section, -1) for section in np.split(ids, np.cumsum(lengths[:-1], dtype=np.intp))])
    a, b = normalized, normalized[next_ids]
    directions = b - a
    if (np.max(np.abs(directions), axis=1) <= _EPS).any():
        raise ValueError('Profile has a repeated or collapsed edge. Remove duplicate or extremely close points.')
    next_direction = directions[next_ids]
    if ((np.abs(_cross(directions, next_direction)) <= _EPS * np.linalg.norm(directions, axis=1)) &
            (np.einsum('ij,ij->i', directions, next_direction) < 0)).any():
        raise ValueError('Profile boundary doubles back on itself. List points in boundary order.')
    i, j = np.triu_indices(len(ids), 1)
    independent = (next_ids[i] != j) & (next_ids[j] != i)
    i, j = i[independent], j[independent]
    if _intersects(a[i], b[i], a[j], b[j]).any():
        raise ValueError('Profile boundaries intersect or touch. Separate holes and remove crossing edges.')
    outer = sections[0]
    for index, hole in enumerate(sections[1:], 1):
        if not _inside(hole[0], outer):
            raise ValueError('Profile hole is outside the outline. Put it strictly inside the outer boundary.')
        if any(_inside(hole[0], prior) or _inside(prior[0], hole) for prior in sections[1:index]):
            raise ValueError('Profile holes cannot contain one another. Use separate profiles for islands.')
    signed = [_area(loop) for loop in sections]
    if any(abs(area) <= _EPS for area in signed):
        raise ValueError('Profile loop has no usable area. Separate its edges or remove collinear points.')
    loops = tuple(loop if (area > 0) == (i == 0) else (loop[0], *loop[:0:-1])
                  for i, (loop, area) in enumerate(zip(raw, signed)))
    area = (abs(signed[0]) - sum(abs(x) for x in signed[1:])) * scale**2
    lo = tuple(min(component) for component in zip(*loops[0]))
    hi = tuple(max(component) for component in zip(*loops[0]))
    return Profile(loops, area, (lo, hi))


def _bridged_loop(points: np.ndarray, loops: list[np.ndarray]) -> list[int]:
    import numpy as np

    offsets = np.cumsum([0, *(len(loop) for loop in loops)])
    rings = [np.arange(a, b) for a, b in zip(offsets, offsets[1:])]
    ring = rings[0].tolist()
    edges = [(int(a), int(b)) for cycle in rings for a, b in zip(cycle, np.roll(cycle, -1))]
    holes = sorted(rings[1:], key=lambda ids: -points[ids, 0].max())
    for ids in holes:
        highest = int(np.lexsort((points[ids, 1], -points[ids, 0]))[0])
        loop = np.roll(ids, -highest).tolist()
        h = loop[0]
        current = points[ring]
        distance = np.sum((current - points[h])**2, axis=1)
        a, b = np.asarray(edges).T
        ea, eb = points[a], points[b]
        incoming = current - np.roll(current, 1, axis=0)
        outgoing = np.roll(current, -1, axis=0) - current
        direction = points[h] - current
        left_in = _cross(incoming, direction) >= -_EPS
        left_out = _cross(outgoing, direction) >= -_EPS
        # A bridged vertex occurs in several wedges. Insert into the wedge the
        # new segment leaves through, rather than the first occurrence by ID.
        visible_wedge = np.where(_cross(incoming, outgoing) >= 0, left_in & left_out, left_in | left_out)
        allowed = np.flatnonzero(visible_wedge)
        for slot in allowed[np.argsort(distance[allowed], kind='stable')].tolist():
            v = ring[slot]
            p, q = points[h], points[v]
            contact = _intersects(p, q, ea, eb)
            both = (a == h) | (a == v) | (b == h) | (b == v)
            if (contact & ~both).any():
                continue
            # Shared endpoints are allowed; running along an incident boundary is not.
            collinear = (np.abs(_cross(q - p, ea - p)) <= _EPS) & (np.abs(_cross(q - p, eb - p)) <= _EPS)
            direction = q - p
            da, db = (ea - p) @ direction, (eb - p) @ direction
            overlap = np.minimum(direction @ direction, np.maximum(da, db)) - np.maximum(0, np.minimum(da, db))
            if (contact & both & collinear & (overlap > _EPS)).any():
                continue
            midpoint = (p + q) / 2
            if _inside(midpoint, loops[0]) and not any(_inside(midpoint, hole) for hole in loops[1:]):
                ring[slot + 1:slot + 1] = [*loop, h, v]
                edges.append((h, v))
                break
        else:
            raise ValueError('Cannot bridge a profile hole. Add clearance or simplify the outline around that hole.')
    return ring


def cap_triangles(profile: Profile) -> np.ndarray:
    """Triangulate the profile's filled region in +Z winding. E.g. ``cap_triangles(profile).shape[1] == 3``."""
    import numpy as np
    from mini3d.validate.edges import Edges

    points, loops, _ = _normalized(profile.loops)
    ring = _bridged_loop(points, loops)
    out = []
    tests = 0
    while len(ring) > 3:
        ids = np.asarray(ring)
        vertices = points[ids]
        previous, following = np.roll(vertices, 1, axis=0), np.roll(vertices, -1, axis=0)
        convex = np.flatnonzero(_cross(vertices - previous, following - vertices) > _EPS)
        for index in convex:
            ia, ib, ic = ring[index - 1], ring[index], ring[(index + 1) % len(ring)]
            a, b, c = points[[ia, ib, ic]]
            samples = vertices[(ids != ia) & (ids != ib) & (ids != ic)]
            tests += len(samples)
            if tests > registry.MAX_PROFILE_CAP_TESTS:
                raise ValueError('Profile cap reached its triangulation work limit. Use fewer points or holes.')
            if ((_cross(b - a, samples - a) >= -_EPS) & (_cross(c - b, samples - b) >= -_EPS) &
                    (_cross(a - c, samples - c) >= -_EPS)).any():
                continue
            out.append((ia, ib, ic))
            del ring[index]
            break
        else:
            raise ValueError('Cannot triangulate the profile cap. Separate close edges or simplify its loops.')
    out.append(tuple(ring))
    faces = np.asarray(out, dtype=np.uint32)
    a, b, c = points[faces].transpose(1, 0, 2)
    area = _cross(b - a, c - a) / 2
    expected = sum(_area(loop) for loop in loops)
    if (area <= _EPS / 2).any() or abs(float(area.sum()) - expected) > 8 * _EPS * len(faces):
        raise ValueError('Profile cap would be degenerate or cover a hole. Widen the clearance or simplify its loops.')
    edges = Edges.from_faces(faces)
    indices = np.arange(len(points), dtype=np.uint64)
    following = np.concatenate([np.roll(cycle, -1) for cycle in np.split(indices, np.cumsum(profile.lengths[:-1], dtype=np.intp))])
    boundary = (np.minimum(indices, following) << 32) | np.maximum(indices, following)
    if (edges.counts > 2).any() or len(edges.same_direction(faces)) or not np.array_equal(
            edges.keys[edges.counts == 1], np.sort(boundary)):
        raise ValueError('Profile cap would cross a loop or leave a seam. Simplify the outline around the holes.')
    return faces
