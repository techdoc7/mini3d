"""Shared surface checks, Loop subdivision and synchronous one-ring smoothing."""

from __future__ import annotations

from typing import TYPE_CHECKING

from mini3d import registry
from .mesh import Mesh

if TYPE_CHECKING:
    import numpy as np
    from mini3d.validate.edges import Edges
    from mini3d.validate.topology import Shells


def _size_check(vertices: int, faces: int, operation: str) -> None:
    if max(vertices, faces) > registry.MAX_MODIFIER_ELEMENTS:
        raise ValueError(f'{operation} exceeds {registry.MAX_MODIFIER_ELEMENTS:,} vertices or triangles. '
                         'Use fewer levels, reduce source tessellation, or split the mesh.')


def _surface(mesh: Mesh, operation: str) -> tuple[Edges, Shells]:
    from mini3d.validate.edges import Edges
    from mini3d.validate.topology import analyze_shells, face_defects

    invalid, duplicates = face_defects(mesh, coincident=True)
    edges = Edges.from_faces(mesh.faces)
    winding = edges.same_direction(mesh.faces)
    if invalid.any() or duplicates.any() or len(winding) or (edges.counts > 2).any():
        raise ValueError(f'{operation} needs consistently wound manifold triangles. Run inspect and repair first.')
    shells = analyze_shells(mesh, edges, winding, invalid)
    if shells.non_manifold_vertices.any():
        raise ValueError(f'{operation} found a pinched vertex fan. Separate the touching parts or repair the mesh.')
    return edges, shells


def _directions(keys: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    import numpy as np

    return (keys >> 32).astype(np.intp), (keys & 0xFFFFFFFF).astype(np.intp)


def _degree(count: int, a: np.ndarray, b: np.ndarray) -> np.ndarray:
    import numpy as np

    return np.bincount(a, minlength=count) + np.bincount(b, minlength=count)


def _neighbor_offset(points: np.ndarray, a: np.ndarray, b: np.ndarray, degree: np.ndarray) -> np.ndarray:
    """Mean neighbor displacement, using differences before summing for translation stability."""
    import numpy as np

    result = np.empty_like(points)
    denominator = np.maximum(degree, 1)
    for k, values in enumerate(points.T):
        delta = values[b] - values[a]
        add = np.bincount(a, weights=delta, minlength=len(points))
        subtract = np.bincount(b, weights=delta, minlength=len(points))
        result[:, k] = (add - subtract) / denominator
    return result


def _aligned(old: np.ndarray, normal: np.ndarray, u: np.ndarray, v: np.ndarray) -> np.ndarray:
    """Reject a new zero-area or reversed face relative to its local edge and normal scales."""
    import numpy as np
    from mini3d.validate.topology import ROUND_OFF

    longest2 = np.maximum.reduce([np.einsum('...i,...i->...', e, e) for e in (u, v, u-v)])
    area = np.linalg.norm(normal, axis=-1)
    dot = np.einsum('...i,...i->...', old, normal)
    return (area > ROUND_OFF * longest2) & (dot > ROUND_OFF * np.linalg.norm(old, axis=-1) * area)


def _verify_signs(mesh: Mesh, labels: np.ndarray, source: Shells, operation: str) -> None:
    """Preserve signed volume orientation independently for each closed shell (including cavities)."""
    import numpy as np
    from mini3d.validate.topology import ROUND_OFF

    if not source.closed.any():
        return
    first = np.full(len(source.area), len(labels), dtype=np.intp)
    np.minimum.at(first, labels, np.arange(len(labels)))
    if (first == len(labels)).any():
        raise ValueError(f'{operation} would erase a component. Request a smaller edit.')
    anchor = mesh.vertices[mesh.faces[first, 0]].astype(np.float64)
    signed, magnitude = np.zeros(len(first)), np.zeros(len(first))
    start = 0
    for a, b, c in mesh._triangles():
        ids = labels[start:start + len(a)]
        start += len(a)
        terms = np.einsum('ij,ij->i', a - anchor[ids], np.cross(b-a, c-a))
        signed += np.bincount(ids, terms, minlength=len(first))
        magnitude += np.bincount(ids, np.abs(terms), minlength=len(first))
    if (source.closed & ((np.sign(signed) != np.sign(source.signed_volume)) | (np.abs(signed) <= ROUND_OFF * magnitude))).any():
        raise ValueError(f'{operation} would collapse or invert a closed shell. Reduce the edit or repair the input.')


def _loop_level(mesh: Mesh, edges: Edges) -> Mesh:
    import numpy as np
    from mini3d.validate.topology import BATCH

    points, faces = mesh.vertices.astype(np.float64), mesh.faces
    count = len(points)
    _size_check(count + len(edges.keys), 4 * len(faces), 'Subdivision')
    a, b = _directions(edges.keys)
    degree = _degree(count, a, b)
    weight = 5/8 - (3/8 + np.cos(2*np.pi / np.maximum(degree, 1)) / 4)**2
    even = points + weight[:, None] * _neighbor_offset(points, a, b, degree)
    boundary = edges.counts == 1
    if boundary.any():
        ba, bb = a[boundary], b[boundary]
        rim_degree = _degree(count, ba, bb)
        rim = rim_degree != 0
        even[rim] = points[rim] + .25 * _neighbor_offset(points, ba, bb, rim_degree)[rim]

    odd = points[a] + .5 * (points[b] - points[a])
    inside = ~boundary
    starts = edges.starts[inside]
    corners = np.column_stack((edges.order[starts], edges.order[starts + 1]))
    opposite = faces.ravel()[corners - corners % 3 + (corners + 2) % 3]
    middle = odd[inside]
    odd[inside] += ((points[opposite[:, 0]] - middle) + (points[opposite[:, 1]] - middle)) / 8

    midpoint = np.empty(faces.size, dtype=np.uint32)
    midpoint[edges.order] = np.repeat(np.arange(len(a), dtype=np.uint32) + count, edges.counts)
    ab, bc, ca = midpoint.reshape(-1, 3).T
    x, y, z = faces.T
    children = np.stack((x, ab, ca, y, bc, ab, z, ca, bc, ab, bc, ca), axis=1).reshape(-1, 3)
    result = Mesh(np.vstack((even, odd)), children)
    for start in range(0, len(faces), BATCH // 4):
        stop = min(start + BATCH // 4, len(faces))
        p, q, r = points[faces[start:stop]].transpose(1, 0, 2)
        parent_normal = np.cross(q-p, r-p)[:, None, :]
        block = result.vertices[children[4*start:4*stop]].astype(np.float64).reshape(-1, 4, 3, 3)
        u, v = block[:, :, 1] - block[:, :, 0], block[:, :, 2] - block[:, :, 0]
        if not _aligned(parent_normal, np.cross(u, v), u, v).all():
            raise ValueError('Subdivision would collapse or reverse a child face. Improve the source triangle shapes or split the crease.')
    return result


def subdivide(mesh: Mesh, *, levels: int = registry.SUBDIVIDE_LEVELS) -> Mesh:
    """Refine a manifold triangle mesh using Loop weights. E.g. ``subdivide(create_box(), levels=2)``."""
    import numpy as np
    from mini3d.validate.edges import Edges

    registry.check_parameters('subdivide', levels=levels)
    if not levels or not len(mesh.faces):
        return mesh
    growth = 4**levels
    _size_check(len(mesh.vertices), len(mesh.faces)*growth, 'Subdivision')
    edges, shells = _surface(mesh, 'Subdivision')
    result = mesh
    for i in range(levels):
        if i:
            edges = Edges.from_faces(result.faces)
        result = _loop_level(result, edges)
    _verify_signs(result, np.repeat(shells.labels, growth), shells, 'Subdivision')
    return result


def _check_motion(points: np.ndarray, moved: np.ndarray, faces: np.ndarray) -> None:
    import numpy as np
    from mini3d.validate.topology import BATCH, ROUND_OFF

    for first in range(0, len(faces), BATCH):
        tri = faces[first:first + BATCH]
        a, b, c = points[tri].transpose(1, 0, 2)
        x, y, z = moved[tri].transpose(1, 0, 2)
        u, v = b-a, c-a
        n = np.cross(u, v)
        new_u, new_v = y-x, z-x
        # Projected signed area over a linear move is quadratic. Check its interior
        # minimum as well as its endpoint (even a face that turns inside-out twice is invalid).
        quadratic = np.einsum('ij,ij->i', n, np.cross(new_u-u, new_v-v))
        initial = np.einsum('ij,ij->i', n, n)
        normal = np.cross(new_u, new_v)
        final = np.einsum('ij,ij->i', n, normal)
        linear = final - initial - quadratic
        minimum = np.minimum(initial, final)
        has_min = (quadratic > 0) & (linear < 0) & (-linear < 2*quadratic)
        minimum[has_min] = initial[has_min] + .25 * linear[has_min] * (-linear[has_min] / quadratic[has_min])
        if (minimum <= ROUND_OFF * initial).any() or not _aligned(n, normal, new_u, new_v).all():
            raise ValueError('Smoothing would collapse or flip a face. Reduce strength or iterations.')


def smooth(mesh: Mesh, *, method: str = registry.SMOOTH_METHODS[0], iterations: int = registry.SMOOTH_ITERATIONS,
           strength: float = registry.SMOOTH_STRENGTH, preserve_boundary: bool = registry.PIN_BOUNDARY) -> Mesh:
    """Smooth from simultaneous one-ring samples. E.g. ``smooth(mesh, method='taubin', iterations=3)``."""
    import numpy as np

    registry.check_parameters('smooth', method=method, iterations=iterations, strength=strength, preserve_boundary=preserve_boundary)
    if not len(mesh.faces):
        return mesh
    _size_check(len(mesh.vertices), len(mesh.faces), 'Smoothing')
    edges, shells = _surface(mesh, 'Smoothing')
    points = mesh.vertices.astype(np.float64)
    a, b = _directions(edges.keys)
    degree = _degree(len(points), a, b)
    ba, bb = a[edges.counts == 1], b[edges.counts == 1]
    rim_degree = _degree(len(points), ba, bb)
    rim = rim_degree > 0
    weights = (strength, -strength / (1 - registry.TAUBIN_PASS_BAND * strength)) if method == 'taubin' else (strength,)
    for _ in range(iterations):
        for weight in weights:
            delta = _neighbor_offset(points, a, b, degree)
            if len(ba):
                delta[rim] = 0 if preserve_boundary else _neighbor_offset(points, ba, bb, rim_degree)[rim]
            moved = points + weight * delta
            _check_motion(points, moved, mesh.faces)
            points = moved
    result = Mesh(points, mesh.faces)
    _check_motion(points, result.vertices.astype(np.float64), mesh.faces)
    _verify_signs(result, shells.labels, shells, 'Smoothing')
    return result
