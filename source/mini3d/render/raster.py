"""Vectorized triangle coverage, with a packed depth/owner buffer for deterministic ties."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import numpy as np

FRAGMENTS = 65_536
_SIGN = 0x80000000
_U32_MAX = 0xFFFFFFFF
_EDGE_TOLERANCE = 64 * 2.0**-52


def _coverage(origin: np.ndarray, a: np.ndarray, b: np.ndarray, inverse: np.ndarray,
              x: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    dx, dy = x - origin[:, 0], y - origin[:, 1]
    return (dx * b[:, 1] - dy * b[:, 0]) * inverse, (a[:, 0] * dy - a[:, 1] * dx) * inverse


def rasterize(triangles: np.ndarray, width: int, height: int) -> tuple[np.ndarray, np.ndarray]:
    """Return visible triangle indices (-1 for background) and depth. E.g. ``owner, z = rasterize(tris, 256, 256)``."""
    import numpy as np

    zbuffer = np.zeros(width * height, dtype=np.uint64)
    start = triangles[:, 0]
    a, b = triangles[:, 1] - start, triangles[:, 2] - start
    area = a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]
    low = np.maximum(np.ceil(triangles[..., :2].min(axis=1) - .5), 0)
    high = np.minimum(np.floor(triangles[..., :2].max(axis=1) - .5), [width - 1, height - 1])
    ids = np.flatnonzero(np.all(high >= low, axis=1) & (np.abs(area) > _EDGE_TOLERANCE))
    left, top = low[ids].astype(np.int32).T
    widths, heights = (high[ids] - low[ids] + 1).astype(np.int64).T
    ends = np.cumsum(widths * heights, dtype=np.int64)
    starts = ends - widths * heights
    for first in range(0, int(ends[-1]) if len(ends) else 0, FRAGMENTS):
        batch = np.arange(first, min(first + FRAGMENTS, ends[-1]))
        boxes = np.searchsorted(ends, batch, side='right')
        ordinal = batch - starts[boxes]
        row, col = np.divmod(ordinal, widths[boxes])
        x, y, faces = left[boxes] + col, top[boxes] + row, ids[boxes]
        u, v = _coverage(start[faces], a[faces], b[faces], 1 / area[faces], x + .5, y + .5)
        inside = (u >= -_EDGE_TOLERANCE) & (v >= -_EDGE_TOLERANCE) & (u + v <= 1 + _EDGE_TOLERANCE)
        faces, u, v = faces[inside], u[inside], v[inside]
        z = (start[faces, 2] + u * a[faces, 2] + v * b[faces, 2]).astype(np.float32)
        z[z == 0] = 0.  # +0 and -0 represent the same depth
        bits = z.view(np.uint32)
        ordered = np.where(bits & _SIGN, ~bits, bits ^ _SIGN)
        key = (ordered.astype(np.uint64) << 32) | (_U32_MAX - faces.astype(np.uint64))
        np.maximum.at(zbuffer, y[inside] * width + x[inside], key)
    owner = np.full(zbuffer.shape, -1, dtype=np.int32)
    depth = np.full(zbuffer.shape, -np.inf, dtype=np.float32)
    occupied = zbuffer != 0
    value = zbuffer[occupied]
    owner[occupied] = _U32_MAX - (value & _U32_MAX)
    ordered = (value >> 32).astype(np.uint32)
    depth[occupied] = np.where(ordered & _SIGN, ordered ^ _SIGN, ~ordered).view(np.float32)
    return owner.reshape(height, width), depth.reshape(height, width)


def edge_weights(triangles: np.ndarray, x: np.ndarray, y: np.ndarray,
                 cut: np.ndarray | None, samples: int = 1) -> tuple[np.ndarray, np.ndarray | None]:
    """Compute pixel-line coverage at triangle sides. E.g. ``wire, rim = edge_weights(tris, x, y, cuts)``."""
    import numpy as np

    xy = triangles[..., :2]
    a, b = xy[:, 1] - xy[:, 0], xy[:, 2] - xy[:, 0]
    area = a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]
    u, v = _coverage(xy[:, 0], a, b, 1 / area, x + .5, y + .5)
    barycentric = np.column_stack((1 - u - v, u, v))
    length = np.linalg.norm(np.roll(xy, 1, axis=1) - np.roll(xy, 2, axis=1), axis=2)
    distance = np.maximum(barycentric * np.abs(area[:, None]) / (length * samples), 0)
    wire = np.clip(1 - distance.min(axis=1) / 1.15, 0, 1) * .72
    rim = np.clip((1.9 - np.where(cut, distance, np.inf).min(axis=1)) / .9, 0, 1) if cut is not None else None
    return wire, rim
