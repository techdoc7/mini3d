"""Bounded binary-space partitioning for oriented polygon surfaces."""

from __future__ import annotations

from dataclasses import dataclass, field
from collections.abc import Iterator
from typing import TYPE_CHECKING

from mini3d.registry import BOOLEAN_EPSILON, BSP_CLASSIFICATIONS, BSP_FRAGMENTS

if TYPE_CHECKING:
    import numpy as np

Vec = tuple[float, float, float]


@dataclass(frozen=True, slots=True)
class Plane:
    """Oriented unit plane. E.g. ``Plane((1, 0, 0), 0)`` is X = 0."""

    normal: Vec
    offset: float

    def flipped(self) -> Plane:
        """Reverse inside and outside. E.g. ``Plane((1, 0, 0), 2).flipped().offset == -2``."""
        x, y, z = self.normal
        return Plane((-x, -y, -z), -self.offset)


@dataclass(frozen=True, slots=True)
class Polygon:
    """A convex, cyclically ordered polygon on its original triangle's plane."""

    points: tuple[Vec, ...]
    plane: Plane

    def flipped(self) -> Polygon:
        """Reverse the polygon winding. E.g. ``p.flipped().points == p.points[::-1]``."""
        return Polygon(self.points[::-1], self.plane.flipped())


@dataclass(slots=True)
class _Work:
    classified: int = 0
    fragments: int = 0

    def _classify(self, n: int) -> None:
        self.classified += n
        if self.classified > BSP_CLASSIFICATIONS:
            raise ValueError('Built-in BSP reached its classification limit. Reduce tessellation or use manifold3d.')

    def _split(self, points: int) -> None:
        self.fragments += points
        if self.fragments > BSP_FRAGMENTS:
            raise ValueError('Built-in BSP reached its split-vertex limit. Use simpler operands or manifold3d.')


def _crossing(a: Vec, b: Vec, da: float, db: float) -> Vec:
    scale = da - db
    u, v = -db / scale, da / scale
    return u * a[0] + v * b[0], u * a[1] + v * b[1], u * a[2] + v * b[2]


def _partition(plane: Plane, polygons: list[Polygon], work: _Work, *, clipping: bool
               ) -> tuple[list[Polygon], list[Polygon], list[Polygon]]:
    work._classify(len(polygons))
    front, back, on_plane = [], [], []
    nx, ny, nz = plane.normal
    eps, offset = BOOLEAN_EPSILON, plane.offset
    for polygon in polygons:
        points = polygon.points
        distances = [nx * x + ny * y + nz * z - offset for x, y, z in points]
        low, high = min(distances), max(distances)
        if low >= -eps and high <= eps:
            if clipping:
                x, y, z = polygon.plane.normal
                (front if nx * x + ny * y + nz * z > 0 else back).append(polygon)
            else:
                on_plane.append(polygon)
        elif low >= -eps:
            front.append(polygon)
        elif high <= eps:
            back.append(polygon)
        else:
            leading, trailing = [], []
            prev, dp = points[-1], distances[-1]
            for point, d in zip(points, distances):
                if (dp < -eps and d > eps) or (dp > eps and d < -eps):
                    cut = _crossing(prev, point, dp, d)
                    leading.append(cut)
                    trailing.append(cut)
                if d >= -eps:
                    leading.append(point)
                if d <= eps:
                    trailing.append(point)
                prev, dp = point, d
            work._split(len(leading) + len(trailing))
            if len(leading) >= 3:
                front.append(Polygon(tuple(leading), polygon.plane))
            if len(trailing) >= 3:
                back.append(Polygon(tuple(trailing), polygon.plane))
    return front, back, on_plane


@dataclass(slots=True)
class _Node:
    plane: Plane | None = None
    polygons: list[Polygon] = field(default_factory=list)
    front: _Node | None = None
    back: _Node | None = None

    @classmethod
    def _build(cls, polygons: list[Polygon], work: _Work) -> _Node:
        root = cls()
        tasks = [(root, polygons)]
        while tasks:
            node, batch = tasks.pop()
            # Keep the source order deterministic. Iteration avoids recursion on convex meshes.
            node.plane = batch[0].plane
            front, back, node.polygons = _partition(node.plane, batch, work, clipping=False)
            if back:
                node.back = cls()
                tasks.append((node.back, back))
            if front:
                node.front = cls()
                tasks.append((node.front, front))
        return root

    def _nodes(self) -> Iterator[_Node]:
        stack = [self]
        while stack:
            node = stack.pop()
            yield node
            if node.back is not None:
                stack.append(node.back)
            if node.front is not None:
                stack.append(node.front)

    def _invert(self) -> None:
        for node in self._nodes():
            node.plane = node.plane.flipped()
            node.polygons = [p.flipped() for p in node.polygons]
            node.front, node.back = node.back, node.front

    def _clip(self, polygons: list[Polygon], work: _Work) -> list[Polygon]:
        result = []
        tasks = [(self, polygons)]
        while tasks:
            node, batch = tasks.pop()
            front, back, _ = _partition(node.plane, batch, work, clipping=True)
            if back and node.back is not None:
                tasks.append((node.back, back))
            if front:
                if node.front is None:
                    result.extend(front)
                else:
                    tasks.append((node.front, front))
        return result

    def _clip_to(self, other: _Node, work: _Work) -> None:
        for node in self._nodes():
            if node.polygons:
                node.polygons = other._clip(node.polygons, work)


def _polygons(points: np.ndarray, faces: np.ndarray) -> list[Polygon]:
    import numpy as np

    triangles = points[faces]
    a, b, c = triangles.transpose(1, 0, 2)
    normals = np.cross(b - a, c - a)
    lengths = np.hypot.reduce(normals, axis=1)
    if not np.all(lengths > 0):
        raise ValueError('Boolean normalization lost a face. Reduce the difference in operand scales or split the model.')
    normals /= lengths[:, None]
    offsets = np.einsum('ij,ij->i', normals, a)
    return [Polygon(tuple(map(tuple, tri)), Plane(tuple(normal), offset))
            for tri, normal, offset in zip(triangles.tolist(), normals.tolist(), offsets.tolist())]


def combine(a: np.ndarray, fa: np.ndarray, b: np.ndarray, fb: np.ndarray, mode: str) -> list[Polygon]:
    """Clip two normalized oriented triangle soups. E.g. ``combine(va, fa, vb, fb, 'subtract')``."""
    work = _Work()
    left, right = _Node._build(_polygons(a, fa), work), _Node._build(_polygons(b, fb), work)
    if mode == 'intersect':
        left._invert()
        right._clip_to(left, work)
        right._invert()
        left._clip_to(right, work)
        right._clip_to(left, work)
    else:
        if mode == 'subtract':
            left._invert()
        left._clip_to(right, work)
        right._clip_to(left, work)
        right._invert()
        right._clip_to(left, work)
        right._invert()
    joined = [polygon for tree in (left, right) for node in tree._nodes() for polygon in node.polygons]
    return joined if mode == 'union' else [p.flipped() for p in joined]
