"""Stable camera projections in a normalized, right-handed Z-up frame."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import product
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import numpy as np

@dataclass(slots=True)
class Camera:
    """Pixel projection and depth order for one view. E.g. ``Camera.fit('top', spans, 200, 200)``."""

    basis: np.ndarray  # columns: screen right, screen up, toward the eye
    center: np.ndarray
    scale: float
    shift: np.ndarray
    distance: float | None
    far: float
    near: float

    @classmethod
    def fit(cls, name: str, spans: np.ndarray, width: int, height: int, *, shared_scale: bool = True) -> Camera:
        """Fit the normalized bounding-box corners. E.g. ``Camera.fit('front', np.ones(3), 128, 128)``."""
        import numpy as np

        eyes = {'front': (0., -1., 0.), 'right': (1., 0., 0.), 'top': (0., 0., 1.),
                'perspective': (4., -6., 3.6)}
        eye = np.asarray(eyes[name])
        eye /= np.linalg.norm(eye)
        right = np.array([1., 0., 0.]) if name == 'top' else np.cross([0, 0, 1], eye)
        right /= np.linalg.norm(right)
        basis = np.column_stack((right, np.cross(eye, right), eye))
        corners = np.asarray(list(product((-.5, .5), repeat=3))) * spans
        projected = corners @ basis
        distance = 2.6 if name == 'perspective' else None
        coords = projected[:, :2]
        if distance is not None:
            coords = coords / (distance - projected[:, 2, None])
        low, high = coords.min(axis=0), coords.max(axis=0)
        extent = high - low
        if distance is None and shared_scale:
            # Use the tightest of the three orthographic views as the common scale.
            extent = np.array([max(spans[:2]), max(spans[1:])])
        limits = [w / e for w, e in zip((width, height), extent) if e > 0]
        fit = min(limits, default=min(width, height))
        shift = (low + high) / 2
        return cls(basis, np.asarray([width, height]) / 2, float(fit) * .88, shift, distance,
                   float(projected[:, 2].min()), float(projected[:, 2].max()))

    def project(self, points: np.ndarray) -> np.ndarray:
        """Project XYZ to pixel X/Y and sortable depth. E.g. ``camera.project(vertices)``."""
        view = points @ self.basis
        if self.distance is not None:
            view[..., 2] = 1 / (self.distance - view[..., 2])
            view[..., :2] *= view[..., 2, None]
        view[..., :2] = (view[..., :2] - self.shift) * [self.scale, -self.scale] + self.center
        return view

    def depth_level(self, depth: np.ndarray) -> np.ndarray:
        """Map visible samples to 0 (far) through 1 (near). E.g. ``camera.depth_level(depth[visible])``."""
        import numpy as np

        if self.distance is not None:
            depth = self.distance - 1 / depth.astype(np.float64)
        if self.near == self.far:
            return np.full_like(depth, .5)
        return np.clip((depth - self.far) / (self.near - self.far), 0, 1)
