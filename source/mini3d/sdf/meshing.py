"""Brick-wise surface nets with exact, integer-ID seam welding."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import product
from typing import TYPE_CHECKING

from mini3d import registry
from mini3d.core import Mesh
from .cells import CORNERS, EDGES, local_edges, split_cells
from .field import Bounds, Field, _evaluate

if TYPE_CHECKING:
    import numpy as np

@dataclass(slots=True)
class _VertexBlock:
    ids: np.ndarray
    points: np.ndarray
    aliases: np.ndarray


def mesh_capacity(resolution: int | Sequence[int]) -> tuple[int, int]:
    """Bound vertex and triangle counts up front. E.g. ``mesh_capacity(8)`` for an 8³ grid."""
    cells = math.prod(_dimensions(resolution))
    return min(4 * cells, registry.MAX_SDF_VERTICES), min(6 * cells, registry.MAX_SDF_TRIANGLES)


def _dimensions(resolution: int | Sequence[int]) -> tuple[int, int, int]:
    return (resolution,) * 3 if isinstance(resolution, int) else tuple(resolution)


def _brick_bytes(resolution: int | Sequence[int], chunk_size: int, depth: int) -> int:
    samples = math.prod(min(n, chunk_size) + 1 for n in _dimensions(resolution))
    return samples * (360 + 64*depth) + 4_000_000


def _grid_bounds(field: Field, resolution: tuple[int, int, int], bounds: dict | None) -> Bounds:
    if bounds is not None:
        return tuple(bounds['min']), tuple(bounds['max'])
    window = field.bounds()
    if window is None:
        raise ValueError('This SDF has no automatic bounds. Supply bounds with min and max XYZ.')
    low, high = window
    extent = tuple(b - a for a, b in zip(low, high))
    # Add guard cells around the zero set. Also pad very thin axes relative to the
    # largest axis, so the brick samples on both sides of a thin surface.
    gap = tuple(max(width, max(extent) / n) * 2 / n for width, n in zip(extent, resolution))
    return tuple(a - d for a, d in zip(low, gap)), tuple(b + d for b, d in zip(high, gap))


def _check_grid(field: Field, resolution: tuple[int, int, int], chunk_size: int, bounds: dict | None) -> Bounds:
    # Adjacent bricks share lattice points; each axis contributes one extra sample per brick.
    count = math.prod(n + (n + chunk_size - 1)//chunk_size for n in resolution)
    if count * field.cost > registry.MAX_SDF_WORK:
        raise ValueError(f'SDF sampling work ({count * field.cost:,}) exceeds its budget. '
                         'Lower resolution, use larger bricks, or simplify the field.')
    lo, hi = _grid_bounds(field, resolution, bounds)
    if any(not math.isfinite(a) or not math.isfinite(b) or not a < b for a, b in zip(lo, hi)):
        raise ValueError('SDF bounds collapsed at this coordinate scale. Rescale or provide a finite min/max box.')
    return lo, hi


def _samples(field: Field, start: tuple[int, ...], stop: tuple[int, ...], low: np.ndarray, step: np.ndarray) -> np.ndarray:
    import numpy as np

    size = tuple(b - a + 1 for a, b in zip(start, stop))
    lattice = np.empty((*size, 3), dtype=np.float64)
    for axis, (a, b) in enumerate(zip(start, stop)):
        shape = [1, 1, 1]
        shape[axis] = size[axis]
        lattice[..., axis] = (low[axis] + step[axis] * np.arange(a, b + 1)).reshape(shape)
    values = _evaluate(field, lattice)
    if not np.isfinite(values).all():
        raise ValueError('SDF evaluation became nonfinite. Use a smaller coordinate range or milder warp.')
    return values


def _clipped(inside: np.ndarray, start: tuple[int, ...], stop: tuple[int, ...], dims: tuple[int, ...]) -> bool:
    for axis in range(3):
        if start[axis] == 0 and inside.swapaxes(axis, 0)[0].any():
            return True
        if stop[axis] == dims[axis] and inside.swapaxes(axis, 0)[-1].any():
            return True
    return False


def _vertices(values: np.ndarray, inside: np.ndarray, start: tuple[int, ...], low: np.ndarray,
              step: np.ndarray, strides: np.ndarray) -> _VertexBlock | None:
    import numpy as np

    windows = [tuple(slice(i, None if i else -1) for i in corner) for corner in CORNERS]
    a = inside[windows[0]]
    active = np.zeros_like(a)
    for window in windows[1:]:
        active |= inside[window] != a
    index = np.nonzero(active)
    cuboids = np.column_stack(index)
    if not len(cuboids):
        return None
    corners = np.column_stack([values[window][index] for window in windows])
    signs = np.column_stack([inside[window][index] for window in windows])
    totals = np.zeros((len(cuboids), 3), dtype=np.float64)
    counts = np.zeros(len(cuboids), dtype=np.uint8)
    for a, b, axis in EDGES:
        change = signs[:, a] != signs[:, b]
        f, g = corners[change, a], corners[change, b]
        totals[change] += CORNERS[a]
        totals[change, axis] += f / (f - g)
        counts += change
    coords = cuboids + start
    averages = totals / counts[:, None]
    ids = ((coords @ strides) << 4).astype(np.uint32)
    extra_id, extra_points, aliases = [], [], []
    for row, groups in split_cells(corners, signs, counts):
        base = int(ids[row])
        for j, group in enumerate(groups):
            crossings = []
            for edge in group:
                u, v, axis = EDGES[edge]
                p, q = corners[row, u], corners[row, v]
                point = list(CORNERS[u])
                point[axis] += p / (p - q)
                crossings.append(point)
            average = np.mean(crossings, axis=0)
            if not j:
                averages[row] = average
            else:
                extra_id.append(base + j)
                extra_points.append(low + step * (coords[row] + average))
                aliases.extend((base + edge, base + j) for edge in group)
    xyz = low + step * (coords + averages)
    if extra_id:
        ids = np.concatenate((ids, np.asarray(extra_id, dtype=np.uint32)))
        xyz = np.vstack((xyz, extra_points))
    with np.errstate(over='ignore', invalid='ignore'):
        points = xyz.astype(np.float32)
    if not np.isfinite(points).all():
        raise ValueError('SDF surface exceeds the float32 vertex range. Rescale the field or tighten its bounds.')
    return _VertexBlock(ids, points, np.asarray(aliases, dtype=np.uint32).reshape(-1, 2))


def _quads(inside: np.ndarray, start: tuple[int, ...], strides: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    import numpy as np

    anchor = inside[:-1, :-1, :-1]
    ids, quads = [], []
    for axis in range(3):
        offset = [slice(None, -1)] * 3
        offset[axis] = slice(1, None)
        coords = np.column_stack(np.nonzero(anchor != inside[tuple(offset)]))
        cells = coords + start
        u, v = (axis + 1) % 3, (axis + 2) % 3
        valid = (cells[:, u] > 0) & (cells[:, v] > 0)
        p = cells[valid] @ strides
        # Each of the four incident cells has a globally defined integer ID.
        # This order has a positive-axis normal; reverse on a positive-to-negative crossing.
        ring = (np.column_stack((p, p - strides[u], p - strides[u] - strides[v], p - strides[v])) << 4) + local_edges(axis)
        inward = ~anchor[tuple(coords[valid].T)]
        ring[inward] = ring[inward, ::-1]
        ids.append((3*p + axis).astype(np.uint32))
        quads.append(ring.astype(np.uint32))
    return np.concatenate(ids), np.vstack(quads)


def _stitch(vertex_blocks: list[_VertexBlock], quad_blocks: list[tuple[np.ndarray, np.ndarray]]) -> Mesh:
    import numpy as np
    from mini3d.validate.topology import BATCH

    cell_ids = np.concatenate([block.ids for block in vertex_blocks])
    order = np.argsort(cell_ids, kind='stable')
    vertices = np.vstack([block.points for block in vertex_blocks])[order]
    sorted_ids = cell_ids[order]
    aliases = np.vstack([block.aliases for block in vertex_blocks])
    aliases = aliases[np.argsort(aliases[:, 0], kind='stable')]
    vertex_blocks.clear()

    keys = np.concatenate([ids for ids, _ in quad_blocks])
    quads = np.vstack([array for _, array in quad_blocks])[np.argsort(keys, kind='stable')]
    quad_blocks.clear()
    faces = np.empty((len(keys), 2, 3), dtype=np.uint32)
    for start in range(0, len(quads), BATCH):
        records = quads[start:start+BATCH]
        reference = records & np.uint32(0xFFFFFFF0)
        if len(aliases):
            found = np.searchsorted(aliases[:, 0], records).clip(max=len(aliases)-1)
            match = aliases[found, 0] == records
            reference[match] = aliases[found[match], 1]
        ids = np.searchsorted(sorted_ids, reference)
        if (ids == len(vertices)).any() or not np.array_equal(sorted_ids[ids], reference):
            raise ValueError('SDF surface nets left an unmatched brick seam. Try a different resolution.')
        a, b, c, d = vertices[ids].astype(np.float64).transpose(1, 0, 2)
        ac, bd = a-c, b-d
        alternate = np.einsum('ij,ij->i', bd, bd) < np.einsum('ij,ij->i', ac, ac)
        ids[alternate] = np.roll(ids[alternate], -1, axis=1)
        faces[start:start+len(ids), 0] = ids[:, [0, 1, 2]]
        faces[start:start+len(ids), 1] = ids[:, [0, 2, 3]]
    used, remap = np.unique(faces, return_inverse=True)
    return Mesh(vertices[used], remap.reshape(-1, 3))


def sdf_to_mesh(field: Field, *, resolution: int | Sequence[int] = registry.SDF_RESOLUTION,
                bounds: dict | None = None, chunk_size: int = registry.SDF_CHUNK,
                allow_open: bool = registry.SDF_ALLOW_OPEN) -> Mesh:
    """Sample a signed field. E.g. ``sdf_to_mesh(sdf_create(), resolution=40, chunk_size=12)``."""
    import numpy as np
    from mini3d.validate import inspect_mesh

    registry.check_parameters('sdf_to_mesh', resolution=resolution, bounds=bounds, chunk_size=chunk_size, allow_open=allow_open)
    dims = _dimensions(resolution)
    low, high = np.asarray(_check_grid(field, dims, chunk_size, bounds))
    if np.any(np.abs([low, high]) > 2 * registry._FLOAT32_MAX):
        raise ValueError('SDF sampling bounds exceed its coordinate range. Rescale the field or provide tighter bounds.')
    step = (high - low) / dims
    strides = np.asarray((dims[1] * dims[2], dims[2], 1))
    vertex_blocks, quad_blocks = [], []
    nv, nf = 0, 0
    max_vertices, max_faces = mesh_capacity(dims)
    extent = field.bounds()
    for start in product(*(range(0, n, chunk_size) for n in dims)):
        stop = tuple(min(n, a + chunk_size) for n, a in zip(dims, start))
        if extent is not None and (np.any(low + step*stop < extent[0]) or np.any(low + step*start > extent[1])):
            continue  # This brick cannot contain f <= 0, including all shared faces.
        samples = _samples(field, start, stop, low, step)
        inside = samples < 0
        if not allow_open and _clipped(samples <= 0, start, stop, dims):
            raise ValueError('SDF touches the sampling boundary. Enlarge the bounds or set allow_open=true for a clipped surface.')
        if not inside.any() or inside.all():
            continue
        block = _vertices(samples, inside, start, low, step, strides)
        keys, quads = _quads(inside, start, strides)
        nv += len(block.ids) if block is not None else 0
        nf += 2 * len(keys)
        if nv > max_vertices or nf > max_faces:
            raise ValueError('SDF output exceeds the mesh budget. Lower resolution or mesh smaller pieces separately.')
        if block is not None:
            vertex_blocks.append(block)
        if len(keys):
            quad_blocks.append((keys, quads))
    if not nf:
        raise ValueError('SDF has no sampled surface. Inspect the field and adjust its bounds or resolution.')
    mesh = _stitch(vertex_blocks, quad_blocks)
    report = inspect_mesh(mesh)
    rejected = {'non_manifold_edges', 'non_manifold_vertices', 'degenerate_faces', 'inconsistent_winding', 'duplicate_faces'}
    if not allow_open:
        rejected.add('boundary_edges')
    invalid = [f"{i['code'].replace('_', ' ')} ({i['count']})" for i in report['issues'] if i['code'] in rejected]
    if invalid:
        raise ValueError(f"SDF surface is ambiguous at this resolution: {', '.join(invalid)}. "
                         'Resolve thin contacts, shift bounds, or increase resolution.')
    return mesh
