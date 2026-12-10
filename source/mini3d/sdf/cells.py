"""Resolve the contour graph of a cube using its twelve edges and six faces."""

from __future__ import annotations

from functools import lru_cache
from itertools import product
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import numpy as np

CORNERS = tuple(product((0, 1), repeat=3))
EDGES = tuple((i, j, next(axis for axis in range(3) if CORNERS[i][axis] != CORNERS[j][axis]))
              for i in range(8) for j in range(i + 1, 8) if (i ^ j) in (1, 2, 4))
_EDGE_IDS = {(a, b): i for i, (a, b, _) in enumerate(EDGES)}


def _cycles() -> tuple[tuple[int, ...], ...]:
    rings = []
    for axis in range(3):
        d, u, v = 4 >> axis, 4 >> ((axis + 1) % 3), 4 >> ((axis + 2) % 3)
        for start in (0, d):
            rings.append((start, start + u, start + u + v, start + v))
    return tuple(rings)


_CYCLES = _cycles()
_FACE_EDGES = tuple(tuple(_EDGE_IDS[tuple(sorted((a, b)))] for a, b in zip(ring, ring[1:] + ring[:1])) for ring in _CYCLES)


def local_edges(axis: int) -> tuple[int, int, int, int]:
    """Map a primal edge to its four local crossing edges. E.g. ``local_edges(0)`` for an X edge."""
    d, u, v = 4 >> axis, 4 >> ((axis + 1) % 3), 4 >> ((axis + 2) % 3)
    return tuple(_EDGE_IDS[a, a + d] for a in (0, u, u + v, v))


@lru_cache(maxsize=512)
def _patterns(signs: int, deciders: int) -> tuple[tuple[int, ...], ...]:
    crossing = [bool((signs >> a) & 1) != bool((signs >> b) & 1) for a, b, _ in EDGES]
    parents = list(range(12))

    def root(edge: int) -> int:
        while edge != parents[edge]:
            edge = parents[edge]
        return edge

    def join(i: int, j: int) -> None:
        a, b = root(i), root(j)
        parents[max(a, b)] = min(a, b)

    for face, cycle in enumerate(_FACE_EDGES):
        selected = [edge for edge in cycle if crossing[edge]]
        if len(selected) == 2:
            join(*selected)
        elif len(selected) == 4:
            a, b, c, d = cycle
            if deciders & (1 << face):
                join(a, b)
                join(c, d)
            else:
                join(a, d)
                join(b, c)
    groups = {}
    for edge, hit in enumerate(crossing):
        if hit:
            groups.setdefault(root(edge), []).append(edge)
    return tuple(map(tuple, groups.values()))


def split_cells(values: np.ndarray, signs: np.ndarray, count: np.ndarray) -> list[tuple[int, tuple[tuple[int, ...], ...]]]:
    """Find cells with separate contour loops. E.g. ``split_cells(samples, samples < 0, hits)``."""
    import numpy as np

    rows = np.flatnonzero(count >= 6)  # each loop needs at least three crossings
    if not len(rows):
        return []
    samples = values[rows]
    masks = signs[rows] @ (1 << np.arange(8, dtype=np.int32))
    choices = np.zeros(len(rows), dtype=np.uint8)
    for face, cycle in enumerate(_CYCLES):
        x = samples[:, cycle]
        # Shared faces use the same corner order and bilinear determinant, in both cells.
        scale = np.abs(x).max(axis=1, keepdims=True)
        x /= np.where(scale, scale, 1.)
        positive = x[:, 0]*x[:, 2] >= x[:, 1]*x[:, 3]
        choices |= positive.astype(np.uint8) << face
    split = []
    for row, mask, choice in zip(rows.tolist(), masks.tolist(), choices.tolist()):
        groups = _patterns(mask, choice)
        if len(groups) > 1:
            split.append((row, groups))
    return split
