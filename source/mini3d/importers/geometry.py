"""Shared limits and unit conversion for the bounded, read-only decoders."""

from __future__ import annotations

from typing import TYPE_CHECKING

from mini3d.core import Mesh
from mini3d.registry import MAX_IMPORT_ELEMENTS, MAX_IMPORT_MESH_BYTES

if TYPE_CHECKING:
    import numpy as np


def check_size(vertices: int, faces: int) -> None:
    if max(vertices, faces) > MAX_IMPORT_ELEMENTS or 12 * (vertices + faces) > MAX_IMPORT_MESH_BYTES:
        raise ValueError('Imported mesh exceeds the geometry limit. Split it into smaller parts or reduce tessellation.')


def indexed_mesh(vertices: np.ndarray, faces: np.ndarray, scale: float) -> Mesh:
    import numpy as np

    if not len(vertices) or not len(faces):
        raise ValueError('Import needs at least one triangle.')
    check_size(len(vertices), len(faces))
    if scale != 1.0:
        with np.errstate(over='ignore', invalid='ignore'):
            vertices = np.asarray(vertices, dtype=np.float64) * scale
    return Mesh(vertices, faces)
