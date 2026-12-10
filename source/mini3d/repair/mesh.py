"""Deterministic local cleanup of indexed triangles."""

from __future__ import annotations

from collections import deque
from itertools import product
from typing import TYPE_CHECKING

from mini3d.core import Mesh
from mini3d.registry import TINY_AREA, TINY_SPAN, WELD_RATIO
from mini3d.validate.edges import Edges
from mini3d.validate.topology import analyze_shells, face_defects
from .holes import fill_small_holes

if TYPE_CHECKING:
    import numpy as np

_NEIGHBORS = tuple(product((-1, 0, 1), repeat=3))


def _weld(points: np.ndarray, *, distance: float | None = None) -> tuple[np.ndarray, np.ndarray]:
    import numpy as np

    if not len(points):
        return points, np.empty(0, dtype=np.intp)
    xyz = points.astype(np.float64)
    xyz -= xyz.min(axis=0)
    size = np.linalg.norm(xyz.max(axis=0))
    if size == 0:
        return points[:1], np.zeros(len(points), dtype=np.intp)
    xyz /= WELD_RATIO * size if distance is None else distance
    cells: dict[tuple[int, int, int], list[int]] = {}
    coords = xyz.tolist()
    remap = np.empty(len(points), dtype=np.intp)
    keep: list[int] = []
    for i, ((x, y, z), (a, b, c)) in enumerate(zip(coords, np.floor(xyz).astype(np.int64).tolist())):
        selected = i
        for dx, dy, dz in _NEIGHBORS:
            for candidate in cells.get((a + dx, b + dy, c + dz), ()):
                u, v, w = coords[candidate]
                if candidate < selected and (x - u)**2 + (y - v)**2 + (z - w)**2 <= 1:
                    selected = candidate
        if selected == i:
            cells.setdefault((a, b, c), []).append(i)
            remap[i] = len(keep)
            keep.append(i)
        else:
            remap[i] = remap[selected]
    return points[keep], remap


def _orient(faces: np.ndarray, edges: Edges, winding: np.ndarray) -> np.ndarray:
    import numpy as np

    flips = np.zeros(len(faces), dtype=bool)
    if not len(winding):
        return flips
    starts = edges.starts[edges.counts == 2]
    a, b = edges.order[starts], edges.order[starts + 1]
    peers = np.full(faces.size, -1, dtype=np.intp)
    peers[a], peers[b] = b // 3, a // 3
    parity = np.zeros(faces.size, dtype=bool)
    conflicts = edges.starts[winding]
    parity[edges.order[conflicts]] = parity[edges.order[conflicts + 1]] = True
    label = np.full(len(faces), -1, dtype=np.int8)
    for seed in (edges.order[conflicts] // 3).tolist():
        if label[seed] >= 0:
            continue
        label[seed] = 0
        pending = deque([seed])
        members = [seed]
        orientable = True
        while pending:
            here = pending.popleft()
            for k in range(3 * here, 3 * here + 3):
                there = int(peers[k])
                if there < 0:
                    continue
                sign = int(label[here]) ^ bool(parity[k])
                if label[there] < 0:
                    label[there] = sign
                    members.append(there)
                    pending.append(there)
                elif label[there] != sign:
                    orientable = False
        if orientable:
            selected = label[members] == 1
            flips[members] = ~selected if 2 * selected.sum() > len(members) else selected
    return flips


def repair_mesh(mesh: Mesh) -> tuple[Mesh, dict]:
    """Clean and report a mesh without mutating it. E.g. ``fixed, changes = repair_mesh(create_box())``."""
    import numpy as np

    used, old_faces = np.unique(mesh.faces, return_inverse=True)
    trimmed = len(mesh.vertices) - len(used)
    points, remap = _weld(mesh.vertices[used])
    welded = Mesh(points, remap[old_faces].reshape(-1, 3))
    degenerate, duplicate = face_defects(welded)
    faces = welded.faces[~(degenerate | duplicate)]
    if len(mesh.faces) and not len(faces):
        raise ValueError('Repair found no usable triangles after cleaning. Rebuild the object or supply intact faces.')
    changes = {'before': {'vertices': len(mesh.vertices), 'faces': len(mesh.faces)},
               'vertices_welded': len(used) - len(points), 'degenerate_faces_removed': int(degenerate.sum()),
               'duplicate_faces_removed': int((duplicate & ~degenerate).sum()), 'tiny_parts_removed': 0,
               'tiny_faces_removed': 0, 'holes_filled': 0, 'faces_added': 0, 'faces_flipped': 0}
    current = Mesh(points, faces)
    edges = Edges.from_faces(faces)
    winding = edges.same_direction(faces)
    if len(faces):
        valid = np.zeros(len(faces), dtype=bool)
        shells = analyze_shells(current, edges, winding, valid)
        if len(shells.area) > 1:
            main = int(shells.area.argmax())
            span = np.linalg.norm(shells.high - shells.low, axis=1)
            tiny = (span < span[main] * TINY_SPAN) & (shells.area < shells.area[main] * TINY_AREA)
            tiny &= ~shells.overlapping(tiny, ~tiny)
            if tiny.any():
                keep = ~tiny[shells.labels]
                changes['tiny_parts_removed'], changes['tiny_faces_removed'] = int(tiny.sum()), int((~keep).sum())
                faces = faces[keep]
                current, edges = Mesh(points, faces), Edges.from_faces(faces)
                winding = edges.same_direction(faces)
                valid = np.zeros(len(faces), dtype=bool)
                shells = analyze_shells(current, edges, winding, valid)

        flipped = _orient(faces, edges, winding)
        if flipped.any():
            faces[flipped] = faces[flipped, ::-1]
            current, edges = Mesh(points, faces), Edges.from_faces(faces)
            winding = edges.same_direction(faces)
            shells = analyze_shells(current, edges, winding, valid)
        caps, changes['holes_filled'] = fill_small_holes(current, edges, shells)
        if caps:
            faces = np.vstack((faces, np.asarray(caps, dtype=np.uint32)))
            changes['faces_added'] = len(caps)
            current, edges = Mesh(points, faces), Edges.from_faces(faces)
            winding = edges.same_direction(faces)
            shells = analyze_shells(current, edges, winding, np.zeros(len(faces), dtype=bool))
        inward, _ = shells.inward()
        reverse = inward[shells.labels]
        faces[reverse] = faces[reverse, ::-1]
        changes['faces_flipped'] = int(np.count_nonzero(flipped ^ reverse[:len(flipped)]))
    used, indices = np.unique(faces, return_inverse=True)
    changes['unused_vertices_removed'] = trimmed + len(points) - len(used)
    changes['after'] = {'vertices': len(used), 'faces': len(faces)}
    changes['changed'] = any(value for value in changes.values() if type(value) is int)
    return (Mesh(points[used], indices.reshape(-1, 3)) if changes['changed'] else mesh), changes
