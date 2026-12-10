"""Measurements and structured, located diagnostic findings for a single mesh."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from mini3d.core import Mesh
from .edges import Edges
from .topology import ROUND_OFF, analyze_shells, face_defects, planar_open_shells

if TYPE_CHECKING:
    import numpy as np

_LOCATIONS = 4


def _surface(mesh: Mesh, *, coincident: bool = False) -> tuple[Edges, np.ndarray, np.ndarray, np.ndarray]:
    edges = Edges.from_faces(mesh.faces)
    degenerate, duplicate = face_defects(mesh, coincident=coincident)
    return edges, degenerate, duplicate, edges.same_direction(mesh.faces)


def basic_checks(mesh: Mesh) -> dict[str, int]:
    """Count common face and edge defects after a geometry edit. E.g. ``basic_checks(create_box())``."""
    import numpy as np

    edges, degenerate, duplicate, winding = _surface(mesh)
    return {'boundary_edges': int(np.count_nonzero(edges.counts == 1)),
            'non_manifold_edges': int(np.count_nonzero(edges.counts > 2)),
            'degenerate_faces': int(degenerate.sum()), 'duplicate_faces': int(duplicate.sum()),
            'inconsistent_winding': len(winding), 'empty_mesh': int(not len(mesh.faces))}


def inspect_mesh(mesh: Mesh, level: str = 'summary') -> dict:
    """Inspect one in-memory mesh. E.g. ``inspect_mesh(create_box(), 'full')['volume'] == 1``."""
    if level not in ('summary', 'full'):
        raise ValueError('Invalid inspection level. Use summary or full.')
    return _measure(mesh, full=level == 'full')


def preview_report(mesh: Mesh, crossings: bool) -> dict:
    """Inspect source geometry for a render. E.g. ``preview_report(create_box(), True)``."""
    return _measure(mesh, full=False, preview=crossings)


def _measure(mesh: Mesh, *, full: bool, preview: bool = False) -> dict:
    import numpy as np

    edges, degenerate, duplicate, winding = _surface(mesh, coincident=True)
    shells = analyze_shells(mesh, edges, winding, degenerate | duplicate)
    points, faces = mesh.vertices, mesh.faces
    issues: list[dict] = []

    def add(code: str, ids: np.ndarray, locations: np.ndarray) -> None:
        if len(ids):
            issues.append({'code': code, 'count': len(ids), 'locations': locations.tolist()})

    for code, ids in (('boundary_edges', np.flatnonzero(edges.counts == 1)),
                      ('non_manifold_edges', np.flatnonzero(edges.counts > 2)), ('inconsistent_winding', winding)):
        keys = edges.keys[ids[:_LOCATIONS]]
        ends = np.column_stack((keys >> 32, keys & 0xFFFFFFFF))
        add(code, ids, points[ends].mean(axis=1, dtype=np.float64))
        if len(ids):
            issues[-1]['edges'] = ends.tolist()
            if code == 'inconsistent_winding':
                starts = edges.starts[ids[:_LOCATIONS]]
                issues[-1]['faces'] = np.unique(edges.order[starts[:, None] + [0, 1]] // 3).tolist()
    for code, mask in (('degenerate_faces', degenerate), ('duplicate_faces', duplicate)):
        ids = np.flatnonzero(mask)
        add(code, ids, points[faces[ids[:_LOCATIONS]]].mean(axis=1, dtype=np.float64))
        if len(ids):
            issues[-1]['faces'] = ids[:_LOCATIONS].tolist()
    ids = np.flatnonzero(shells.non_manifold_vertices)
    add('non_manifold_vertices', ids, points[ids[:_LOCATIONS]])
    if not len(faces):
        issues.append({'code': 'empty_mesh', 'count': 1, 'locations': []})

    centers = (shells.low + shells.high) / 2
    if len(shells.area) > 1:
        others = np.flatnonzero(np.arange(len(shells.area)) != shells.area.argmax())
        add('disconnected_parts', others, centers[others[:_LOCATIONS]])
    inward, ambiguous = shells.inward()
    for code, mask in (('inward_shells', inward), ('ambiguous_shell_orientation', ambiguous)):
        ids = np.flatnonzero(mask)
        add(code, ids, centers[ids[:_LOCATIONS]])
        if len(ids):
            issues[-1]['faces'] = shells.first_faces[ids[:_LOCATIONS]].tolist()

    closed = bool(len(faces) and shells.closed.all())
    reliable = closed and not shells.inconsistent.any()
    checks = {}
    if full:
        span = np.linalg.norm(shells.high - shells.low, axis=1)
        zero_volume = shells.closed & ~shells.inconsistent & (np.abs(shells.signed_volume) <= ROUND_OFF * shells.area * span)
        ids = np.flatnonzero(planar_open_shells(mesh, shells) | zero_volume)
        add('zero_thickness', ids, centers[ids[:_LOCATIONS]])
        reliable = reliable and not zero_volume.any()
    if full or preview:
        from .spatial import spatial_checks

        checks, found = spatial_checks(mesh, ~(degenerate | duplicate), shells, preview=preview)
        issues.extend(found)
        reliable = reliable and not any(x['code'] == 'self_intersections' for x in found)

    signed = math.fsum(shells.signed_volume) if reliable else None
    bounds = mesh.bounds()
    return {'bbox': [list(bounds[0]), list(bounds[1])] if bounds else None, 'vertices': len(points),
            'faces': len(faces), 'surface_area': math.fsum(shells.area), 'signed_volume': signed,
            'volume': abs(signed) if signed is not None else None, 'watertight': closed,
            'components': len(shells.area), 'issues': issues, 'checks': checks}
