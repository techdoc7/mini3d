"""Immutable signed fields, with explicit normalized formulas and serializable recipes."""

from __future__ import annotations

import hashlib
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import TYPE_CHECKING, Any

from mini3d import registry

if TYPE_CHECKING:
    import numpy as np
    from numpy.typing import ArrayLike

Point = tuple[float, float, float]
Bounds = tuple[Point, Point]


@dataclass(frozen=True, slots=True, eq=False)
class Field:
    """An immutable expression tree. E.g. ``sdf_create('sphere').evaluate([0, 0, 0]) == -1``."""

    operation: str
    parameters: Mapping[str, Any]
    children: tuple[Field, ...]
    key: str
    nodes: int
    depth: int
    cost: int

    def evaluate(self, points: ArrayLike) -> np.ndarray:
        """Sample XYZ coordinates (negative inside). E.g. ``field.evaluate([[0,0,0], [2,0,0]])``."""
        import numpy as np

        p = np.asarray(points, dtype=np.float64)
        if p.shape[-1:] != (3,) or not np.isfinite(p).all():
            raise ValueError('SDF points must be finite coordinates with last dimension 3.')
        return _evaluate(self, p)

    def bounds(self) -> Bounds | None:
        """Return conservative finite bounds or None. E.g. ``sdf_create().bounds()``."""
        return _extent(self, 0.)


def _make(operation: str, parameters: dict, children: tuple[Field, ...] = ()) -> Field:
    nodes = 1 + sum(child.nodes for child in children)
    depth = 1 + max((child.depth for child in children), default=0)
    if nodes > registry.MAX_SDF_NODES or depth > registry.MAX_SDF_DEPTH:
        raise ValueError('SDF expression is too large. Use fewer branches, or mesh separate pieces first.')
    mode = parameters.get('mode')
    local_cost = 20 if mode == 'noise_displace' else 4 if operation == 'sdf_domain' else 1
    cost = local_cost + sum(child.cost for child in children)
    key = hashlib.sha256(registry.canonical_json([operation, parameters, [c.key for c in children]])).hexdigest()
    return Field(operation, MappingProxyType(parameters), children, key, nodes, depth, cost)


def sdf_create(shape: str = registry.SDF_SHAPES[0], *, center: Sequence[float] = registry.MOVE,
               radius: float = registry.RADIUS, size: Sequence[float] = registry.SDF_SIZE,
               height: float = registry.SDF_HEIGHT, major_radius: float = registry.MAJOR_RADIUS,
               minor_radius: float = registry.MINOR_RADIUS, normal: Sequence[float] = registry.SDF_NORMAL,
               offset: float = registry.SDF_OFFSET, start: Sequence[float] = registry.SDF_START,
               end: Sequence[float] = registry.SDF_END) -> Field:
    """Create a primitive. E.g. ``sdf_create('capsule', start=[0,0,0], end=[3,0,0], radius=.5)``."""
    data = dict(shape=shape, center=tuple(center), radius=radius, size=tuple(size), height=height,
                major_radius=major_radius, minor_radius=minor_radius, normal=tuple(normal), offset=offset,
                start=tuple(start), end=tuple(end))
    registry.check_parameters('sdf_create', **data)
    allowed = ('shape', 'center', *registry._SDF_SHAPE_FIELDS[shape])
    frozen = {name: (data[name] if name == 'shape' else tuple(map(float, data[name])) if isinstance(data[name], tuple)
                     else float(data[name])) for name in allowed}
    return _make('sdf_create', frozen)


def sdf_combine(a: Field, b: Field, *, mode: str = registry.BOOLEAN_MODES[0],
                k: float = registry.SDF_SMOOTHNESS) -> Field:
    """Combine fields with optional smoothing. E.g. ``sdf_combine(body, lobe, k=.6)``."""
    registry.check_parameters('sdf_combine', mode=mode, k=k)
    return _make('sdf_combine', {'mode': mode, 'k': float(k)}, (a, b))


def sdf_domain(field: Field, *, mode: str = registry.SDF_DOMAINS[0], amount: float = registry.SDF_AMOUNT,
               period: Sequence[float] = registry.MOVE, frequency: float = registry.SDF_FREQUENCY,
               seed: int = registry.SDF_SEED) -> Field:
    """Warp a field. E.g. ``sdf_domain(body, mode='twist', amount=30)`` twists 30 degrees per Z unit."""
    data = dict(mode=mode, amount=amount, period=tuple(period), frequency=frequency, seed=seed)
    registry.check_parameters('sdf_domain', **data)
    if mode != 'repeat' and not amount:
        return field
    if mode in ('bend', 'repeat'):
        bounds = field.bounds()
        if bounds is None:
            raise ValueError(f'SDF {mode} requires a bounded source. Intersect the field with a finite shape first.')
        low, high = bounds
        if mode == 'repeat' and any(p and 2 * max(abs(lo), abs(hi)) >= p for lo, hi, p in zip(low, high, period)):
            raise ValueError('SDF repeat period needs clearance around the field. Increase it or center a smaller shape.')
        if mode == 'bend':
            bend = math.radians(amount)
            if abs(bend) * max(abs(low[0]), abs(high[0])) >= math.pi or min(1 + bend * low[1], 1 + bend * high[1]) <= 0:
                raise ValueError('SDF bend would wrap past its arc or bend center. Lower the amount or shrink the source.')
    chosen = {'mode': mode}
    for name in registry._SDF_DOMAIN_FIELDS[mode]:
        value = data[name]
        chosen[name] = tuple(map(float, value)) if name == 'period' else int(value) if name == 'seed' else float(value)
    return _make('sdf_domain', chosen, (field,))


def _pack(field: Field) -> dict:
    return {'operation': field.operation, 'parameters': dict(field.parameters), 'children': [_pack(c) for c in field.children]}


def _unpack(recipe: dict) -> Field:
    op, parameters = recipe['operation'], recipe['parameters']
    if op == 'sdf_create':
        return sdf_create(**parameters)
    children = tuple(_unpack(child) for child in recipe['children'])
    if op == 'sdf_combine':
        return sdf_combine(*children, **parameters)
    if op == 'sdf_domain':
        return sdf_domain(*children, **parameters)
    raise ValueError('Unknown operation in the SDF recipe.')


def _primitive_extent(p: Mapping[str, Any], pad: float) -> Bounds | None:
    shape = p['shape']
    if shape == 'plane':
        return None
    if shape == 'capsule':
        r = p['radius'] + pad
        low = tuple(c + min(a, b) - r for a, b, c in zip(p['start'], p['end'], p['center']))
        high = tuple(c + max(a, b) + r for a, b, c in zip(p['start'], p['end'], p['center']))
        return low, high
    if shape == 'sphere':
        half = (p['radius'],) * 3
    elif shape == 'box':
        half = tuple(d / 2 for d in p['size'])
    elif shape == 'cylinder':
        half = (p['radius'], p['radius'], p['height'] / 2)
    else:
        tube = p['minor_radius']
        half = (p['major_radius'] + tube, p['major_radius'] + tube, tube)
    return (tuple(c - d - pad for c, d in zip(p['center'], half)),
            tuple(c + d + pad for c, d in zip(p['center'], half)))


def _extent(field: Field, pad: float) -> Bounds | None:
    p = field.parameters
    if field.operation == 'sdf_create':
        return _primitive_extent(p, pad)
    if field.operation == 'sdf_combine':
        growth = p['k'] / 4 if p['mode'] == 'union' else 0.
        a, b = (_extent(c, pad + growth) for c in field.children)
        if p['mode'] == 'subtract':
            return a
        if p['mode'] == 'union':
            if a is None or b is None:
                return None
            return (tuple(map(min, zip(a[0], b[0]))), tuple(map(max, zip(a[1], b[1]))))
        if a is None or b is None:
            return a if a is not None else b
        lo, hi = tuple(map(max, zip(a[0], b[0]))), tuple(map(min, zip(a[1], b[1])))
        return (lo, hi) if all(x < y for x, y in zip(lo, hi)) else a

    mode, child = p['mode'], field.children[0]
    if mode == 'repeat':
        return None
    if mode == 'noise_displace':
        return _extent(child, pad + p['amount'])
    bounds = _extent(child, pad)
    if bounds is None:
        return None
    lo, hi = bounds
    x, y = (max(abs(a), abs(b)) for a, b in zip(lo[:2], hi[:2]))
    if mode == 'twist':
        x = y = math.hypot(x, y)
    else:
        k = abs(math.radians(p['amount']))
        x, y = x * (1 + k*y), y + .5*k*x*x
    return (-x, -y, lo[2]), (x, y, hi[2])


def _primitive(p: Mapping[str, Any], points: np.ndarray) -> np.ndarray:
    import numpy as np

    q = points - p['center']
    shape = p['shape']
    if shape == 'sphere':
        return np.linalg.norm(q, axis=-1) - p['radius']
    if shape == 'box':
        d = np.abs(q) - np.asarray(p['size']) / 2
        return np.linalg.norm(np.maximum(d, 0), axis=-1) + np.minimum(d.max(axis=-1), 0)
    if shape == 'capsule':
        a = np.asarray(p['start'])
        direction = np.asarray(p['end']) - a
        length = np.hypot.reduce(direction)
        q -= a
        if length:
            axis = direction / length
            along = np.clip(np.einsum('...i,i->...', q, axis), 0, length)
            q -= along[..., None] * axis
        return np.linalg.norm(q, axis=-1) - p['radius']
    if shape == 'plane':
        direction = np.asarray(p['normal'])
        direction = direction / np.max(np.abs(direction))
        return np.einsum('...i,i->...', q, direction / np.linalg.norm(direction)) - p['offset']
    radial = np.hypot(q[..., 0], q[..., 1])
    if shape == 'torus':
        return np.hypot(radial - p['major_radius'], q[..., 2]) - p['minor_radius']
    side, cap = radial - p['radius'], np.abs(q[..., 2]) - p['height'] / 2
    return np.hypot(np.maximum(side, 0), np.maximum(cap, 0)) + np.minimum(np.maximum(side, cap), 0)


def _noise(points: np.ndarray, frequency: float, seed: int) -> np.ndarray:
    import numpy as np

    mask = 0xFFFFFFFF
    wrapped = np.remainder(points * frequency, mask + 1)
    cells = wrapped.astype(np.uint64)
    fades = wrapped - cells
    fades = fades * fades * (3 - 2 * fades)
    x, y, z = np.moveaxis(cells, -1, 0)
    u, v, w = np.moveaxis(fades, -1, 0)
    samples = np.zeros(points.shape[:-1], dtype=np.float64)
    for i in (0, 1):
        for j in (0, 1):
            for k in (0, 1):
                code = (((x+i)*0x9E3779B1) ^ ((y+j)*0x85EBCA77) ^ ((z+k)*0xC2B2AE3D) ^ seed) & mask
                code = ((code ^ (code >> 16)) * 0x7FEB352D) & mask
                code = ((code ^ (code >> 15)) * 0x846CA68B) & mask
                value = ((code ^ (code >> 16)).astype(np.float64) * (2. / mask)) - 1.
                samples += value * (u if i else 1-u) * (v if j else 1-v) * (w if k else 1-w)
    return np.clip(samples, -1, 1)


def _evaluate(field: Field, points: np.ndarray) -> np.ndarray:
    import numpy as np

    p = field.parameters
    if field.operation == 'sdf_create':
        return _primitive(p, points)
    if field.operation == 'sdf_combine':
        a, b = (_evaluate(c, points) for c in field.children)
        mode, k = p['mode'], p['k']
        if mode == 'subtract':
            b = -b
        if k <= 0:
            return np.minimum(a, b) if mode == 'union' else np.maximum(a, b)
        h = np.maximum(k - np.abs(a - b), 0) / k
        blend = (k / 4) * h*h
        return np.minimum(a, b) - blend if mode == 'union' else np.maximum(a, b) + blend

    mode, child = p['mode'], field.children[0]
    if mode == 'noise_displace':
        return _evaluate(child, points) + p['amount'] * _noise(points, p['frequency'], p['seed'])
    if mode == 'repeat':
        warped = points.copy()
        for i, period in enumerate(p['period']):
            if period:
                warped[..., i] = np.remainder(points[..., i] + period / 2, period) - period / 2
    else:
        k = math.radians(p['amount'])
        if k == 0:
            return _evaluate(child, points)
        x, y, z = np.moveaxis(points, -1, 0)
        if mode == 'twist':
            sine, cosine = np.sin(k*z), np.cos(k*z)
            warped = np.stack((cosine*x + sine*y, -sine*x + cosine*y, z), axis=-1)
        else:
            radial = np.hypot(k*x, 1 + k*y)
            # Rationalized form of (radial-1)/k avoids cancellation for a mild bend.
            unbent_y = ((k*x)*x + y*(2 + k*y)) / (radial + 1)
            warped = np.stack((np.arctan2(k*x, 1+k*y) / k, unbent_y, z), axis=-1)
    return _evaluate(child, warped)
