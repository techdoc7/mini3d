"""Resolve names and geometry dependencies before allocating any mesh buffers."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

from mini3d import registry
from mini3d.core import Profile, create_polygon_profile
from mini3d.core.profile_solids import section_bounds
from mini3d.material import Material
from mini3d.registry import REGISTRY, Schema, canonical_json
from mini3d.sdf import Field, sdf_combine, sdf_create, sdf_domain
from mini3d.sdf.meshing import _check_grid, _dimensions as _sdf_dimensions, mesh_capacity
from .model import Scene, SceneObject, Shape


def _dimensions(op: str, args: Schema) -> tuple[int, int]:
    if op == 'create_box':
        return 8, 12
    if op == 'create_plane':
        return 4, 2
    if op == 'create_mesh':
        return len(args['vertices']), len(args['faces'])
    n = args['segments']
    if op == 'create_cone':
        return n + 2, 2 * n
    if op == 'create_cylinder':
        return 2 * n + 2, 4 * n
    if op == 'create_sphere':
        belt = n * (args['rings'] - 1)
        return belt + 2, 2 * belt
    if op == 'create_torus':
        return n * args['sides'], 2 * n * args['sides']
    raise ValueError(f'No memory estimate for {op!r}. Choose a supported primitive.')


@dataclass(frozen=True, slots=True)
class Job:
    """One unique mesh computation. E.g. ``job.shape.faces`` bounds the output triangle count."""

    shape: Shape
    op: str
    args: Schema
    sources: tuple[str, ...]
    index: int


class Plan:
    """Transaction-local name tables and ordered jobs. E.g. ``Plan(Scene(), {})``."""

    def __init__(self, base: Scene, available: dict[str, SceneObject]) -> None:
        """Seed names from a snapshot. E.g. ``Plan(session.scene, {}).groups``."""
        self.objects = {name: obj.shape for name, obj in base.objects.items()}
        self.materials = {name: obj.material for name, obj in base.objects.items() if obj.material is not None}
        self.groups = dict(base.groups)
        self.profiles = dict(base.profiles)
        self.sdfs = dict(base.sdfs)
        self.field_recipes: dict[str, Field] = {}
        self.available = available
        self.jobs: dict[str, Job] = {}
        self.recent: dict[str, None] = {}
        self.subdivision_levels: set[int] = set()

    def prune_for_restore(self) -> None:
        """Skip validated history jobs unreachable from the cursor. E.g. ``plan.prune_for_restore()`` before undo."""
        needed = {shape.key for shape in self.objects.values()}
        for key in reversed(tuple(self.jobs)):
            job = self.jobs[key]
            if key not in needed:
                del self.jobs[key]
            else:
                needed.update(job.sources)

    def _free(self, name: str) -> None:
        if name in self.objects or name in self.groups or name in self.profiles or name in self.sdfs:
            raise ValueError(f'Name {name!r} is already in use. Choose an unused name or rename the existing item.')

    def _profile(self, name: str) -> Profile:
        if name not in self.profiles:
            raise ValueError(f'Missing profile {name!r}. Create it with create_polygon_profile first.')
        return self.profiles[name]

    def _sdf(self, name: str) -> Field:
        if name not in self.sdfs:
            raise ValueError(f'Missing SDF {name!r}. Create it with sdf_create first.')
        return self.sdfs[name]

    def _table(self, name: str) -> dict:
        for table in (self.objects, self.groups, self.profiles, self.sdfs):
            if name in table:
                return table
        raise ValueError(f'Missing target {name!r}. Create it first or select an existing name.')

    def _profile_input(self, op: str, args: Schema) -> Schema:
        if op != 'loft':
            return {**args, 'profile': self._profile(args['profile']).as_args()}
        sections = [(self._profile(s['profile']), s['z']) for s in args['sections']]
        if any(p.lengths != sections[0][0].lengths for p, _ in sections):
            raise ValueError('Loft needs matching loop and vertex counts in every section.')
        if any(a[1] >= b[1] for a, b in zip(sections, sections[1:])):
            raise ValueError('Loft needs strictly increasing Z heights.')
        return {'sections': [(p.as_args(), z) for p, z in sections]}

    def _shape(self, op: str, args: Schema, sources: tuple[Shape, ...], index: int) -> Shape:
        if REGISTRY[op]['kind'] == 'modifier':
            original = sources[0]
            if not original.faces or (op == 'subdivide' and not args['levels']):
                return original
            if op == 'simplify' and registry.simplification_goal(original.faces, args['target_faces'], args['ratio']) == original.faces:
                return original
        parents = tuple(s.key for s in sources)
        key = hashlib.sha256(canonical_json([op, args, parents])).hexdigest()
        self.recent.pop(key, None)
        self.recent[key] = None
        if key in self.available:
            return self.available[key].shape
        if key not in self.jobs:
            counts, exact = _bounds(op, args, sources)
            self.jobs[key] = Job(Shape(key, *counts, exact=exact), op, args, parents, index)
        return self.jobs[key].shape

    def apply(self, item: Schema, index: int) -> None:
        """Plan a registry-validated operation. E.g. ``plan.apply(prepare_operation(op), 0)``."""
        op = item['op']
        kind = REGISTRY[op]['kind']
        name, target = item.get('name'), item.get('target')
        args = {k: v for k, v in item.items() if k not in ('op', 'name', 'target', 'other')}
        if target is not None:
            source = self._table(target)
        if kind in ('primitive', 'mesh'):
            self._free(name)
            self.objects[name] = self._shape(op, args, (), index)
        elif kind == 'import':
            self._free(name)
            snapshot = args['snapshot']
            self.objects[name] = self._shape(op, {k: snapshot[k] for k in ('vertex_count', 'face_count', 'data')}, (), index)
            if (material := snapshot.get('material')) is not None:
                self.materials[name] = Material(**material)
        elif kind == 'material':
            if source is not self.objects and source is not self.groups:
                raise ValueError('Only mesh objects and groups can have materials. Convert the target to a mesh first.')
            material = args['material']
            if material is None:
                for member in self.groups.get(target, (target,)):
                    self.materials.pop(member, None)
            else:
                paint = Material(**material)
                for member in self.groups.get(target, (target,)):
                    self.materials[member] = paint
        elif kind == 'profile':
            self._free(name)
            self.profiles[name] = create_polygon_profile(**args)
        elif kind == 'profile_mesh':
            self._free(name)
            self.objects[name] = self._shape(op, self._profile_input(op, args), (), index)
        elif kind == 'sdf_create':
            self._free(name)
            self.sdfs[name] = sdf_create(**args)
        elif kind == 'sdf_edit':
            field = self._sdf(target)
            self.sdfs[target] = (sdf_combine(field, self._sdf(item['other']), **args) if op == 'sdf_combine'
                                 else sdf_domain(field, **args))
        elif kind == 'sdf_mesh':
            self._free(name)
            field = self._sdf(args['field'])
            _check_grid(field, _sdf_dimensions(args['resolution']), args['chunk_size'], args['bounds'])
            self.field_recipes[field.key] = field
            self.objects[name] = self._shape(op, {**args, 'field': field.key}, (), index)
        elif kind in ('transform', 'repair', 'mirror', 'array', 'bevel', 'modifier'):
            if target in self.profiles:
                raise ValueError(f'{target!r} is a 2D profile. Use a profile modeling operation before {op}.')
            if target in self.sdfs:
                raise ValueError(f'{target!r} is an implicit field. Use sdf_to_mesh before {op}.')
            for member in self.groups.get(target, (target,)):
                self.objects[member] = self._shape(op, args, (self.objects[member],), index)
            if op == 'subdivide' and args['levels']:
                self.subdivision_levels.add(args['levels'])
        elif kind == 'boolean':
            other = item['other']
            if target not in self.objects or other not in self.objects:
                raise ValueError(f'Boolean requires two existing mesh objects. Check {target!r} and {other!r}.')
            self.objects[target] = self._shape(op, args, (self.objects[target], self.objects[other]), index)
        elif kind == 'group':
            if name not in self.groups:
                self._free(name)
            for member in item['members']:
                if member not in self.objects:
                    raise ValueError(f'Invalid member {member!r}. Group existing mesh objects only.')
            self.groups[name] = tuple(item['members'])
        elif kind == 'duplicate':
            self._free(name)
            if target in self.groups:
                raise ValueError(f'{target!r} is a group. Duplicate its individual mesh objects instead.')
            source[name] = source[target]
            if target in self.materials:
                self.materials[name] = self.materials[target]
        elif kind in ('delete', 'rename'):
            if kind == 'rename':
                self._free(name)
            value = source.pop(target)
            if name is not None:
                source[name] = value
            if source is self.objects:
                material = self.materials.pop(target, None)
                if name is not None and material is not None:
                    self.materials[name] = material
                for group, members in list(self.groups.items()):
                    if target in members:
                        replaced = tuple(name if m == target else m for m in members if m != target or name is not None)
                        if replaced:
                            self.groups[group] = replaced
                        else:
                            del self.groups[group]
        else:
            raise ValueError(f'Unsupported operation {op!r}. Choose a registered scene operation.')


def _bounds(op: str, args: Schema, sources: tuple[Shape, ...]) -> tuple[tuple[int, int], bool]:
    if not sources:
        if REGISTRY[op]['kind'] == 'profile_mesh':
            return _profile_bounds(op, args)
        if op == 'sdf_to_mesh':
            return mesh_capacity(args['resolution']), False
        if op == 'import_mesh':
            return (args['vertex_count'], args['face_count']), True
        return _dimensions(op, args), True
    source = sources[0]
    if REGISTRY[op]['kind'] == 'modifier':
        return _modifier_bounds(op, args, source)
    if op == 'repair':
        # Caps reuse vertex-disjoint boundary loops, each adding fewer triangles than ring vertices.
        return (source.vertices, source.faces + source.vertices), False
    if op == 'array':
        copies = registry.array_copy_count(args['pattern'], args['count'])
        vertices, faces = source.vertices * copies, source.faces * copies
        limit = registry.MAX_ARRAY_ELEMENTS
        if source.exact and max(vertices, faces) > limit:
            raise ValueError(f'Array exceeds {limit:,} vertices or faces. Reduce count or tessellation.')
        return (min(vertices, limit), min(faces, limit)), source.exact
    if op == 'boolean':
        native = args['backend'] == 'manifold3d'
        input_cap = registry.FAST_INPUT_FACES if native else registry.BUILTIN_INPUT_FACES
        output_cap = registry.FAST_OUTPUT_FACES if native else registry.BUILTIN_OUTPUT_FACES
        if sum(s.faces for s in sources if s.exact) > input_cap:
            raise ValueError(f'Boolean exceeds the {args["backend"]} input limit of {input_cap:,} triangles. '
                             'Reduce tessellation or use mini3d[fast] for larger operands.')
        # This per-edit output reserve is a resource bound, not a prediction of fragmentation.
        cap = min(output_cap, max(registry.BOOLEAN_MIN_RESERVE, registry.BOOLEAN_GROWTH_RESERVE * sum(s.faces for s in sources)))
        return (cap, cap), False
    if op == 'bevel':
        limit = registry.MAX_BEVEL_INPUT_FACES
        if source.exact and source.faces > limit:
            raise ValueError(f'Bevel exceeds the input limit of {limit:,} triangles. Use a simpler convex input.')
        cap = min(registry.MAX_BEVEL_OUTPUT_FACES, 64 * source.faces + 128)
        return (cap, cap), False
    return (source.vertices, source.faces), source.exact


def _modifier_bounds(op: str, args: Schema, source: Shape) -> tuple[tuple[int, int], bool]:
    nv, nf = source.vertices, source.faces
    limit = registry.MAX_MODIFIER_ELEMENTS
    if source.exact and max(nv, nf) > limit:
        raise ValueError(f'{op} input exceeds {limit:,} vertices or triangles. Split the mesh or reduce its source tessellation.')
    if op == 'simplify':
        goal = registry.simplification_goal(nf, args['target_faces'], args['ratio'])
        return (min(nv, limit), min(goal, limit)), source.exact and goal == nf
    if op == 'subdivide' and args['levels']:
        # E <= 3F initially. Each step splits every edge and adds three internal edges per face.
        edges = 3 * nf
        for _ in range(args['levels']):
            nv, edges, nf = nv + edges, 2*edges + 3*nf, 4*nf
        if source.exact and nf > limit:
            raise ValueError(f'Subdivision grows to {nf:,} triangles (4 per face per level); limit {limit:,}. '
                             'Use fewer levels or simplify first.')
        return (min(nv, limit), min(nf, limit)), False
    return (min(nv, limit), min(nf, limit)), source.exact


def _profile_bounds(op: str, args: Schema) -> tuple[tuple[int, int], bool]:
    data = args['sections'][0][0] if op == 'loft' else args['profile']
    lengths = tuple(map(len, (data['points'], *data['holes'])))
    if op == 'extrude_profile':
        return section_bounds(lengths, 2), True
    if op == 'loft':
        return section_bounds(lengths, len(args['sections'])), True
    if op == 'revolve_profile':
        closed = args['angle'] == 360
        return section_bounds(lengths, args['segments'] + (not closed), closed=closed), False
    path, closed = args['path'], args['closed']
    stations = len(path) - (closed and path[0] == path[-1])
    if closed and stations < 3:
        raise ValueError('Closed sweep needs at least three distinct stations.')
    return section_bounds(lengths, stations, closed=closed), True
