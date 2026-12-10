"""Bounded preview simplification and polygon clipping for raster input."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import numpy as np

CLIP_BATCH = 4096
CLIP_TOLERANCE = 64 * 2.0**-52


def face_quotas(counts: list[int], cap: int) -> list[int]:
    """Allocate a global preview budget. E.g. ``face_quotas([12, 1000], 100) == [12, 88]``."""
    if sum(counts) <= cap:
        return counts.copy()
    active = sum(n > 0 for n in counts)
    minimum = min(64, max(1, cap // active))
    quotas = [min(n, minimum) for n in counts]
    if sum(quotas) > cap:
        # Very small configured cap: reserve one triangle per part until it runs out.
        remaining = cap
        for i, n in enumerate(quotas):
            quotas[i] = min(n, remaining)
            remaining -= quotas[i]
        return quotas
    remaining = cap - sum(quotas)
    extras = [n - used for n, used in zip(counts, quotas)]
    total = sum(extras)
    shares = [divmod(n * remaining, total) for n in extras]
    for i, (whole, _) in enumerate(shares):
        quotas[i] += whole
    order = sorted(range(len(shares)), key=lambda i: -shares[i][1])
    for i in order[:cap - sum(quotas)]:
        quotas[i] += 1
    return quotas


def _cluster(points: np.ndarray, faces: np.ndarray, coordinates: np.ndarray, side: int) -> np.ndarray:
    import numpy as np

    cells = np.minimum((coordinates * side).astype(np.uint64), side - 1)
    keys = (cells[:, 0] * side + cells[:, 1]) * side + cells[:, 2]
    _, remap, counts = np.unique(keys, return_inverse=True, return_counts=True)
    mapped = remap[faces]
    ordered = np.sort(mapped, axis=1)
    keep = np.flatnonzero((ordered[:, 0] != ordered[:, 1]) & (ordered[:, 1] != ordered[:, 2]))
    _, first = np.unique(ordered[keep], axis=0, return_index=True)
    if not len(first):
        return np.empty((0, 3, 3), dtype=np.float64)
    centers = np.column_stack([np.bincount(remap, weights=axis) / counts for axis in points.T])
    return centers[mapped[keep[np.sort(first)]]]


def preview_triangles(points: np.ndarray, faces: np.ndarray, quota: int) -> np.ndarray:
    """Build an isolated vertex-cluster preview. E.g. ``preview_triangles(mesh.vertices, mesh.faces, 1500)``."""
    import numpy as np

    if len(faces) <= quota:
        return points[faces].astype(np.float64, copy=False)
    if not quota:
        return np.empty((0, 3, 3), dtype=np.float64)
    used, compact = np.unique(faces, return_inverse=True)
    vertices = points[used].astype(np.float64, copy=False)
    low = vertices.min(axis=0)
    span = np.ptp(vertices, axis=0).max()
    if not span:
        return points[faces[:quota]].astype(np.float64, copy=False)
    coords = (vertices - low) / span
    side = max(2, int(math.sqrt(quota) * .68))
    best, fine = None, None
    lower, upper = 1, 0
    for _ in range(6):
        triangles = _cluster(vertices, compact.reshape(-1, 3), coords, side)
        if len(triangles) > quota:
            upper, fine = side, triangles
        else:
            if len(triangles) and (best is None or len(triangles) > len(best)):
                best = triangles
            lower = max(lower, side)
            if len(triangles) >= .92 * quota:
                break
        if upper:
            next_side = (lower + upper) // 2
        else:
            next_side = max(side + 1, side * 3 // 2)
        if next_side == side or next_side == lower and upper:
            break
        side = next_side
    if best is not None:
        return best
    # A very small quota may skip over every nonempty clustering resolution.
    if fine is not None:
        return fine[np.arange(quota) * len(fine) // quota]
    return points[faces[np.arange(quota) * len(faces) // quota]].astype(np.float64, copy=False)


def _distances(points: np.ndarray, plane: np.ndarray) -> np.ndarray:
    import numpy as np

    d = np.einsum('...i,i->...', points, plane[:3]) - plane[3]
    return np.where(np.abs(d) <= CLIP_TOLERANCE, 0., d)


def _intersections(a: np.ndarray, b: np.ndarray, da: np.ndarray, db: np.ndarray, plane: np.ndarray) -> np.ndarray:
    import numpy as np

    span = da - db
    result = (-db / span)[:, None] * a + (da / span)[:, None] * b
    # Solve for the dominant coordinate to put each crossing back on the plane.
    dominant = int(np.argmax(np.abs(plane[:3])))
    axes = [i for i in range(3) if i != dominant]
    result[:, dominant] = (plane[3] - result[:, axes] @ plane[axes]) / plane[dominant]
    return result


def _polygon_batch(triangles: np.ndarray, planes: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    import numpy as np

    capacity = 3 + len(planes)
    polygons = np.zeros((len(triangles), capacity, 3), dtype=np.float64)
    polygons[:, :3] = triangles
    count = np.full(len(triangles), 3)
    corners = np.arange(capacity)[None, :]
    rows = np.arange(len(triangles))[:, None]
    for plane in planes:
        distance = _distances(polygons, plane)
        previous = np.where(corners == 0, np.maximum(count[:, None] - 1, 0), corners - 1)
        before = distance[rows, previous]
        inside = (distance <= 0) & (corners < count[:, None])
        # An endpoint exactly on the plane is already emitted as that endpoint.
        cross = (((before < 0) & (distance > 0)) | ((before > 0) & (distance < 0))) & (corners < count[:, None])
        events = np.stack((cross, inside), axis=2).reshape(len(triangles), -1)
        positions = events.cumsum(axis=1).reshape(len(triangles), capacity, 2) - 1
        count = events.sum(axis=1)
        clipped = np.zeros_like(polygons)
        x, y = np.nonzero(cross)
        clipped[x, positions[x, y, 0]] = _intersections(polygons[x, previous[x, y]], polygons[x, y], before[x, y], distance[x, y], plane)
        x, y = np.nonzero(inside)
        clipped[x, positions[x, y, 1]] = polygons[x, y]
        polygons = clipped
    x, j = np.nonzero(np.arange(1, capacity - 1) < count[:, None] - 1)
    return np.stack((polygons[x, 0], polygons[x, j + 1], polygons[x, j + 2]), axis=1), x


def clip_triangles(triangles: np.ndarray, planes: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Clip to normalized half-spaces, returning geometry and parent IDs.

    Example: ``clip_triangles(tris, np.array([[1, 0, 0, 0]]))`` keeps the X <= 0 half.
    """
    import numpy as np

    if not len(planes) or not len(triangles):
        return triangles, np.arange(len(triangles))
    kept, owners = [], []
    for start in range(0, len(triangles), CLIP_BATCH):
        tri = triangles[start:start + CLIP_BATCH]
        whole = np.ones(len(tri), dtype=bool)
        outside = np.zeros(len(tri), dtype=bool)
        for plane in planes:
            d = _distances(tri, plane)
            whole &= (d <= 0).all(axis=1)
            outside |= (d > 0).all(axis=1)
        partial = np.flatnonzero(~(whole | outside))
        full = np.flatnonzero(whole)
        if not len(partial):
            kept.append(tri[full])
            owners.append(full + start)
            continue
        clipped, parents = _polygon_batch(tri[partial], planes)
        ids = np.r_[full, partial[parents]]
        order = ids.argsort(kind='stable')
        kept.append(np.concatenate((tri[full], clipped))[order])
        owners.append(ids[order] + start)
    return np.concatenate(kept), np.concatenate(owners)


def clip_lines(lines: np.ndarray, planes: np.ndarray) -> np.ndarray:
    """Clip world markers in the same normalized half-spaces. E.g. ``clip_lines(segments, planes)``."""
    import numpy as np

    lines = lines.copy()
    for plane in planes:
        ds = _distances(lines, plane)
        kept = (ds <= 0).any(axis=1)
        lines, ds = lines[kept], ds[kept]
        ids = np.flatnonzero((ds > 0).any(axis=1))
        corner = (ds[ids, 1] > 0).astype(np.intp)
        a, b = lines[ids, 0], lines[ids, 1]
        lines[ids, corner] = _intersections(a, b, ds[ids, 0], ds[ids, 1], plane)
    return lines
