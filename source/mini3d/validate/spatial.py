"""Bounded uniform-grid broad phase and vectorized triangle tests in normalized coordinates."""

from __future__ import annotations

import math
from dataclasses import dataclass
from itertools import product
from typing import TYPE_CHECKING

from mini3d.core import Mesh
from mini3d.registry import (
    GRID_ASSIGNMENTS as GRID_LIMIT, INTERSECTION_PAIR_LIMIT as PAIR_LIMIT, INTERSECTION_TEST_LIMIT as EXACT_LIMIT,
    RENDER_PAIR_LIMIT, RENDER_TEST_LIMIT,
    THIN_WALL_RATIO as THIN_RATIO, WALL_CANDIDATE_LIMIT as RAY_LIMIT, WALL_SAMPLE_LIMIT as RAY_SAMPLES,
)
from .topology import ROUND_OFF, Shells

if TYPE_CHECKING:
    import numpy as np

LOCATIONS = 4


def _coords(points: np.ndarray, side: int) -> np.ndarray:
    import numpy as np

    return np.clip(np.floor(points * side).astype(np.intp), 0, side - 1)


def _key(cell: np.ndarray, side: int) -> np.ndarray:
    return (cell[..., 0] * side + cell[..., 1]) * side + cell[..., 2]


@dataclass(slots=True)
class _Grid:
    side: int
    low: np.ndarray
    starts: np.ndarray
    owners: np.ndarray

    def _over_segment(self, a: np.ndarray, b: np.ndarray) -> list[np.ndarray]:
        import numpy as np

        lo = _coords(np.minimum(a, b) - ROUND_OFF, self.side)
        hi = _coords(np.maximum(a, b) + ROUND_OFF, self.side)
        result = []
        for x, y, z in product(*(range(l, h + 1) for l, h in zip(lo, hi))):
            key = (x * self.side + y) * self.side + z
            result.append(self.owners[self.starts[key]:self.starts[key + 1]])
        return result


def _grid(low: np.ndarray, high: np.ndarray) -> _Grid:
    import numpy as np

    side = min(48, max(1, round(len(low) ** (1 / 3))))
    while True:
        start, end = _coords(low - ROUND_OFF, side), _coords(high + ROUND_OFF, side)
        span = end - start + 1
        counts = span.prod(axis=1)
        total = int(counts.sum())
        if total <= GRID_LIMIT or side == 1:
            break
        side = max(1, side * 3 // 4)
    owner = np.repeat(np.arange(len(low)), counts)
    offset = np.arange(total) - np.repeat(np.cumsum(counts) - counts, counts)
    dy, dz = span[owner, 1], span[owner, 2]
    x, yz = np.divmod(offset, dy * dz)
    y, z = np.divmod(yz, dz)
    cells = _key(start[owner] + np.column_stack((x, y, z)), side)
    ordered = owner[np.argsort(cells, kind='stable')]
    starts = np.r_[0, np.cumsum(np.bincount(cells, minlength=side**3))]
    return _Grid(side, start, starts, ordered)


def _intersect(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Triangle separating axes, including in-plane axes for coplanar pairs."""
    import numpy as np

    anchor = a[:, :1]
    b, a = b - anchor, a - anchor
    ea, eb = np.roll(a, -1, axis=1) - a, np.roll(b, -1, axis=1) - b
    na, nb = np.cross(ea[:, 0], ea[:, 1]), np.cross(eb[:, 0], eb[:, 1])
    axes = np.concatenate((na[:, None], nb[:, None],
                           np.cross(ea[:, :, None], eb[:, None, :]).reshape(-1, 9, 3),
                           np.cross(na[:, None], ea), np.cross(nb[:, None], eb)), axis=1)
    pa = np.einsum('fvi,fai->fva', a, axes)
    pb = np.einsum('fvi,fai->fva', b, axes)
    tolerance = ROUND_OFF * np.linalg.norm(axes, axis=2)
    separated = (pa.max(axis=1) + tolerance < pb.min(axis=1)) | (pb.max(axis=1) + tolerance < pa.min(axis=1))
    return ~separated.any(axis=1)


def _through_vertex(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Test beyond a shared vertex moved to the first corner of both triangles."""
    import numpy as np

    u, v = a[:, 1:] - a[:, :1], b[:, 1:] - b[:, :1]
    na, nb = np.cross(u[:, 0], u[:, 1]), np.cross(v[:, 0], v[:, 1])
    da, db = np.linalg.norm(na, axis=1), np.linalg.norm(nb, axis=1)
    parallel = np.linalg.norm(np.cross(na, nb), axis=1) <= ROUND_OFF * da * db

    def ray(edges: np.ndarray, normal: np.ndarray, magnitude: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        distances = np.einsum('fvi,fi->fv', edges, normal)
        distances[np.abs(distances) <= ROUND_OFF * magnitude[:, None]] = 0
        crosses = (distances.min(axis=1) <= 0) & (distances.max(axis=1) >= 0)
        # Sign of the ray is sufficient: normalization would divide by the same positive sum.
        points = np.einsum('fv,fvi->fi', np.abs(distances[:, ::-1]), edges)
        return crosses, points

    ac, ar = ray(u, nb, db)
    bc, br = ray(v, na, da)
    hit = ac & bc & (np.einsum('fi,fi->f', ar, br) > 0)
    if parallel.any():
        # Coplanar wedges overlap beyond their origin if either contains a ray of the other.
        def contains(wedge: np.ndarray, rays: np.ndarray, normals: np.ndarray, magnitudes: np.ndarray) -> np.ndarray:
            first = np.einsum('fvi,fi->fv', np.cross(wedge[:, :1], rays), normals)
            last = np.einsum('fvi,fi->fv', np.cross(rays, wedge[:, 1:]), normals)
            bound = ROUND_OFF * np.linalg.norm(rays, axis=2) * magnitudes[:, None]
            reach = np.linalg.norm(wedge, axis=2)
            return ((first >= -bound * reach[:, :1]) & (last >= -bound * reach[:, 1:])).any(axis=1)

        x, y = u[parallel], v[parallel]
        hit[parallel] = contains(x, y, na[parallel], da[parallel]) | contains(y, x, nb[parallel], db[parallel])
    return hit


def _candidate_hits(a: np.ndarray, b: np.ndarray, indices_a: np.ndarray, indices_b: np.ndarray) -> np.ndarray:
    import numpy as np

    matches = indices_a[:, :, None] == indices_b[:, None, :]
    shared = matches.sum(axis=(1, 2))
    hits = np.zeros(len(a), dtype=bool)
    free = shared == 0
    if free.any():
        hits[free] = _intersect(a[free], b[free])
    one = shared == 1
    if one.any():
        order = np.arange(3)
        ai = (matches[one].any(axis=2).argmax(axis=1)[:, None] + order) % 3
        bi = (matches[one].any(axis=1).argmax(axis=1)[:, None] + order) % 3
        hits[one] = _through_vertex(np.take_along_axis(a[one], ai[:, :, None], axis=1),
                                    np.take_along_axis(b[one], bi[:, :, None], axis=1))
    two = shared == 2
    if two.any():
        row, i, j = np.nonzero(matches[two])
        i, j = i.reshape(-1, 2), j.reshape(-1, 2)
        row, a, b = row[::2], a[two], b[two]
        start = a[row, i[:, 0]]
        edge = a[row, i[:, 1]] - start
        na = np.cross(edge, a[row, 3 - i.sum(axis=1)] - start)
        nb = np.cross(edge, b[row, 3 - j.sum(axis=1)] - start)
        # A shared edge is the entire intersection unless both coplanar faces lie on its same side.
        coplanar = np.linalg.norm(np.cross(na, nb), axis=1) <= ROUND_OFF * np.linalg.norm(na, axis=1) * np.linalg.norm(nb, axis=1)
        hits[two] = coplanar & (np.einsum('fi,fi->f', na, nb) > 0)
    return hits


def _intersection_check(grid: _Grid, tris: np.ndarray, faces: np.ndarray, ids: np.ndarray,
                        origin: np.ndarray, size: float, pair_limit: int, exact_limit: int) -> tuple[dict, dict | None]:
    import numpy as np

    low, high = tris.min(axis=1), tris.max(axis=1)
    visits = tested = hits = 0
    locations, examples = [], []
    complete = True
    for cell in np.flatnonzero(np.diff(grid.starts) >= 2):
        group = grid.owners[grid.starts[cell]:grid.starts[cell + 1]]
        m = len(group)
        rows = np.arange(m, dtype=np.int64)
        offsets = rows * (2 * m - rows - 1) // 2
        for start in range(0, int(offsets[-1]), 2048):
            limit = min(2048, int(offsets[-1]) - start)
            step = min(limit, pair_limit - visits)
            complete &= step == limit
            if not step:
                break
            ordinal = np.arange(start, start + step)
            first = np.searchsorted(offsets, ordinal, side='right') - 1
            a, b = group[first], group[first + 1 + ordinal - offsets[first]]
            visits += step
            # A pair belongs to the first cell shared by both AABBs.
            owner = _key(np.maximum(grid.low[a], grid.low[b]), grid.side) == cell
            overlap = np.all((high[a] + ROUND_OFF >= low[b]) & (high[b] + ROUND_OFF >= low[a]), axis=1)
            a, b = a[owner & overlap], b[owner & overlap]
            if len(a) > exact_limit - tested:
                a, b = a[:exact_limit - tested], b[:exact_limit - tested]
                complete = False
            tested += len(a)
            matched = _candidate_hits(tris[a], tris[b], faces[a], faces[b]) if len(a) else np.empty(0, dtype=bool)
            hits += int(matched.sum())
            left, right = a[matched][:LOCATIONS - len(examples)], b[matched][:LOCATIONS - len(examples)]
            center = (np.maximum(low[left], low[right]) + np.minimum(high[left], high[right])) / 2
            locations.extend((center * size + origin).tolist())
            examples.extend(np.column_stack((ids[left], ids[right])).tolist())
            if not complete:
                break
        if not complete:
            break
    check = {'approximate': True, 'complete': complete, 'candidate_visits': visits,
             'exact_tests': tested, 'candidate_limit': pair_limit, 'exact_limit': exact_limit}
    issue = {'code': 'self_intersections', 'count': hits, 'locations': locations,
             'approximate': True, 'face_pairs': examples} if hits else None
    return check, issue


def _wall_distance(point: np.ndarray, direction: np.ndarray, triangles: np.ndarray) -> float:
    import numpy as np

    a, b, c = triangles.transpose(1, 0, 2)
    u, v = b - a, c - a
    p = np.cross(direction, v)
    det = np.einsum('ij,ij->i', u, p)
    magnitude = np.linalg.norm(np.cross(u, v), axis=1)
    supported = np.abs(det) > ROUND_OFF * magnitude
    with np.errstate(divide='ignore', invalid='ignore'):
        r = point - a
        s = np.einsum('ij,ij->i', r, p) / det
        q = np.cross(r, u)
        t = (q @ direction) / det
        distance = np.einsum('ij,ij->i', v, q) / det
        hit = supported & (s >= -ROUND_OFF) & (t >= -ROUND_OFF) & (s + t <= 1 + ROUND_OFF) & (distance > ROUND_OFF)
    matches = np.flatnonzero(hit)
    if not len(matches):
        return math.inf
    closest = matches[distance[matches].argmin()]
    # The first hit bounds material thickness only if it is an opposing surface.
    return float(distance[closest]) if -det[closest] > 0.5 * magnitude[closest] else math.inf


def _wall_check(grid: _Grid, tris: np.ndarray, faces: np.ndarray, owners: np.ndarray, shells: Shells,
                origin: np.ndarray, size: float) -> tuple[dict, dict | None]:
    import numpy as np

    isolated_inward, unknown = shells.inward()
    eligible = shells.closed & ~shells.inconsistent & ~isolated_inward
    usable = np.flatnonzero(eligible[owners])
    desired = min(RAY_SAMPLES, len(usable))
    samples = usable[np.arange(desired) * len(usable) // max(1, desired)]
    threshold = THIN_RATIO * np.linalg.norm(shells.high - shells.low, axis=1) / size
    hits = visits = tested = 0
    low = np.inf
    locations = []
    for index in samples:
        a, b, c = tris[index]
        normal = np.cross(b - a, c - a)
        direction = -normal / np.linalg.norm(normal)
        point = (a + b + c) / 3
        bound = threshold[owners[index]]
        cells = grid._over_segment(point, point + bound * direction)
        cost = sum(map(len, cells))
        if visits + cost > RAY_LIMIT:
            break
        visits += cost
        tested += 1
        nearby = np.unique(np.concatenate(cells))
        incident = (faces[nearby, :, None] == faces[index, None, :]).any(axis=(1, 2))
        targets = nearby[~incident & eligible[owners[nearby]]]
        minimum = _wall_distance(point, direction, tris[targets])
        if minimum <= bound:
            hits += 1
            low = min(low, minimum * size)
            if len(locations) < LOCATIONS:
                locations.append(((point + minimum * direction / 2) * size + origin).tolist())
    check = {'approximate': True, 'samples': tested, 'eligible_faces': len(usable), 'sample_limit': RAY_SAMPLES,
             'candidate_limit': RAY_LIMIT, 'candidate_visits': visits, 'capped': tested < desired,
             'relative_threshold': THIN_RATIO, 'ambiguous_shells': int(unknown.sum())}
    issue = {'code': 'thin_walls', 'count': hits, 'locations': locations, 'minimum': float(low),
             'approximate': True} if hits else None
    return check, issue


def spatial_checks(mesh: Mesh, usable: np.ndarray, shells: Shells, *, preview: bool = False) -> tuple[dict, list[dict]]:
    """Check spatial defects. E.g. ``spatial_checks(mesh, valid, shells, preview=True)`` skips wall rays."""
    import numpy as np

    ids = np.flatnonzero(usable)
    if not len(ids) or len(ids) > GRID_LIMIT:
        checks = {'self_intersections': {'approximate': True, 'complete': not len(ids), 'exact_tests': 0,
                                         'candidate_visits': 0, 'face_limit': GRID_LIMIT}}
        if not preview:
            checks['thin_walls'] = {'approximate': True, 'samples': 0, 'capped': bool(len(ids))}
        return checks, []
    faces = mesh.faces[ids]
    origin = shells.low.min(axis=0)
    size = float(np.linalg.norm(shells.high.max(axis=0) - origin))
    tris = (mesh.vertices[faces].astype(np.float64) - origin) / size
    grid = _grid(tris.min(axis=1), tris.max(axis=1))
    pair_limit, exact_limit = (RENDER_PAIR_LIMIT, RENDER_TEST_LIMIT) if preview else (PAIR_LIMIT, EXACT_LIMIT)
    intersections, crossing = _intersection_check(grid, tris, faces, ids, origin, size, pair_limit, exact_limit)
    if preview:
        return {'self_intersections': intersections}, [crossing] if crossing else []
    walls, thin = _wall_check(grid, tris, faces, shells.labels[ids], shells, origin, size)
    return {'self_intersections': intersections, 'thin_walls': walls}, [issue for issue in (crossing, thin) if issue]
