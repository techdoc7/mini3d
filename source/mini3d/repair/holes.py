"""Triangulate small planar boundary loops without moving existing vertices."""

from __future__ import annotations

from typing import TYPE_CHECKING

from mini3d.core import Mesh
from mini3d.registry import MAX_HOLE_EDGES, MAX_HOLE_RATIO
from mini3d.validate.edges import Edges, next_corner, packed_edges
from mini3d.validate.topology import ROUND_OFF, Shells

if TYPE_CHECKING:
    import numpy as np

def _turn(a: np.ndarray, b: np.ndarray, c: np.ndarray) -> float:
    u, v = b - a, c - a
    return float(u[0] * v[1] - u[1] * v[0])


def _simple(polygon: np.ndarray) -> bool:
    import numpy as np

    count = len(polygon)
    for i, a in enumerate(polygon):
        b = polygon[(i + 1) % count]
        for j in range(i + 2, count if i else count - 1):
            c, d = polygon[j], polygon[(j + 1) % count]
            if np.any(np.maximum(a, b) + ROUND_OFF < np.minimum(c, d)) or np.any(np.maximum(c, d) + ROUND_OFF < np.minimum(a, b)):
                continue
            ab, cd = [_turn(a, b, p) for p in (c, d)], [_turn(c, d, p) for p in (a, b)]
            if min(ab) <= ROUND_OFF and max(ab) >= -ROUND_OFF and min(cd) <= ROUND_OFF and max(cd) >= -ROUND_OFF:
                return False
    return True


def _triangulate(polygon: np.ndarray, vertices: list[int]) -> list[tuple[int, int, int]]:
    if not _simple(polygon):
        return []
    order = list(range(len(polygon)))
    winding = 1 if sum(_turn(polygon[0], polygon[i], polygon[i + 1]) for i in range(1, len(polygon) - 1)) > 0 else -1
    triangles = []
    while len(order) > 3:
        for i, middle in enumerate(order):
            left, right = order[i - 1], order[(i + 1) % len(order)]
            a, b, c = polygon[[left, middle, right]]
            if winding * _turn(a, b, c) <= ROUND_OFF:
                continue
            if any(all(winding * _turn(x, y, polygon[j]) >= -ROUND_OFF for x, y in ((a, b), (b, c), (c, a)))
                   for j in order if j not in (left, middle, right)):
                continue
            triangles.append((vertices[left], vertices[middle], vertices[right]))
            del order[i]
            break
        else:
            return []
    if winding * _turn(*polygon[order]) <= ROUND_OFF:
        return []
    return [*triangles, tuple(vertices[i] for i in order)]


def _cap(mesh: Mesh, ring: list[int], incident: list[int], edges: Edges, diagonal: float) -> list[tuple[int, int, int]]:
    import numpy as np

    vertices = mesh.vertices
    ring = ring[::-1]  # new faces traverse the boundary opposite to existing ones
    xyz = vertices[ring].astype(np.float64)
    size = float(np.linalg.norm(np.ptp(xyz, axis=0)))
    if size == 0 or size > MAX_HOLE_RATIO * diagonal:
        return []
    origin = xyz[0].copy()
    xyz = (xyz - origin) / size
    normal = np.cross(xyz, np.roll(xyz, -1, axis=0)).sum(axis=0)
    length = np.linalg.norm(normal)
    if length <= ROUND_OFF:
        return []
    normal /= length
    tolerance = 8 * np.finfo(np.float32).eps
    if np.max(np.abs(xyz @ normal)) > tolerance:
        return []
    neighbors = (vertices[mesh.faces[incident]].astype(np.float64) - origin) / size
    if np.max(np.abs(neighbors @ normal)) <= tolerance:
        return []  # a flat sheet or a coplanar rim is not evidence of a missing cap
    triangles = _triangulate(np.delete(xyz, np.argmax(np.abs(normal)), axis=1), ring)
    if triangles:
        keys, counts = np.unique(packed_edges(np.asarray(triangles, dtype=np.uint32)), return_counts=True)
        chords = keys[counts == 2]
        pos = np.searchsorted(edges.keys, chords)
        existing = pos < len(edges.keys)
        if (edges.keys[pos[existing]] == chords[existing]).any():
            return []  # a diagonal already used elsewhere would make a non-manifold edge
    return triangles


def fill_small_holes(mesh: Mesh, edges: Edges, shells: Shells) -> tuple[list[tuple[int, int, int]], int]:
    """Return conservative cap triangles and loop count. E.g. ``caps, filled = fill_small_holes(mesh, edges, shells)``."""
    import numpy as np

    corners = mesh.faces.ravel()
    boundary = edges.order[edges.starts[edges.counts == 1]]
    owners = shells.labels[boundary // 3]
    boundary = boundary[~(shells.bad | shells.inconsistent)[owners]]
    outgoing, incoming = {}, set()
    blocked = set()
    for a, b, face in zip(corners[boundary].tolist(), corners[next_corner(boundary)].tolist(), (boundary // 3).tolist()):
        if a in outgoing:
            blocked.add(a)
        if b in incoming:
            blocked.add(b)
        outgoing[a] = b, face
        incoming.add(b)

    seen, caps = set(), []
    filled = 0
    spans = np.linalg.norm(shells.high - shells.low, axis=1)
    for start in outgoing:
        ring, incident = [], []
        node = start
        while node not in seen and node in outgoing and node not in blocked:
            seen.add(node)
            if len(ring) <= MAX_HOLE_EDGES:
                ring.append(node)
                incident.append(outgoing[node][1])
            node = outgoing[node][0]
        if node == start and 3 <= len(ring) <= MAX_HOLE_EDGES:
            triangles = _cap(mesh, ring, incident, edges, float(spans[shells.labels[incident[0]]]))
            if triangles:
                caps.extend(triangles)
                filled += 1
    return caps, filled
