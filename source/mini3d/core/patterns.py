"""Reflection and deterministic arrays of indexed shells."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from itertools import product
from typing import TYPE_CHECKING

from mini3d import registry
from .mesh import Mesh
from .transforms import _affine, _sincos

if TYPE_CHECKING:
    import numpy as np


def _unit(direction: Sequence[float]) -> np.ndarray:
    import numpy as np

    axis = np.asarray(direction, dtype=np.float64)
    axis = axis / np.max(np.abs(axis))
    return axis / np.linalg.norm(axis)


def mirror(mesh: Mesh, *, normal: Sequence[float] = registry.MIRROR_NORMAL,
           offset: float = registry.MIRROR_OFFSET) -> Mesh:
    """Reflect across ``dot(unit_normal, p) = offset``. E.g. ``mirror(mesh, offset=4)``."""
    import numpy as np

    registry.check_parameters('mirror', normal=normal, offset=offset)
    axis = _unit(normal)
    matrix = np.eye(3) - 2 * axis[:, None] * axis
    return _affine(mesh, matrix, 2 * offset * axis, reflected=True)


def _poses(pattern: str, count: int | Sequence[int] | None, copies: int, step: Sequence[float] | None,
           angle: float, axis: Sequence[float], center: Sequence[float]) -> Iterator[tuple[np.ndarray, np.ndarray]]:
    import numpy as np

    identity = np.eye(3)
    if pattern == 'polar':
        normal = _unit(axis)
        pivot = np.asarray(center, dtype=np.float64)
        x, y, z = normal
        cross = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
        outer = normal[:, None] * normal
        segments = copies if abs(angle) == 360 else copies - 1
        for i in range(copies):
            sine, cosine = _sincos(angle * i / segments)
            rotation = identity * cosine + outer * (1 - cosine) + cross * sine
            yield rotation, pivot - rotation @ pivot
        return
    if pattern == 'linear':
        stride = np.asarray(step if step is not None else (1, 0, 0), dtype=np.float64)
        for i in range(copies):
            yield identity, i * stride
        return
    stride = np.asarray(step if step is not None else (1, 1, 1), dtype=np.float64)
    for ix, iy, iz in product(*(range(n) for n in (count or registry.ARRAY_COUNTS))):
        yield identity, stride * (ix, iy, iz)


def array(mesh: Mesh, *, pattern: str = registry.ARRAY_PATTERNS[0], count: int | Sequence[int] | None = None,
          step: Sequence[float] | None = None, angle: float = registry.ARRAY_ANGLE,
          axis: Sequence[float] = registry.ARRAY_AXIS, center: Sequence[float] = registry.MOVE) -> Mesh:
    """Repeat a mesh without welding copies. E.g. ``array(mesh, count=3, step=[2, 0, 0])``."""
    import numpy as np

    registry.check_parameters('array', pattern=pattern, count=count, step=step, angle=angle, axis=axis, center=center)
    copies = registry.array_copy_count(pattern, count)
    nv, nf = len(mesh.vertices), len(mesh.faces)
    if max(nv, nf) * copies > registry.MAX_ARRAY_ELEMENTS:
        raise ValueError(f'Array exceeds {registry.MAX_ARRAY_ELEMENTS:,} vertices or faces. Reduce count or tessellation.')
    if copies == 1:
        return mesh
    points = np.empty((copies, nv, 3), dtype=np.float32)
    points[0] = mesh.vertices
    poses = _poses(pattern, count, copies, step, angle, axis, center)
    next(poses)  # Every pattern starts with the unchanged source.
    for i, (matrix, translation) in enumerate(poses, 1):
        points[i] = _affine(mesh, matrix, translation).vertices
    indices = mesh.faces + np.arange(copies, dtype=np.uint32)[:, None, None] * nv
    return Mesh(points.reshape(-1, 3), indices.reshape(-1, 3))
