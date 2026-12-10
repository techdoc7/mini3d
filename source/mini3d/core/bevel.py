"""Straight all-edge bevels via clipped half-spaces on a convex mesh."""

from __future__ import annotations

from typing import TYPE_CHECKING

from mini3d import registry
from .boolean import _clean_soup, _finish, _referenced
from .bsp import Plane, Polygon, _Work, _partition, _polygons
from .mesh import Mesh

if TYPE_CHECKING:
    import numpy as np

_PLANE_TOL = 8 * 2.0**-23  # float32 angular and local-coordinate error after normalization
_AREA_TOL = 64 * 2.0**-52


def _unique_planes(planes: list[Plane]) -> tuple[list[Plane], list[int]]:
    import numpy as np

    distinct = []
    values = np.empty((len(planes), 4), dtype=np.float64)
    groups = []
    for plane in planes:
        row = (*plane.normal, plane.offset)
        hits = np.flatnonzero((np.abs(values[:len(distinct)] - row) <= _PLANE_TOL).all(axis=1))
        if len(hits):
            groups.append(int(hits[0]))
        else:
            index = len(distinct)
            distinct.append(plane)
            values[index] = row
            groups.append(index)
    return distinct, groups


def _edge_cuts(points: np.ndarray, faces: np.ndarray, planes: list[Plane], groups: list[int],
               width: float) -> list[Plane]:
    import numpy as np
    from mini3d.validate.edges import Edges

    table = Edges.from_faces(faces)
    edges = table.order[table.starts[:, None] + [0, 1]] // 3
    connected = np.asarray(groups)[edges]
    sharp = connected[:, 0] != connected[:, 1]
    keys = table.keys[sharp]
    edge_pairs = np.column_stack((keys >> 32, keys & 0xFFFFFFFF))
    candidates = []
    for pair, ids in zip(edge_pairs, connected[sharp]):
        n1, n2 = (np.asarray(planes[i].normal) for i in ids)
        bisector = n1 + n2
        magnitude = np.linalg.norm(bisector)
        if magnitude <= _PLANE_TOL:
            raise ValueError('Bevel found an edge with nearly opposite face normals. Repair the convex mesh first.')
        normal = bisector / magnitude
        sine = np.linalg.norm(n1 - n2) / 2
        offset = float(points[pair].mean(axis=0) @ normal - width * sine)
        candidates.append(Plane(tuple(normal.tolist()), offset))
    cuts, _ = _unique_planes(candidates)
    if len(cuts) > registry.MAX_BEVEL_EDGES:
        raise ValueError(f'Bevel exceeds {registry.MAX_BEVEL_EDGES} sharp-edge cuts. Use a lower-poly convex input.')
    return cuts


def _hull(vertices: np.ndarray, plane: Plane) -> Polygon:
    import numpy as np
    from mini3d.repair.mesh import _weld

    normal = np.asarray(plane.normal)
    points, _ = _weld(vertices, distance=registry.BOOLEAN_WELD)
    if len(points) < 3:
        raise ValueError('Bevel width collapses a cut. Use a smaller width.')
    axis = np.eye(3)[np.argmin(np.abs(normal))]
    u = np.cross(axis, normal)
    u /= np.linalg.norm(u)
    xy = points @ np.column_stack((u, np.cross(normal, u)))
    order = np.lexsort((xy[:, 1], xy[:, 0])).tolist()

    def half(run: list[int]) -> list[int]:
        hull: list[int] = []
        for i in run:
            while len(hull) >= 2:
                a = xy[hull[-1]] - xy[hull[-2]]
                b = xy[i] - xy[hull[-1]]
                if a[0] * b[1] - a[1] * b[0] > _AREA_TOL:
                    break
                hull.pop()
            hull.append(i)
        return hull

    ring = half(order)[:-1] + half(order[::-1])[:-1]
    if len(ring) < 3:
        raise ValueError('Bevel width collapses a cut. Use a smaller width.')
    return Polygon(tuple(map(tuple, points[ring].tolist())), plane)


def _cap(polygons: list[Polygon], plane: Plane) -> Polygon:
    import numpy as np

    vertices = np.asarray([point for polygon in polygons for point in polygon.points])
    distances = vertices @ plane.normal - plane.offset
    return _hull(vertices[np.abs(distances) <= registry.BOOLEAN_EPSILON * 2], plane)


def _measure_polygon(polygon: Polygon) -> float:
    import numpy as np

    points = np.asarray(polygon.points)
    rays = points - points[0]
    return abs(float(np.cross(rays[:-1], rays[1:]).sum(axis=0) @ polygon.plane.normal))


def _bevel(mesh: Mesh, width: float, limit: int) -> Mesh:
    import numpy as np
    from mini3d.validate import inspect_mesh

    if not len(mesh.faces) or len(mesh.faces) > registry.MAX_BEVEL_INPUT_FACES:
        raise ValueError(f'Bevel needs 1 to {registry.MAX_BEVEL_INPUT_FACES:,} input triangles. Use a simpler convex mesh.')
    original = inspect_mesh(mesh)
    if not original['watertight'] or not (original['signed_volume'] or 0) > 0:
        raise ValueError('Bevel needs a watertight mesh with outward winding. Inspect and repair the input first.')
    if original['components'] != 1:
        raise ValueError('Bevel needs a single convex shell. Separate the components first.')
    points, faces = _referenced(mesh)
    low, high = points.min(axis=0), points.max(axis=0)
    origin = low + (high - low) / 2
    scale = float(np.linalg.norm(high - low))
    if width >= scale:
        raise ValueError('Bevel width would collapse the mesh. Use a smaller width.')
    relative_width = width / scale
    if relative_width <= 2 * registry.BOOLEAN_WELD:
        raise ValueError('Bevel width is too small at mesh precision. Increase the width or rescale the part.')
    points = (points - origin) / scale
    source = _polygons(points, faces)
    planes, groups = _unique_planes([p.plane for p in source])
    for start in range(0, len(planes), 64):
        batch = planes[start:start + 64]
        normals = np.asarray([plane.normal for plane in batch])
        offsets = np.asarray([plane.offset for plane in batch])
        if (points @ normals.T - offsets > _PLANE_TOL).any():
            raise ValueError('Bevel needs a convex mesh. Bevel each convex part before joining the assembly.')
    # Merge the planar triangulations before clipping. Internal diagonals must not
    # create sliver edges or gaps when a new plane passes through their endpoints.
    grouped: list[list[tuple[float, float, float]]] = [[] for plane in planes]
    for p, group in zip(source, groups):
        grouped[group].extend(p.points)
    polygons = [_hull(np.asarray(vertices), plane) for vertices, plane in zip(grouped, planes)]
    work = _Work()
    for cut in _edge_cuts(points, faces, planes, groups, relative_width):
        removed, kept, coplanar = _partition(cut, polygons, work, clipping=False)
        if not kept:
            raise ValueError('Bevel width would collapse the mesh. Use a smaller width.')
        if not removed:
            continue
        polygons = [p for p in kept + coplanar if _measure_polygon(p) > _AREA_TOL]
        if not polygons:
            raise ValueError('Bevel width would collapse the mesh. Use a smaller width.')
        polygons.append(_cap(polygons, cut))
    present = {p.plane for p in polygons if _measure_polygon(p) > _AREA_TOL}
    if not set(planes) <= present:
        raise ValueError('Bevel width would collapse an original face. Use a smaller width.')
    try:
        vertices, triangles = _clean_soup(polygons, limit, registry.BOOLEAN_WELD)
        result = _finish(vertices * scale + origin, triangles)
    except ValueError as exc:
        raise ValueError('Bevel could not stitch its cut edges. Reduce the width or use a simpler convex mesh.') from exc
    check = inspect_mesh(result)
    if not check['watertight'] or not (check['signed_volume'] or 0) > 0:
        raise ValueError('Bevel result is not a watertight solid. Reduce the width or inspect the input edges.')
    return result


def bevel(mesh: Mesh, *, width: float = registry.BEVEL_WIDTH) -> Mesh:
    """Chamfer sharp edges of a single convex shell. E.g. ``bevel(create_box(), width=.08)``."""
    registry.check_parameters('bevel', width=width)
    return _bevel(mesh, width, registry.MAX_BEVEL_OUTPUT_FACES)
