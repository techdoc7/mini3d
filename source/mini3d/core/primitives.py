"""Deterministic, centered triangle primitives in a right-handed, Z-up frame."""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import TYPE_CHECKING

from mini3d import registry
from .mesh import Mesh, _geometry_mesh

if TYPE_CHECKING:
    import numpy as np


def _circle(count: int) -> tuple[np.ndarray, np.ndarray]:
    import numpy as np

    angles = np.arange(count) * (math.tau / count)
    return np.cos(angles), np.sin(angles)


def _quads(a: np.ndarray, b: np.ndarray, c: np.ndarray, d: np.ndarray) -> np.ndarray:
    import numpy as np

    return np.stack((a, b, c, a, c, d), axis=-1).reshape(-1, 3)


def _fan(indices: np.ndarray, center: int, *, reverse: bool) -> np.ndarray:
    import numpy as np

    following = np.roll(indices, -1)
    first, second = (following, indices) if reverse else (indices, following)
    return np.column_stack((np.full_like(indices, center), first, second))


def create_box(size: Sequence[float] = registry.BOX_SIZE) -> Mesh:
    """Make a box from full axis lengths. E.g. ``create_box((2, 3, 4)).volume() == 24``."""
    registry.check_parameters("create_box", size=size)
    x, y, z = (float(length) / 2 for length in size)
    vertices = [(-x, -y, -z), (x, -y, -z), (x, y, -z), (-x, y, -z),
                (-x, -y, z), (x, -y, z), (x, y, z), (-x, y, z)]
    quads = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    faces = [face for a, b, c, d in quads for face in ((a, b, c), (a, c, d))]
    return _geometry_mesh(vertices, faces)


def create_plane(size: Sequence[float] = registry.PLANE_SIZE) -> Mesh:
    """Make a two-triangle open XY plane. E.g. ``create_plane([3, 2]).surface_area() == 6``."""
    registry.check_parameters("create_plane", size=size)
    x, y = (float(length) / 2 for length in size)
    return _geometry_mesh([(-x, -y, 0), (x, -y, 0), (x, y, 0), (-x, y, 0)], [(0, 1, 2), (0, 2, 3)])


def create_sphere(radius: float = registry.RADIUS, segments: int = registry.SEGMENTS, rings: int = registry.RINGS) -> Mesh:
    """Make a latitude/longitude sphere. E.g. ``create_sphere(radius=5, segments=48, rings=24)``."""
    import numpy as np

    registry.check_parameters("create_sphere", radius=radius, segments=segments, rings=rings)
    longitude_x, longitude_y = _circle(segments)
    latitudes = np.arange(1, rings) * (math.pi / rings) - math.pi / 2
    radial = radius * np.cos(latitudes)[:, None]
    z = np.broadcast_to(radius * np.sin(latitudes)[:, None], (rings - 1, segments))
    belt = np.stack((radial * longitude_x, radial * longitude_y, z), axis=-1).reshape(-1, 3)
    vertices = np.vstack((belt, [0, 0, -radius], [0, 0, radius]))
    grid = np.arange(len(belt)).reshape(rings - 1, segments)
    following = np.roll(grid, -1, axis=1)
    sides = _quads(grid[:-1], following[:-1], following[1:], grid[1:])
    faces = np.vstack((_fan(grid[0], len(belt), reverse=True), sides,
                       _fan(grid[-1], len(belt) + 1, reverse=False)))
    return _geometry_mesh(vertices, faces)


def _capped(radius: float, height: float, segments: int, *, cone: bool) -> Mesh:
    import numpy as np

    x, y = _circle(segments)
    bottom = np.column_stack((radius * x, radius * y, np.full(segments, -height / 2)))
    ring = np.arange(segments)
    centers = [[0, 0, -height / 2], [0, 0, height / 2]]
    if cone:
        vertices = np.vstack((bottom, centers))
        faces = np.vstack((_fan(ring, segments, reverse=True), _fan(ring, segments + 1, reverse=False)))
    else:
        top = bottom.copy()
        top[:, 2] = height / 2
        vertices = np.vstack((bottom, top, centers))
        following = np.roll(ring, -1)
        faces = np.vstack((_quads(ring, following, following + segments, ring + segments),
                           _fan(ring, 2 * segments, reverse=True),
                           _fan(ring + segments, 2 * segments + 1, reverse=False)))
    return _geometry_mesh(vertices, faces)


def create_cylinder(radius: float = registry.RADIUS, height: float = registry.HEIGHT,
                    segments: int = registry.SEGMENTS) -> Mesh:
    """Make a capped Z-axis cylinder. E.g. ``create_cylinder(radius=3, height=12)``."""
    registry.check_parameters("create_cylinder", radius=radius, height=height, segments=segments)
    return _capped(radius, height, segments, cone=False)


def create_cone(radius: float = registry.RADIUS, height: float = registry.HEIGHT,
                segments: int = registry.SEGMENTS) -> Mesh:
    """Make a cone with one apex and a bottom cap. E.g. ``create_cone(2, 5, segments=40)``."""
    registry.check_parameters("create_cone", radius=radius, height=height, segments=segments)
    return _capped(radius, height, segments, cone=True)


def create_torus(major_radius: float = registry.MAJOR_RADIUS, minor_radius: float = registry.MINOR_RADIUS,
                 segments: int = registry.SEGMENTS, sides: int = registry.SIDES) -> Mesh:
    """Make a ring torus with both seams closed. E.g. ``create_torus(6, 2, segments=64)``."""
    import numpy as np

    registry.check_parameters("create_torus", major_radius=major_radius, minor_radius=minor_radius,
                              segments=segments, sides=sides)
    with np.errstate(over="ignore"):
        if np.float32(major_radius + minor_radius) == np.float32(major_radius - minor_radius):
            raise ValueError("create_torus: tube width is lost at float32 precision. "
                             "Increase minor_radius relative to major_radius.")
    x, y = _circle(segments)
    tube_radial, tube_z = _circle(sides)
    radial = major_radius + minor_radius * tube_radial
    z = np.broadcast_to(minor_radius * tube_z, (segments, sides))
    vertices = np.stack((x[:, None] * radial, y[:, None] * radial, z), axis=-1).reshape(-1, 3)
    grid = np.arange(segments * sides).reshape(segments, sides)
    next_ring = np.roll(grid, -1, axis=0)
    faces = _quads(grid, next_ring, np.roll(next_ring, -1, axis=1), np.roll(grid, -1, axis=1))
    return _geometry_mesh(vertices, faces)
