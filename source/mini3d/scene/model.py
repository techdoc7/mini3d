"""Published scenes contain immutable meshes; a transaction replaces the whole scene reference."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

from mini3d.core import Mesh, Profile
from mini3d.material import Material
from mini3d.registry import DEFAULT_UNITS
from mini3d.sdf import Field


@dataclass(frozen=True, slots=True)
class Shape:
    """A geometry digest and buffer dimensions or preflight bounds. E.g. ``shape.nbytes``."""

    key: str
    vertices: int
    faces: int
    exact: bool = True

    @property
    def nbytes(self) -> int:
        """Return mesh payload bytes. E.g. a box has ``12 * (8 + 12)`` bytes."""
        return 12 * (self.vertices + self.faces)


@dataclass(frozen=True, slots=True)
class SceneObject:
    """Geometry shared by independently named instances. E.g. ``scene.objects['leg'].mesh``."""

    shape: Shape
    mesh: Mesh
    boundary_edges: int
    non_manifold_edges: int
    degenerate_faces: int = 0
    duplicate_faces: int = 0
    inconsistent_winding: int = 0
    repair_data: bytes = b''
    material: Material | None = None

    def _issues(self) -> dict[str, int]:
        return {name: count for name, count in (
            ('boundary edges', self.boundary_edges), ('non-manifold edges', self.non_manifold_edges),
            ('degenerate faces', self.degenerate_faces), ('duplicate faces', self.duplicate_faces),
            ('winding conflicts', self.inconsistent_winding), ('empty mesh', int(not self.shape.faces)),
        ) if count}


@dataclass(frozen=True, slots=True, init=False)
class Scene:
    """Read-only snapshot. E.g. ``session.scene.groups['frame']`` returns an ordered tuple of names."""

    units: str
    objects: Mapping[str, SceneObject]
    groups: Mapping[str, tuple[str, ...]]
    profiles: Mapping[str, Profile]
    sdfs: Mapping[str, Field]

    def __init__(self, units: str = DEFAULT_UNITS, objects: Mapping[str, SceneObject] | None = None,
                 groups: Mapping[str, tuple[str, ...]] | None = None, profiles: Mapping[str, Profile] | None = None,
                 sdfs: Mapping[str, Field] | None = None) -> None:
        """Freeze the scene's name tables. E.g. ``Scene('mm')`` is empty."""
        object.__setattr__(self, 'units', units)
        object.__setattr__(self, 'objects', MappingProxyType(dict(objects or {})))
        object.__setattr__(self, 'groups', MappingProxyType({k: tuple(v) for k, v in (groups or {}).items()}))
        object.__setattr__(self, 'profiles', MappingProxyType(dict(profiles or {})))
        object.__setattr__(self, 'sdfs', MappingProxyType(dict(sdfs or {})))

    def _validation(self) -> tuple[str, list[str]]:
        triangles = sum(obj.shape.faces for obj in self.objects.values())
        affected = [(name, issues) for name, obj in self.objects.items() if (issues := obj._issues())]
        warnings = [f'{name!r}: ' + ', '.join(f'{count} {label}' for label, count in issues.items()) + '.'
                    for name, issues in affected[:8]]
        if len(affected) > 8:
            warnings.append(f'{len(affected) - 8} more objects have edge issues.')
        counts = ((len(self.objects), 'object'), (len(self.groups), 'group'), (triangles, 'triangle'))
        if self.profiles:
            counts += ((len(self.profiles), 'profile'),)
        if self.sdfs:
            counts += ((len(self.sdfs), 'SDF'),)
        totals = ', '.join(f'{n} {label}{"" if n == 1 else "s"}' for n, label in counts)
        return f'{totals}; basic check: {len(affected)} affected.', warnings

    def _select(self, target: str | None) -> tuple[str, ...]:
        if target is None:
            return tuple(self.objects)
        if target in self.objects:
            return (target,)
        if target in self.groups:
            return self.groups[target]
        if target in self.profiles:
            raise ValueError(f'{target!r} is a 2D profile. Extrude, revolve, loft or sweep it before rendering or exporting.')
        if target in self.sdfs:
            raise ValueError(f'{target!r} is an implicit field. Use sdf_to_mesh before rendering or exporting it.')
        raise ValueError(f'Missing target {target!r}. Choose an existing object or group name.')


def changed_names(before: Scene, after: Scene) -> list[str]:
    """List net name, geometry, material or membership changes. E.g. ``changed_names(Scene(), Scene()) == []``."""
    old = {name: (obj.shape.key, obj.material) for name, obj in before.objects.items()} | dict(before.groups) | dict(before.profiles)
    new = {name: (obj.shape.key, obj.material) for name, obj in after.objects.items()} | dict(after.groups) | dict(after.profiles)
    old.update((name, field.key) for name, field in before.sdfs.items())
    new.update((name, field.key) for name, field in after.sdfs.items())
    if before.units != after.units:
        return sorted(old.keys() | new.keys())
    return sorted(name for name in old.keys() | new.keys() if old.get(name) != new.get(name))
