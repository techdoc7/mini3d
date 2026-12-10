"""Deterministic quadric-error edge contraction on manifold triangle meshes."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from mini3d import registry
from .mesh import Mesh
from .modifiers import _aligned, _directions, _size_check, _surface, _verify_signs

if TYPE_CHECKING:
    import numpy as np
    from mini3d.validate.edges import Edges


def _quadrics(points: np.ndarray, faces: np.ndarray, edges: Edges) -> np.ndarray:
    import numpy as np

    a, b, c = points[faces].transpose(1, 0, 2)
    normals = np.cross(b-a, c-a)
    areas = np.linalg.norm(normals, axis=1)
    if np.any(areas == 0):
        raise ValueError('Simplify lost a face at the scale of its shell. Rescale or split the mesh.')
    normals /= areas[:, None]
    planes = np.column_stack((normals, -np.einsum('ij,ij->i', normals, a)))
    # Open-edge support planes penalize pulling an unlocked boundary across its outline.
    rim = edges.counts == 1
    u, v = _directions(edges.keys[rim])
    side = points[v] - points[u]
    side2 = np.einsum('ij,ij->i', side, side)
    boundary_normal = np.cross(side, normals[edges.order[edges.starts[rim]] // 3])
    boundary_normal /= np.sqrt(side2)[:, None]
    boundary = np.column_stack((boundary_normal, -np.einsum('ij,ij->i', boundary_normal, points[u])))
    quadrics = np.empty((len(points), 4, 4), dtype=np.float64)
    corners = faces.ravel().astype(np.intp)
    for row in range(4):
        for col in range(row, 4):
            weights = areas * planes[:, row] * planes[:, col]
            entry = np.bincount(corners, np.repeat(weights, 3), minlength=len(points))
            if len(u):
                penalty = side2 * boundary[:, row] * boundary[:, col]
                entry += np.bincount(u, penalty, minlength=len(points)) + np.bincount(v, penalty, minlength=len(points))
            quadrics[:, row, col] = quadrics[:, col, row] = entry
    return quadrics


@dataclass(slots=True)
class _Candidates:
    a: np.ndarray
    b: np.ndarray
    incident: np.ndarray
    placement: np.ndarray
    order: np.ndarray
    offsets: np.ndarray
    neighbors: np.ndarray

    def _select(self, order: np.ndarray, reduction: int) -> np.ndarray:
        """Choose low-error edges whose endpoints are not neighbors of another chosen endpoint."""
        import numpy as np

        blocked = np.zeros(len(self.offsets) - 1, dtype=bool)
        picked = []
        for index in order.tolist():
            a, b = self.a[index], self.b[index]
            if blocked[a] or blocked[b]:
                continue
            picked.append(index)
            reduction -= self.incident[index]
            if reduction <= 0:
                break
            for vertex in (a, b):
                blocked[vertex] = True
                blocked[self.neighbors[self.offsets[vertex]:self.offsets[vertex + 1]]] = True
        return np.asarray(picked, dtype=np.intp)

    def _neighbor_keys(self, vertices: np.ndarray) -> np.ndarray:
        import numpy as np

        starts = self.offsets[vertices]
        sizes = self.offsets[vertices + 1] - starts
        owner = np.repeat(np.arange(len(vertices)), sizes)
        indices = np.arange(len(owner)) + np.repeat(starts - (np.cumsum(sizes) - sizes), sizes)
        return (owner.astype(np.uint64) << 32) | self.neighbors[indices].astype(np.uint64)


def _rank(points: np.ndarray, edges: Edges, quadrics: np.ndarray, preserve_boundary: bool) -> _Candidates:
    import numpy as np
    from mini3d.validate.topology import BATCH, ROUND_OFF

    a, b = _directions(edges.keys)
    sources, dest = np.r_[a, b], np.r_[b, a]
    offsets = np.r_[0, np.cumsum(np.bincount(sources, minlength=len(points)))]
    neighbors = dest[np.argsort(sources, kind='stable')]
    rim = edges.counts == 1
    boundary = np.zeros(len(points), dtype=bool)
    boundary[a[rim]] = boundary[b[rim]] = True
    # An interior diagonal between boundary vertices is never a valid rim contraction.
    eligible = ~(boundary[a] & boundary[b])
    if not preserve_boundary:
        eligible |= rim
    ids = np.flatnonzero(eligible)
    cost, length2 = np.empty(len(a)), np.empty(len(a))
    placement = np.empty((len(a), 3))
    for start in range(0, len(ids), BATCH):
        ix = ids[start:start+BATCH]
        lo, hi = a[ix], b[ix]
        q = quadrics[lo] + quadrics[hi]
        origin = np.column_stack((points[lo], np.ones(len(ix))))
        delta = points[hi] - points[lo]
        length2[ix] = np.einsum('ij,ij->i', delta, delta)
        gradient = np.einsum('nij,nj->ni', q[:, :, :3], delta)
        curvature = np.einsum('ij,ij->i', delta, gradient[:, :3])
        slope = np.einsum('ij,ij->i', origin, gradient)
        trace = np.trace(q[:, :3, :3], axis1=1, axis2=2)
        # Minimize the accumulated plane error along the edge itself. On a flat
        # patch every point on an edge can tie; use the midpoint and then shortest edge.
        t = np.divide(-slope, curvature, out=np.full(len(ix), .5), where=curvature > ROUND_OFF * trace * length2[ix])
        t = np.clip(t, 0, 1)
        t[boundary[lo] & ~boundary[hi]] = 0
        t[boundary[hi] & ~boundary[lo]] = 1
        origin[:, :3] += t[:, None] * delta
        origin[t == 1, :3] = points[hi[t == 1]]
        # A local full-rank minimizer avoids inscribing curved surfaces. Singular
        # planes/creases and boundary edges keep their constrained edge solution.
        matrix = q[:, :3, :3]
        stable = (np.linalg.det(matrix) > ROUND_OFF * trace**3) & ~(boundary[lo] | boundary[hi])
        chosen = np.flatnonzero(stable)
        if len(chosen):
            optimum = np.linalg.solve(matrix[chosen], -q[chosen, :3, 3:4])[:, :, 0]
            from_middle = optimum - (points[lo[chosen]] + .5 * delta[chosen])
            nearby = np.einsum('ij,ij->i', from_middle, from_middle) <= .75**2 * length2[ix[chosen]]
            origin[chosen[nearby], :3] = optimum[nearby]
        placement[ix] = origin[:, :3]
        errors = np.einsum('ni,nij,nj->n', origin, q, origin)
        cost[ix] = np.where(errors > ROUND_OFF * trace, errors, 0.)
    order = ids[np.lexsort((ids, length2[ids], cost[ids]))]
    return _Candidates(a, b, edges.counts, placement, order, offsets, neighbors)


def _legal(edges: _Candidates, picked: np.ndarray, positions: np.ndarray, faces: np.ndarray,
           proposed: np.ndarray) -> np.ndarray:
    import numpy as np

    a, b = edges.a[picked], edges.b[picked]
    common = np.intersect1d(edges._neighbor_keys(a), edges._neighbor_keys(b), assume_unique=True)
    shared = np.bincount((common >> 32).astype(np.intp), minlength=len(picked))
    valid = shared == edges.incident[picked]  # vertex part of the edge link condition

    owner = np.full(len(positions), -1, dtype=np.intp)
    owner[a] = owner[b] = np.arange(len(picked))
    regions = owner[faces]
    surviving = (regions >= 0).sum(axis=1) == 1
    patch = faces[surviving]
    regions = regions[surviving]
    slot = regions.argmax(axis=1)
    row = np.arange(len(patch))
    group = regions[row, slot]
    valid &= np.bincount(group, minlength=len(picked)) > 0  # do not erase a component's last triangle
    u, v = patch[row, (slot + 1) % 3], patch[row, (slot + 2) % 3]
    # Two surviving faces with the same opposite edge would become duplicates
    # (in particular, the common-neighbor count alone cannot protect a tetrahedron).
    edge = (np.minimum(u, v).astype(np.uint64) << 32) | np.maximum(u, v)
    order = np.lexsort((edge, group))
    left, right = order[:-1], order[1:]
    duplicate = (group[left] == group[right]) & (edge[left] == edge[right])
    valid[group[left[duplicate]]] = False

    other = positions[v] - positions[u]
    start = positions[patch[row, slot]] - positions[u]
    finish = proposed[group] - positions[u]
    old_normal, normal = np.cross(other, start), np.cross(other, finish)
    valid[group[~_aligned(old_normal, normal, other, finish)]] = False
    return valid


def simplify(mesh: Mesh, *, target_faces: int | None = None, ratio: float | None = None,
             preserve_boundary: bool = registry.PIN_BOUNDARY) -> Mesh:
    """Meet a triangle budget with checked edge collapses. E.g. ``simplify(mesh, target_faces=500)``."""
    import numpy as np
    from mini3d.validate.edges import Edges

    registry.check_parameters('simplify', target_faces=target_faces, ratio=ratio, preserve_boundary=preserve_boundary)
    goal = registry.simplification_goal(len(mesh.faces), target_faces, ratio)
    if goal >= len(mesh.faces):
        return mesh
    _size_check(len(mesh.vertices), len(mesh.faces), 'Simplification')
    table, shells = _surface(mesh, 'Simplification')
    if goal < np.where(shells.closed, 4, 1).sum():
        raise ValueError(f'Simplify target {goal} would erase a component. Increase target_faces or ratio.')
    used, inverse = np.unique(mesh.faces, return_inverse=True)
    if len(used) == len(mesh.vertices):
        faces = mesh.faces
        points = mesh.vertices.astype(np.float64)
    else:
        faces = inverse.reshape(-1, 3).astype(np.uint32)
        points = mesh.vertices[used].astype(np.float64)
        table = Edges.from_faces(faces)
    del inverse, used
    if preserve_boundary and (table.counts == 1).any():
        rim = np.unique(np.concatenate(_directions(table.keys[table.counts == 1])))
        # With the rim fixed, each collapse consumes one interior vertex and two faces.
        lower_bound = len(faces) - 2 * (len(points) - len(rim))
        if goal < lower_bound:
            raise ValueError(f'Simplify target {goal} is below the pinned boundary minimum of {lower_bound}. '
                             'Raise target_faces or set preserve_boundary=false.')
    labels = shells.labels
    component = np.empty(len(points), dtype=np.intp)
    component[faces.ravel()] = np.repeat(labels, 3)
    centers = shells.low + (shells.high - shells.low) / 2
    scale = (shells.high - shells.low).max(axis=1)
    unit = (points - centers[component]) / scale[component, None]
    quadrics = _quadrics(unit, faces, table)
    visits = 0
    while len(faces) > goal:
        candidates = _rank(unit, table, quadrics, preserve_boundary)
        order = candidates.order
        while len(order):
            visits += len(faces)
            if visits > registry.MAX_COLLAPSE_VISITS:
                raise ValueError('Simplify reached its work limit. Choose a higher target_faces or reduce in stages.')
            picked = candidates._select(order, len(faces) - goal)
            a, b = candidates.a[picked], candidates.b[picked]
            placement = candidates.placement[picked]
            proposal = points[a] + (placement - unit[a]) * scale[component[a], None]
            at_b = (placement == unit[b]).all(axis=1)
            proposal[at_b] = points[b[at_b]]
            # Check the point that can actually be stored; a float64-only check
            # could approve an edge that vanishes at a large world-space offset.
            with np.errstate(over='ignore', invalid='ignore'):
                quantized = proposal.astype(np.float32)
            outside = ~np.isfinite(quantized).all(axis=1)
            if outside.any():
                quantized[outside] = points[a[outside]]
            proposal = quantized.astype(np.float64)
            safe = _legal(candidates, picked, points, faces, proposal)
            if safe.any():
                a, b = a[safe], b[safe]
                points[a] = proposal[safe]
                unit[a] = (points[a] - centers[component[a]]) / scale[component[a], None]
                quadrics[a] += quadrics[b]
                remap = np.arange(len(points), dtype=np.uint32)
                remap[b] = a
                faces = remap[faces]
                keep = (faces[:, 0] != faces[:, 1]) & (faces[:, 1] != faces[:, 2]) & (faces[:, 0] != faces[:, 2])
                faces, labels = faces[keep], labels[keep]
                break
            # These local contractions failed. Try their neighbors before declaring the target impossible.
            rejected = np.zeros(len(candidates.a), dtype=bool)
            rejected[picked] = True
            order = order[~rejected[order]]
        else:
            raise ValueError(f'Cannot reach simplify target {goal} safely ({len(faces)} faces remain). '
                             'Choose a higher target_faces or allow boundary collapses on open meshes.')
        if len(faces) > goal:
            table = Edges.from_faces(faces)
    used, inverse = np.unique(faces, return_inverse=True)
    result = Mesh(points[used], inverse.reshape(-1, 3))
    _surface(result, 'Simplification result')
    _verify_signs(result, labels, shells, 'Simplification')
    return result
