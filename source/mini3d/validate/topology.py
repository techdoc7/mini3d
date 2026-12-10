"""Indexed face defects, connected shells and local-origin measurements."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from mini3d.core import Mesh
from .edges import Edges, next_corner

if TYPE_CHECKING:
    import numpy as np

ROUND_OFF = 64 * 2.0**-52  # relative float64 roundoff, not a scene-unit threshold
BATCH = 32768


def face_defects(mesh: Mesh, *, coincident: bool = False) -> tuple[np.ndarray, np.ndarray]:
    """Mask degenerate faces and later copies. E.g. ``face_defects(mesh, coincident=True)`` ignores split indices for duplicates."""
    import numpy as np

    faces, points = mesh.faces, mesh.vertices
    degenerate = np.empty(len(faces), dtype=bool)
    for start in range(0, len(faces), BATCH):
        a, b, c = points[faces[start:start + BATCH]].astype(np.float64).transpose(1, 0, 2)
        u, v, w = b - a, c - a, c - b
        size2 = np.maximum.reduce([np.einsum('ij,ij->i', edge, edge) for edge in (u, v, w)])
        degenerate[start:start + len(a)] = np.linalg.norm(np.cross(u, v), axis=1) <= ROUND_OFF * size2
    if coincident:
        _, ids = np.unique(points, axis=0, return_inverse=True)
        faces = ids.astype(np.uint32)[faces]
    ordered = np.sort(faces, axis=1)
    _, first = np.unique(ordered, axis=0, return_index=True)
    duplicate = np.ones(len(faces), dtype=bool)
    duplicate[first] = False
    return degenerate, duplicate


def _roots(count: int, left: np.ndarray, right: np.ndarray) -> np.ndarray:
    import numpy as np

    parent = np.arange(count, dtype=np.intp)
    while len(left):
        a, b = parent[left], parent[right]
        linked = a != b
        if not linked.any():
            break
        a, b = a[linked], b[linked]
        np.minimum.at(parent, np.maximum(a, b), np.minimum(a, b))
        while True:
            jump = parent[parent]
            if np.array_equal(jump, parent):
                break
            parent = jump
    return parent


def _bad_vertices(mesh: Mesh, a: np.ndarray, b: np.ndarray) -> np.ndarray:
    import numpy as np

    if not len(a):
        # Isolated triangles can still share a vertex without sharing an edge.
        return np.bincount(mesh.faces.ravel(), minlength=len(mesh.vertices)) > 1
    corners = mesh.faces.ravel()
    an, bn = next_corner(a), next_corner(b)
    aligned = (corners[a] < corners[an]) == (corners[b] < corners[bn])
    left = np.r_[a, an]
    right = np.r_[np.where(aligned, b, bn), np.where(aligned, bn, b)]
    fans = _roots(len(corners), left, right)
    return np.bincount(corners[fans == np.arange(len(corners))], minlength=len(mesh.vertices)) > 1


@dataclass(slots=True)
class Shells:
    """Edge-connected shells, with arrays indexed by component. E.g. ``shells.area.argmax()`` finds the main shell."""

    labels: np.ndarray
    first_faces: np.ndarray
    low: np.ndarray
    high: np.ndarray
    area: np.ndarray
    signed_volume: np.ndarray
    boundary: np.ndarray
    closed: np.ndarray
    inconsistent: np.ndarray
    bad: np.ndarray
    non_manifold_vertices: np.ndarray

    def inward(self) -> tuple[np.ndarray, np.ndarray]:
        """Separate definitely inward isolated shells from overlapping/ambiguous ones. E.g. ``flip, unknown = shells.inward()``."""
        import numpy as np

        margin = ROUND_OFF * self.area * np.linalg.norm(self.high - self.low, axis=1)
        inward = self.closed & ~self.inconsistent & (self.signed_volume < -margin)
        unknown = self.overlapping(inward, np.ones_like(inward))
        return inward & ~unknown, unknown

    def overlapping(self, candidates: np.ndarray, reference: np.ndarray) -> np.ndarray:
        """Find candidate boxes overlapping other shells, conservatively stopping at a work cap.

        Example: ``shells.overlapping(tiny, ~tiny)`` keeps potential cavities in substantial shells.
        """
        import numpy as np

        ids, others = np.flatnonzero(candidates), np.flatnonzero(reference)
        if len(ids) * len(others) > 100_000:
            return candidates.copy()
        low, high = self.low[others], self.high[others]
        overlap = np.zeros_like(candidates)
        for index in ids:
            near = np.all((high >= self.low[index]) & (low <= self.high[index]), axis=1)
            overlap[index] = (near & (others != index)).any()
        return overlap


def analyze_shells(mesh: Mesh, edges: Edges, winding: np.ndarray, invalid: np.ndarray) -> Shells:
    """Analyze connectivity, bounds and volume. E.g. ``shells.labels[i]`` identifies face i's shell."""
    import numpy as np

    faces, points = mesh.faces, mesh.vertices
    a, b = edges.linked_corners()
    roots = _roots(len(faces), a // 3, b // 3)
    first, labels = np.unique(roots, return_inverse=True)
    vertex_bad = _bad_vertices(mesh, a, b)
    del a, b, roots
    count = len(first)
    low = np.full((count, 3), np.inf)
    high = np.full((count, 3), -np.inf)
    area, volume = np.zeros(count), np.zeros(count)
    origin = points[faces[first, 0]].astype(np.float64)
    for start in range(0, len(faces), BATCH):
        batch = faces[start:start + BATCH]
        x, y, z = points[batch].astype(np.float64).transpose(1, 0, 2)
        ids = labels[start:start + len(batch)]
        normals = np.cross(y - x, z - x)
        area += np.bincount(ids, np.linalg.norm(normals, axis=1) / 2, minlength=count)
        tetrahedra = np.einsum('ij,ij->i', x - origin[ids], normals)
        volume += np.bincount(ids, tetrahedra, minlength=count)
        np.minimum.at(low, ids, np.minimum(np.minimum(x, y), z))
        np.maximum.at(high, ids, np.maximum(np.maximum(x, y), z))
    edge_owners = labels[edges.order[edges.starts] // 3]
    boundary, bad, inconsistent = (np.zeros(count, dtype=bool) for _ in range(3))
    boundary[edge_owners[edges.counts == 1]] = True
    bad[edge_owners[edges.counts > 2]] = True
    bad[labels[invalid | vertex_bad[faces].any(axis=1)]] = True
    inconsistent[edge_owners[winding]] = True
    return Shells(labels, first, low, high, area, volume / 6, boundary, ~boundary & ~bad, inconsistent, bad, vertex_bad)


def planar_open_shells(mesh: Mesh, shells: Shells) -> np.ndarray:
    """Find planar open components using their strongest triangle plane. E.g. ``planar_open_shells(mesh, shells)``."""
    import numpy as np

    candidates = shells.boundary & ~shells.bad
    if not candidates.any():
        return candidates
    ids = np.flatnonzero(candidates[shells.labels])
    rows = shells.labels[ids]
    corners = mesh.vertices[mesh.faces[ids]].astype(np.float64)
    a, b, c = corners.transpose(1, 0, 2)
    normals = np.cross(b - a, c - a)
    length = np.linalg.norm(normals, axis=1)
    largest = np.zeros(len(candidates))
    np.maximum.at(largest, rows, length)
    best = np.flatnonzero(length == largest[rows])
    representative = np.full(len(candidates), len(ids), dtype=np.intp)
    np.minimum.at(representative, rows[best], best)
    ref = representative[rows]
    distance = np.abs(np.einsum('fvi,fi->fv', corners - a[ref, None], normals[ref] / length[ref, None]))
    span = np.linalg.norm(shells.high - shells.low, axis=1)
    # A rigid transform rounded to float32 moves points slightly off their source plane.
    bad = (distance > (4 * np.finfo(np.float32).eps * span[rows, None])).any(axis=1)
    candidates[rows[bad]] = False
    return candidates
