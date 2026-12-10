"""Validated solid booleans, with a built-in BSP and a lazy native accelerator."""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from functools import lru_cache
from pathlib import Path
from types import ModuleType
from typing import TYPE_CHECKING

from mini3d import registry
from .mesh import Mesh

if TYPE_CHECKING:
    import numpy as np
    from .bsp import Polygon, Vec

_RESULT_HINT = 'Adjust the cutter to overlap cleanly, reduce tessellation, or try manifold3d from mini3d[fast].'


class _BadTopology(ValueError):
    pass


def _accelerator_path() -> Path | None:
    import site
    import sys
    from importlib.machinery import EXTENSION_SUFFIXES
    from importlib.metadata import distributions
    from sysconfig import get_path

    # Native extensions must come from a Python installation, never the workspace,
    # PYTHONPATH, or a module with the same name as this optional distribution.
    installed = [get_path('platlib'), get_path('purelib'), *site.getsitepackages()]
    if site.ENABLE_USER_SITE:
        installed.append(site.getusersitepackages())
    active = {Path(path).resolve() for path in sys.path if path}
    roots = list(dict.fromkeys(Path(path).resolve() for path in installed if path and Path(path).resolve() in active))
    module_names = {'manifold3d' + suffix for suffix in EXTENSION_SUFFIXES}
    for dist in distributions(name='manifold3d', path=list(map(str, roots))):
        for entry in dist.files or ():
            if len(entry.parts) != 1 or entry.name not in module_names:
                continue
            path = dist.locate_file(entry).resolve()
            if path.parent in roots and path.is_file():
                return path
    return None


def resolve_backend(requested: str) -> str:
    """Choose the backend before logging an edit. E.g. ``resolve_backend('builtin') == 'builtin'``."""
    if requested == 'builtin':
        return requested
    if _accelerator_path() is not None:
        return 'manifold3d'
    if requested == 'auto':
        return 'builtin'
    raise ValueError('The manifold3d backend is unavailable. Install mini3d[fast] or set backend="builtin".')


@lru_cache(maxsize=1)
def _load_accelerator(path: Path) -> ModuleType:
    import sys
    from importlib.util import module_from_spec, spec_from_file_location

    existing = sys.modules.get('manifold3d')
    if existing is not None and getattr(existing, '__file__', None) == str(path):
        return existing
    spec = spec_from_file_location('manifold3d', str(path))
    if spec is None or spec.loader is None:
        raise ValueError('Cannot load manifold3d. Reinstall mini3d[fast] or use backend="builtin".')
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    sys.modules['manifold3d'] = module
    return module


def _fast(a: np.ndarray, fa: np.ndarray, b: np.ndarray, fb: np.ndarray, mode: str,
          extension: Path | None, limit: int) -> tuple[np.ndarray, np.ndarray]:
    import numpy as np

    path = extension if extension is not None else _accelerator_path()
    if path is None:
        raise ValueError('Install mini3d[fast] or use backend="builtin".')
    try:
        lib = _load_accelerator(path)
        double = hasattr(lib, 'Mesh64') and hasattr(lib.Manifold, 'to_mesh64')
        mesh_type = lib.Mesh64 if double else lib.Mesh
        float_type = np.float64 if double else np.float32
        index_type = np.uint64 if double else np.uint32
        left = lib.Manifold(mesh_type(a.astype(float_type), fa.astype(index_type)))
        right = lib.Manifold(mesh_type(b.astype(float_type), fb.astype(index_type)))
        for name, solid in [('target', left), ('other', right)]:
            if solid.status() != lib.Error.NoError:
                raise ValueError(f'manifold3d rejected the {name} operand ({solid.status()}). Inspect and repair it before retrying.')
        if mode == 'union':
            result = left + right
        elif mode == 'subtract':
            result = left - right
        else:
            result = left ^ right
        if result.status() != lib.Error.NoError:
            raise ValueError(f'manifold3d rejected the result ({result.status()}). {_RESULT_HINT}')
        if result.num_tri() > limit:
            raise ValueError('manifold3d result exceeds the output face cap. Reduce tessellation or split the model.')
        data = result.to_mesh64() if double else result.to_mesh()
        return data.vert_properties[:, :3], data.tri_verts
    except (RuntimeError, ImportError, OSError, TypeError) as exc:
        raise ValueError(f'manifold3d failed: {exc}. Try backend="builtin" on smaller operands.') from exc


def _clean_soup(polygons: list[Polygon], limit: int, eps: float) -> tuple[np.ndarray, np.ndarray]:
    import numpy as np

    from mini3d.repair.mesh import _weld

    if not polygons:
        return np.empty((0, 3)), np.empty((0, 3), dtype=np.uint32)
    points, mapping = _weld(np.asarray([p for poly in polygons for p in poly.points]), distance=eps)
    # A cut triangle can meet a longer edge of another polygon. Insert every welded
    # vertex on each edge before triangulating so the boundary has no T-junctions.
    order = [np.argsort(points[:, i], kind='stable') for i in range(3)]
    sorted_coords = [points[order[i], i].tolist() for i in range(3)]
    edges: dict[tuple[int, int], list[int]] = {}
    checked = 0
    inserted = 0

    def seam(a: int, b: int) -> list[int]:
        nonlocal checked, inserted
        lo, hi = min(a, b), max(a, b)
        key = (lo, hi)
        if key not in edges:
            start, end = points[lo], points[hi]
            edge = end - start
            axis = int(np.argmax(np.abs(edge)))
            coords = sorted_coords[axis]
            p, q = sorted((start[axis], end[axis]))
            low, high = bisect_left(coords, p - eps), bisect_right(coords, q + eps)
            checked += high - low
            if checked > registry.BSP_STITCH_TESTS:
                raise ValueError('Built-in boolean reached its seam candidate limit. Reduce tessellation or use manifold3d.')
            ids = order[axis][low:high]
            length = np.linalg.norm(edge)
            if length <= eps:
                edges[key] = []
            else:
                unit = edge / length
                delta = points[ids] - start
                along = np.einsum('ij,j->i', delta, unit)
                inside = (along > eps / 2) & (along < length - eps / 2)
                distance = np.linalg.norm(delta - along[:, None] * unit, axis=1)
                selected = np.flatnonzero(inside & (distance <= eps))
                inserted += len(selected)
                if inserted > 2 * limit:
                    raise ValueError('Built-in boolean has too many seam splits. Reduce tessellation or use manifold3d.')
                sequence = selected[np.lexsort((ids[selected], along[selected]))]
                edges[key] = ids[sequence].tolist()
        inner = edges[key]
        return inner if a == lo else inner[::-1]

    faces: list[tuple[int, int, int]] = []
    centers = []
    base = 0
    for polygon in polygons:
        end = base + len(polygon.points)
        loop = list(dict.fromkeys(mapping[base:end].tolist()))
        base = end
        if len(loop) < 3:
            continue
        ring = []
        for a, b in zip(loop, loop[1:] + loop[:1]):
            ring.append(a)
            ring.extend(seam(a, b))
        ring = list(dict.fromkeys(ring))
        if len(ring) == 3:
            faces.append(tuple(ring))
        else:
            # Most convex polygons can use a fan from one existing vertex. A center
            # fan is needed only when every such fan would erase a collinear seam.
            fan = _boundary_fan(points, ring, polygon.plane.normal, eps)
            added = len(ring) if fan is None else len(fan)
            if len(faces) + added > limit:
                raise ValueError('Built-in boolean seam repair exceeds the output face cap. Use simpler operands or manifold3d.')
            if fan is None:
                center = len(points) + len(centers)
                centers.append(points[ring].mean(axis=0))
                faces.extend((center, a, b) for a, b in zip(ring, ring[1:] + ring[:1]))
            else:
                faces.extend(fan)
        if len(faces) > limit:
            raise ValueError('Built-in boolean exceeds the output face cap. Use simpler operands or manifold3d.')
    return np.vstack((points, centers)) if centers else points, np.asarray(faces, dtype=np.uint32).reshape(-1, 3)


def _boundary_fan(points: np.ndarray, ring: list[int], normal: Vec, eps: float) -> list[tuple[int, int, int]] | None:
    import numpy as np

    n = len(ring)
    if n > 32:
        return None
    positions = np.arange(n)
    vertices = points[ring]
    rotated = vertices[(positions[:, None] + positions) % n]
    u, v = rotated[:, 1:-1] - rotated[:, :1], rotated[:, 2:] - rotated[:, :1]
    orientation = np.einsum('...i,i->...', np.cross(u, v), normal)
    minimum = eps * np.ptp(vertices, axis=0).max()
    viable = np.flatnonzero((orientation > minimum).all(axis=1))
    if not len(viable):
        return None
    pivot = int(viable[0])
    cycle = ring[pivot:] + ring[:pivot]
    return [(cycle[0], a, b) for a, b in zip(cycle[1:-1], cycle[2:])]


def _finish(points: np.ndarray, faces: np.ndarray) -> Mesh:
    import numpy as np

    from mini3d.validate.topology import face_defects

    if not len(faces):
        return Mesh([], [])
    with np.errstate(over='ignore', invalid='ignore'):
        vertices = points.astype(np.float32)
    if not np.isfinite(vertices).all():
        raise ValueError('Boolean result exceeds float32 range. Rescale the operands.')
    # Keep original visit order while welding exact coincidences after float32 rounding.
    _, original, inverse = np.unique(vertices, axis=0, return_index=True, return_inverse=True)
    sequence = np.argsort(original, kind='stable')
    convert = np.empty(len(sequence), dtype=np.uint32)
    convert[sequence] = np.arange(len(sequence), dtype=np.uint32)
    mesh = Mesh(vertices[original[sequence]], convert[inverse][faces])
    degenerate, duplicate = face_defects(mesh)
    kept = mesh.faces[~(degenerate | duplicate)]
    used, mapped = np.unique(kept, return_inverse=True)
    return Mesh(mesh.vertices[used], mapped.reshape(-1, 3))


def _solid(mesh: Mesh, label: str) -> None:
    from mini3d.validate import inspect_mesh

    result = inspect_mesh(mesh)
    if not result['watertight']:
        issues = ', '.join(issue['code'] for issue in result['issues'][:3])
        hint = _RESULT_HINT if label == 'result' else 'Run repair on that operand and inspect it before retrying.'
        raise _BadTopology(f'Boolean {label} must be watertight ({issues}). {hint}')
    signed = result['signed_volume']
    if signed is None or signed <= 0 or any(i['code'] == 'inward_shells' for i in result['issues']):
        hint = _RESULT_HINT if label == 'result' else 'Run repair to correct normals before retrying.'
        raise ValueError(f'Boolean {label} has inconsistent or inward winding, or no positive solid volume. {hint}')


def _referenced(mesh: Mesh) -> tuple[np.ndarray, np.ndarray]:
    import numpy as np

    used, faces = np.unique(mesh.faces, return_inverse=True)
    return mesh.vertices[used].astype(np.float64), faces.reshape(-1, 3).astype(np.uint32)


def _world_result(points: np.ndarray, faces: np.ndarray, center: np.ndarray, scale: float, mode: str,
                  anchors: np.ndarray) -> Mesh:
    import numpy as np

    world = points * scale + center
    # Undo normalization without leaving machine-roundoff crumbs on known extrema
    # such as an original z=0 floor. This is much tighter than the CSG tolerance.
    margin = 16 * np.finfo(np.float64).eps * scale
    for axis, values in enumerate(world.T):
        targets = np.sort(anchors[:, axis])
        index = np.searchsorted(targets, values)
        lower, upper = targets[np.maximum(index - 1, 0)], targets[np.minimum(index, len(targets) - 1)]
        nearest = np.where(np.abs(values - lower) <= np.abs(values - upper), lower, upper)
        close = np.abs(values - nearest) <= margin
        world[close, axis] = nearest[close]
    result = _finish(world, faces)
    if len(faces) and not len(result.faces):
        raise ValueError(f'Boolean result collapsed at float32 precision. {_RESULT_HINT}')
    if not len(result.faces) and mode == 'union':
        raise ValueError(f'Boolean union unexpectedly produced an empty mesh. {_RESULT_HINT}')
    if len(result.faces):
        _solid(result, 'result')
    return result


def _combine(a: Mesh, b: Mesh, mode: str, backend: str, extension: Path | None = None,
             limit: int | None = None) -> Mesh:
    import numpy as np

    input_cap = registry.FAST_INPUT_FACES if backend == 'manifold3d' else registry.BUILTIN_INPUT_FACES
    output_cap = registry.FAST_OUTPUT_FACES if backend == 'manifold3d' else registry.BUILTIN_OUTPUT_FACES
    if limit is not None:
        output_cap = min(limit, output_cap)
    if len(a.faces) + len(b.faces) > input_cap:
        raise ValueError(f'Boolean operands exceed the {backend} input limit of {input_cap:,} triangles. '
                         'Lower tessellation, split the model, or use mini3d[fast] for larger operands.')
    for name, mesh in [('target operand', a), ('other operand', b)]:
        if len(mesh.faces):
            _solid(mesh, name)
    if not len(a.faces) or not len(b.faces):
        keep = (a if len(a.faces) else b) if mode == 'union' else a if mode == 'subtract' else None
        return Mesh(*_referenced(keep)) if keep is not None and len(keep.faces) else Mesh([], [])

    va, fa = _referenced(a)
    vb, fb = _referenced(b)
    amin, amax = va.min(axis=0), va.max(axis=0)
    bmin, bmax = vb.min(axis=0), vb.max(axis=0)
    overlap = np.minimum(amax, bmax) - np.maximum(amin, bmin)
    # No 3D interior can be shared on an AABB plane, edge or point.
    if mode != 'union' and (overlap <= 0).any():
        return Mesh(va, fa) if mode == 'subtract' else Mesh([], [])
    if mode == 'union' and (overlap < 0).any():
        result = Mesh(np.concatenate((va, vb)), np.concatenate((fa, fb + len(va))))
        _solid(result, 'result')
        return result
    low, high = np.minimum(amin, bmin), np.maximum(amax, bmax)
    center = low + (high - low) / 2
    scale = np.linalg.norm(high - low)
    va, vb = (va - center) / scale, (vb - center) / scale
    anchors = np.vstack((amin, amax, bmin, bmax))
    if backend == 'manifold3d':
        points, faces = _fast(va, fa, vb, fb, mode, extension, output_cap)
        return _world_result(points, faces, center, scale, mode, anchors)

    from .bsp import combine

    polygons = combine(va, fa, vb, fb, mode)
    points, faces = _clean_soup(polygons, output_cap, registry.BOOLEAN_WELD)
    try:
        return _world_result(points, faces, center, scale, mode, anchors)
    except _BadTopology:
        # F32-quantized faces that are nearly coplanar can yield two close cut vertices.
        del points, faces
    points, faces = _clean_soup(polygons, output_cap, registry.BOOLEAN_RETRY_WELD)
    return _world_result(points, faces, center, scale, mode, anchors)


def boolean(a: Mesh, b: Mesh, *, mode: str = registry.BOOLEAN_MODES[0], backend: str = registry.BOOLEAN_BACKENDS[0]) -> Mesh:
    """Combine solid meshes without modifying either input. E.g. ``boolean(a, b, mode='subtract')``."""
    registry.check_parameters('boolean', mode=mode, backend=backend)
    return _combine(a, b, mode, resolve_backend(backend))
