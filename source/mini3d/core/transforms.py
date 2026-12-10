"""Affine transforms with explicit Euler order and reflection handling."""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import TYPE_CHECKING

from mini3d import registry
from .mesh import Mesh, _geometry_mesh

if TYPE_CHECKING:
    import numpy as np


def _sincos(degrees: float) -> tuple[float, float]:
    degrees = math.remainder(degrees, 360.)
    if degrees % 90 == 0:
        # Keep axis-aligned planes exactly flat after quarter turns.
        return ((0., 1.), (1., 0.), (0., -1.), (-1., 0.))[int(degrees / 90) % 4]
    angle = math.radians(degrees)
    return math.sin(angle), math.cos(angle)


def _check_spans(mesh: Mesh, linear: np.ndarray, move: Sequence[float], matrix: np.ndarray) -> None:
    import numpy as np

    if len(linear) < 2:
        return
    low, high = linear.min(axis=0), linear.max(axis=0)
    flat = (low + move).astype('<f4') == (high + move).astype('<f4')
    if not np.any(flat & (high > low)):
        return
    # Allow the roundoff of the three-term dot products for an intentionally flat projection.
    original_low, original_high = mesh.bounds()
    roundoff = 8 * np.finfo(np.float64).eps * (np.abs(matrix) @ np.subtract(original_high, original_low))
    if np.any(flat & (high - low > roundoff)):
        raise ValueError("Translation flattens a coordinate span at float32 precision. "
                         "Move closer to the origin or increase the feature size.")


def transform(mesh: Mesh, *, move: Sequence[float] = registry.MOVE, rotate: Sequence[float] = registry.ROTATE,
              scale: Sequence[float] = registry.SCALE) -> Mesh:
    """Scale, rotate XYZ in degrees, then move. E.g. ``transform(create_box(), move=[0, 0, 2])``."""
    import numpy as np

    registry.check_parameters("transform", move=move, rotate=rotate, scale=scale)
    (sx, cx), (sy, cy), (sz, cz) = map(_sincos, rotate)
    rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    matrix = (rz @ ry @ rx) * scale
    reflected = sum(factor < 0 for factor in scale) % 2 != 0
    return _affine(mesh, matrix, move, reflected=reflected)


def _affine(mesh: Mesh, matrix: np.ndarray, move: Sequence[float] | np.ndarray, *, reflected: bool = False) -> Mesh:
    import numpy as np

    with np.errstate(over="ignore", invalid="ignore"):
        linear = mesh.vertices.astype(np.float64) @ matrix.T
        _check_spans(mesh, linear, move, matrix)
        vertices = linear + move
    faces = mesh.faces[:, [0, 2, 1]] if reflected else mesh.faces
    return _geometry_mesh(vertices, faces, source=mesh)
