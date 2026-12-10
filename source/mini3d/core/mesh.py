"""Immutable indexed triangles and bounded-temporary geometric measurements."""

from __future__ import annotations

import math
from collections.abc import Iterator
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import numpy as np
    from numpy.typing import ArrayLike, NDArray

Point = tuple[float, float, float]
_BATCH = 32768


def _triples(data: ArrayLike, label: str) -> np.ndarray:
    import numpy as np

    array = np.asarray(data)
    if array.shape == (0,):
        return array.reshape(0, 3)
    if array.ndim != 2 or array.shape[1] != 3:
        raise ValueError(f"Invalid {label} shape {array.shape}. Supply an (N, 3) array.")
    return array


def _freeze(array: np.ndarray, dtype: str) -> np.ndarray:
    import numpy as np

    # An immutable backing buffer prevents callers re-enabling WRITEABLE on a view.
    return np.frombuffer(array.astype(dtype, copy=False).tobytes(order="C"), dtype=dtype).reshape(-1, 3)


@dataclass(frozen=True, slots=True, eq=False, init=False)
class Mesh:
    """Owned, read-only float32 positions and uint32 indices. E.g. ``Mesh([[0, 0, 0]], [])``."""

    _vertices: NDArray[np.float32]
    _faces: NDArray[np.uint32]

    @property
    def vertices(self) -> NDArray[np.float32]:
        """Read-only positions. E.g. ``mesh.vertices.shape``; reshaping a view cannot alter the mesh."""
        return self._vertices.view()

    @property
    def faces(self) -> NDArray[np.uint32]:
        """Read-only triangles. E.g. ``mesh.faces[0].tolist()``."""
        return self._faces.view()

    def __init__(self, vertices: ArrayLike, faces: ArrayLike) -> None:
        """Copy input buffers. E.g. ``Mesh([[0,0,0], [1,0,0], [0,1,0]], [[0,1,2]])``."""
        import numpy as np

        points = _triples(vertices, "vertices")
        triangles = _triples(faces, "faces")
        if points.dtype.kind not in "iuf":
            raise ValueError("Invalid vertices: supply finite real coordinates.")
        if triangles.size:
            if triangles.dtype.kind not in "iu":
                raise ValueError("Invalid faces: supply integer indices, starting at zero.")
            if triangles.min() < 0 or triangles.max() >= len(points) or triangles.max() > 0xFFFFFFFF:
                raise ValueError("Face index out of range. Use uint32 indices into the supplied vertices.")
        with np.errstate(over="ignore", invalid="ignore"):
            positions = _freeze(points, "<f4")
        if not np.isfinite(positions).all():
            raise ValueError("Vertex outside finite float32 range. Rescale the mesh before storing it.")
        object.__setattr__(self, "_vertices", positions)
        object.__setattr__(self, "_faces", _freeze(triangles, "<u4"))

    def bounds(self) -> tuple[Point, Point] | None:
        """Return axis-aligned min/max or None. E.g. ``Mesh([], []).bounds() is None``."""
        if not len(self.vertices):
            return None
        return tuple(self.vertices.min(axis=0).tolist()), tuple(self.vertices.max(axis=0).tolist())

    def _triangles(self) -> Iterator[tuple[np.ndarray, np.ndarray, np.ndarray]]:
        import numpy as np

        for start in range(0, len(self.faces), _BATCH):
            corners = self.vertices[self.faces[start:start + _BATCH]].astype(np.float64)
            yield corners[:, 0], corners[:, 1], corners[:, 2]

    def surface_area(self) -> float:
        """Sum triangle areas in squared scene units. E.g. ``create_box().surface_area() == 6``."""
        import numpy as np

        return 0.5 * math.fsum(np.linalg.norm(np.cross(b - a, c - a), axis=1).sum()
                               for a, b, c in self._triangles())

    def signed_volume(self) -> float:
        """Oriented volume for closed meshes; negative means inward. E.g. ``create_box().signed_volume()``."""
        import numpy as np

        if not len(self.faces):
            return 0.0
        origin = self.vertices[0].astype(np.float64)
        # Translate before taking triple products: a distant small part should not lose precision.
        return math.fsum(np.einsum('ij,ij->i', a - origin, np.cross(b - a, c - a)).sum()
                         for a, b, c in self._triangles()) / 6.0

    def volume(self) -> float:
        """Magnitude of signed volume; meaningful only for closed shells. E.g. ``create_box().volume() == 1``."""
        return abs(self.signed_volume())


def _geometry_mesh(vertices: ArrayLike, faces: ArrayLike, *, source: Mesh | None = None) -> Mesh:
    """Reject a newly collapsed triangle, but permit transforming an already damaged input."""
    import numpy as np

    mesh = Mesh(vertices, faces)
    for batch, (a, b, c) in enumerate(mesh._triangles()):
        collapsed = ~np.any(np.cross(b - a, c - a), axis=1)
        if not collapsed.any():
            continue
        if source is not None:
            start = batch * _BATCH
            original = source.faces[start:start + len(a)][collapsed]
            x, y, z = source.vertices[original].astype(np.float64).transpose(1, 0, 2)
            if not np.cross(y - x, z - x).any():
                continue
        raise ValueError("A triangle collapsed at float32 precision. Enlarge the feature, use fewer "
                         "segments, or move the model closer to the origin.")
    return mesh
