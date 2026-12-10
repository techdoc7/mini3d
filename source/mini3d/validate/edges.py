"""Packed undirected edge keys shared by cheap and detailed topology checks."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from mini3d.core import Mesh

if TYPE_CHECKING:
    import numpy as np


def packed_edges(faces: np.ndarray) -> np.ndarray:
    """Pack edges in face/corner order. E.g. ``packed_edges(mesh.faces)[0]`` is AB of face zero."""
    import numpy as np

    keys = np.empty(len(faces) * 3, dtype=np.uint64)
    for i in range(3):
        a, b = faces[:, i], faces[:, (i + 1) % 3]
        keys[i::3] = (np.minimum(a, b).astype(np.uint64) << 32) | np.maximum(a, b)
    return keys


def _runs(sorted_keys: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    import numpy as np

    if not len(sorted_keys):
        empty = np.empty(0, dtype=np.intp)
        return empty, empty
    starts = np.r_[0, np.flatnonzero(sorted_keys[1:] != sorted_keys[:-1]) + 1]
    return starts, np.diff(starts, append=len(sorted_keys))


def next_corner(corners: np.ndarray) -> np.ndarray:
    """Return following corner of each triangle. E.g. corners [0,2,3] map to [1,0,4]."""
    return corners - corners % 3 + (corners + 1) % 3


@dataclass(slots=True)
class Edges:
    """Sorted edge runs and incident corners. E.g. ``Edges.from_faces(mesh.faces).counts``."""

    keys: np.ndarray
    order: np.ndarray
    starts: np.ndarray
    counts: np.ndarray

    @classmethod
    def from_faces(cls, faces: np.ndarray) -> Edges:
        """Build incidence runs. E.g. ``Edges.from_faces(create_plane().faces)`` has five unique edges."""
        import numpy as np

        keys = packed_edges(faces)
        order = np.argsort(keys, kind='stable')
        sorted_keys = keys[order]
        starts, counts = _runs(sorted_keys)
        return cls(sorted_keys[starts], order, starts, counts)

    def linked_corners(self) -> tuple[np.ndarray, np.ndarray]:
        """Link each edge's consecutive occurrences. E.g. ``a, b = edges.linked_corners()``."""
        import numpy as np

        linked = np.ones(max(0, len(self.order) - 1), dtype=bool)
        linked[self.starts[1:] - 1] = False
        return self.order[:-1][linked], self.order[1:][linked]

    def same_direction(self, faces: np.ndarray) -> np.ndarray:
        """Flag two-face edges traversed in the same direction. E.g. ``edges.same_direction(mesh.faces)``."""
        import numpy as np

        ids = np.flatnonzero(self.counts == 2)
        starts = self.starts[ids]
        a, b = self.order[starts], self.order[starts + 1]
        corners = faces.ravel()
        same = (corners[a] < corners[next_corner(a)]) == (corners[b] < corners[next_corner(b)])
        return ids[same]


def edge_issues(mesh: Mesh) -> tuple[int, int]:
    """Count boundary and over-subscribed edges. E.g. ``edge_issues(create_plane()) == (4, 0)``."""
    import numpy as np

    keys = packed_edges(mesh.faces)
    keys.sort()
    _, counts = _runs(keys)
    return int(np.count_nonzero(counts == 1)), int(np.count_nonzero(counts > 2))
