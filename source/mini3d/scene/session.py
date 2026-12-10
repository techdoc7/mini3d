"""Registry-backed JSON transactions and non-destructive history."""

from __future__ import annotations

import json
import sys
import threading
from collections.abc import Callable
from dataclasses import replace
from itertools import chain
from pathlib import Path

from mini3d.history.log import MeshCache, OperationLog
from mini3d.limits import DEFAULT_BUDGET, DEFAULT_TIMEOUT, Guard
from mini3d.registry import (
    DEFAULT_UNITS, EXPORT_FORMAT, HELP_TOPIC, HISTORY_ACTIONS, INSPECT_LEVEL, MAX_BATCH, MAX_HISTORY, MAX_LOG_BYTES, MAX_PROFILE_POINTS,
    PREVIEW_FACE_CAP, RENDER_HIGHLIGHT, RENDER_MODES, RENDER_SIZE, RENDER_VIEW, RENDER_WIREFRAME,
    REPAIR_STRATEGY, UNIT_METRES, Schema, canonical_json, prepare_operation, prepare_tool_call,
)
from mini3d.workspace import Workspace
from .inspection import inspection_totals, inspection_warnings
from .model import Scene, changed_names
from .plan import Plan
from .runner import capture_import, execute, export_objects, inspect_objects, render_objects


def _units(value: object) -> str:
    if type(value) is not str or value not in UNIT_METRES:
        raise ValueError(f'Unknown units. Choose from {", ".join(UNIT_METRES)}.')
    return value


def _report(summary: str, hint: str, *, changed: list[str] | None = None, warnings: list[str] | None = None,
            error: str | None = None) -> dict:
    return {'ok': error is None, 'changed': changed or [], 'warnings': warnings or [],
            'errors': [error] if error else [], 'summary': summary, 'next_hint': hint}


class Session:
    """One independent scene with atomic JSON calls. E.g. ``Session().apply_ops([{'op':'create_box','name':'b'}])``."""

    def __init__(self, *, workspace: str | Path = '.', memory_budget_bytes: int = DEFAULT_BUDGET,
                 timeout_seconds: float = DEFAULT_TIMEOUT, cache_entries: int = 8, cache_bytes: int = 32_000_000,
                 preview_face_cap: int = PREVIEW_FACE_CAP) -> None:
        """Configure the host-owned limits and private scratch directory. E.g. ``Session(workspace='.', cache_entries=0)``."""
        self._files = Workspace(workspace)
        self._workspace = self._files.root
        if type(memory_budget_bytes) is not int or not 0 < memory_budget_bytes <= sys.maxsize:
            raise ValueError('Set memory_budget_bytes to a positive, representable byte count.')
        if type(timeout_seconds) not in (int, float) or not 0 < timeout_seconds <= threading.TIMEOUT_MAX:
            raise ValueError('Set timeout_seconds to a positive finite duration within the platform timer range.')
        if any(type(n) is not int or n < 0 for n in (cache_entries, cache_bytes)):
            raise ValueError('Set cache_entries and cache_bytes to nonnegative integers; zero disables the cache.')
        if type(preview_face_cap) is not int or not 0 < preview_face_cap < 2**28:
            raise ValueError('Set preview_face_cap to a positive integer below 2**28.')
        self._budget, self._seconds = memory_budget_bytes, float(timeout_seconds)
        self._preview_face_cap = preview_face_cap
        self._cache = MeshCache(cache_entries, min(cache_bytes, memory_budget_bytes // 8))
        self._scene, self._log = Scene(), OperationLog()
        self._lock = threading.Lock()

    @property
    def scene(self) -> Scene:
        """Get the last published immutable snapshot. E.g. ``session.scene.objects['body'].mesh.volume()``."""
        return self._scene

    def _call(self, action: Callable[[Guard], dict]) -> dict:
        guard = Guard(self._budget, self._seconds)
        try:
            if not self._lock.acquire(timeout=guard.remaining()):
                raise TimeoutError('Timed out waiting for this session. Retry after the current call finishes.')
            try:
                records = chain(self._scene.objects.values(), self._cache.items.values())
                buffers = {id(obj.mesh): obj.shape.nbytes for obj in records}
                profiles = {id(p): 384 * sum(p.lengths) for p in self._scene.profiles.values()}
                fields = {f.key: 512 * f.nodes for f in self._scene.sdfs.values()}
                guard.retained_bytes = sum(buffers.values()) + sum(profiles.values()) + sum(fields.values()) + sum(map(len, self._log.entries))
                guard.require(0)
                return action(guard)
            finally:
                self._lock.release()
        except (ValueError, TimeoutError, MemoryError, OverflowError) as exc:
            error = str(exc) or 'Allocation failed. Reduce tessellation or increase memory_budget_bytes.'
            return _report('Call failed; scene and history kept.', 'Correct the reported cause and retry.', error=error)
        except OSError as exc:
            return _report('Call failed; scene and history kept.', 'Check the workspace and retry.',
                           error=f'Workspace or worker I/O failed: {exc}. Check paths, permissions, and free space.')

    def _plan(self, base: Scene, *, cached: bool) -> Plan:
        known = dict(self._cache.items) if cached else {}
        if cached:
            known.update((obj.shape.key, obj) for obj in self._scene.objects.values())
        return Plan(base, known)

    def _finish(self, base: Scene, plan: Plan, log: OperationLog, guard: Guard, verb: str, *, reset: bool = False,
                repair_targets: tuple[str, ...] = (), import_peak: int = 0) -> dict:
        made, peak = execute(plan, guard, self._workspace)
        names = sum(map(len, (self._scene.objects, self._scene.groups, self._scene.profiles, self._scene.sdfs,
                              plan.objects, plan.groups, plan.profiles, plan.sdfs)))
        guard.require(1024 * (names + len(plan.available) + len(made)))
        available = plan.available | made
        objects = {}
        for name, shape in plan.objects.items():
            obj, material = available[shape.key], plan.materials.get(name)
            objects[name] = obj if material == obj.material else replace(obj, material=material)
        scene = Scene(base.units, objects, plan.groups, plan.profiles, plan.sdfs)
        detail, warnings = scene._validation()
        if plan.subdivision_levels:
            growth = ', '.join(f'{4**level}x at {level} level(s)' for level in sorted(plan.subdivision_levels))
            warnings.append(f'Loop subdivision multiplies faces by 4 per level ({growth}). Check the new silhouette and face count.')
        result = _report(f'{verb} at step {log.step}/{len(log.entries)}. {detail}',
                         'Check the affected objects before adding the next feature.',
                         changed=changed_names(self._scene, scene), warnings=warnings)
        result.update(step=log.step, worker_peak_bytes=max(peak, import_peak))
        if repair_targets:
            repairs = {name: json.loads(scene.objects[name].repair_data) for name in repair_targets}
            changes = sorted(name for name, report in repairs.items() if report['changed'])
            result.update(repairs=repairs, changed=changes, next_hint='Reinspect the repaired target at full level.')
            if not changes:
                result.update(step=self._log.step, summary=f'No geometry changes. {detail}')
                guard.require(0)
                return result
        cache = MeshCache(self._cache.capacity, self._cache.byte_limit) if reset else self._cache
        cache = cache.updated(available[key] for key in plan.recent if key in available)
        guard.require(0)
        self._scene, self._log, self._cache = scene, log, cache
        return result

    def _append(self, ops: object, guard: Guard, *, replace: bool = False, units: str = DEFAULT_UNITS,
                repair_targets: tuple[str, ...] = ()) -> dict:
        minimum, limit = (0, MAX_HISTORY) if replace else (1, MAX_BATCH)
        if type(ops) is not list or not minimum <= len(ops) <= limit:
            raise ValueError(f'Expected a JSON array of {minimum} to {limit} operations. Split larger batches.')
        base, log = (Scene(_units(units)), OperationLog()) if replace else (self._scene, self._log)
        if log.step + len(ops) > MAX_HISTORY:
            raise ValueError(f'History exceeds {MAX_HISTORY} operations. Save the log and start a new scene.')
        plan = self._plan(base, cached=not replace)
        added = []
        backends = []
        import_peak = 0
        size = sum(map(len, log.entries[:log.step]))
        for i, raw in enumerate(tuple(ops)):
            guard.require(2_000_000)
            try:
                if type(raw) is dict and type(raw.get('op')) is str and raw['op'] == 'create_mesh':
                    guard.require(20_000_000)  # bounded copies of coordinate and index rows plus canonical JSON
                item = prepare_operation(raw)
                if item['op'] == 'import_mesh':
                    if item['path'] is not None:
                        plan._free(item['name'])
                        snapshot, peak = capture_import(item, base.units, guard, self._files)
                        import_peak = max(import_peak, peak)
                        item = prepare_operation({'op': 'import_mesh', 'name': item['name'], 'snapshot': snapshot})
                    guard.require(4 * len(item['snapshot']['data']) + 512_000)
                elif item['op'] == 'boolean':
                    from mini3d.core.boolean import resolve_backend

                    item['backend'] = resolve_backend(item['backend'])
                    backends.append({'index': i, 'backend': item['backend']})
                entry = canonical_json(item)
                size += len(entry)
                if size > MAX_LOG_BYTES:
                    raise ValueError('Operation log exceeds 8 MB. Save the log and start a new scene.')
                self._plan_item(plan, item, i, guard)
                added.append(entry)
            except ValueError as exc:
                raise ValueError(f'ops[{i}]: {exc}') from exc
        verb = 'Repaired' if repair_targets else 'Replayed' if replace else 'Applied'
        result = self._finish(base, plan, log.append(added), guard, verb, reset=replace,
                              repair_targets=repair_targets, import_peak=import_peak)
        if backends:
            result['boolean_backends'] = backends
        return result

    def apply_ops(self, ops: list[Schema]) -> dict:
        """Atomically execute a JSON batch. E.g. ``session.apply_ops([{'op':'create_box','name':'base'}])``."""
        return self._call(lambda guard: self._append(ops, guard))

    def run_file(self, path: str, *, units: str = DEFAULT_UNITS) -> dict:
        """Load and replay a workspace JSON operation array. E.g. ``session.run_file('ops.json', units='cm')``."""
        return self._call(lambda guard: self._append(self._files.read_json(path, guard), guard, replace=True, units=units))

    def inspect(self, target: str | None = None, level: str = INSPECT_LEVEL) -> dict:
        """Measure an object, group or the entire scene. E.g. ``session.inspect('body', level='full')``."""
        def handle(guard: Guard) -> dict:
            args = prepare_tool_call('inspect', {'target': target, 'level': level})
            selected = args['target']
            profile_names = [name for name in self._scene.profiles if selected is None or name == selected]
            sdf_names = [name for name in self._scene.sdfs if selected is None or name == selected]
            names = () if selected in self._scene.profiles or selected in self._scene.sdfs else self._scene._select(selected)
            guard.require(32_768 * len(names) + 1024 * (len(profile_names) + len(sdf_names)))
            objects = {name: self._scene.objects[name] for name in names}
            try:
                reports, peak = inspect_objects(objects, args['level'], guard, self._workspace)
            except MemoryError as exc:
                raise MemoryError(f'{exc} Inspect one object at a time or use summary level.') from exc
            data = inspection_totals(reports)
            for entry in data['objects']:
                material = objects[entry['name']].material
                entry['material'] = material.as_dict() if material is not None else None
            count = data['issue_count']
            watertight = 'yes' if data['watertight'] else 'no'
            if (profile_names or sdf_names) and not names:
                summary = f'Inspected {len(profile_names)} profile(s) and {len(sdf_names)} SDF(s); no mesh yet.'
            else:
                summary = f"Inspected {len(names)} {'mesh' if len(names) == 1 else 'meshes'}, {data['faces']} triangles; watertight: {watertight}; {count} findings."
            if sdf_names and not names:
                hint = 'Use sdf_to_mesh to sample the field and inspect the resulting mesh.'
            elif profile_names and not names:
                hint = 'Extrude, revolve, loft or sweep a profile to inspect its mesh.'
            elif level == 'summary':
                hint = 'Use full inspection for spatial checks.'
            else:
                hint = 'Review located findings; use repair for local mesh defects.' if count else 'Review check coverage before export.'
            result = _report(summary, hint, warnings=inspection_warnings(reports))
            groups = {name: list(members) for name, members in self._scene.groups.items()
                      if target is None or name == target}
            result.update(data, groups=groups, units=self._scene.units, level=level, worker_peak_bytes=peak)
            result['profiles'], result['sdfs'] = [], []
            for name in profile_names:
                profile = self._scene.profiles[name]
                result['profiles'].append({'name': name, 'bbox': [list(p) for p in profile.bounds], 'area': profile.area,
                                           'vertices': sum(profile.lengths), 'holes': len(profile.loops) - 1})
            for name in sdf_names:
                field = self._scene.sdfs[name]
                bbox = field.bounds()
                result['sdfs'].append({'name': name, 'bbox': [list(p) for p in bbox] if bbox is not None else None,
                                       'nodes': field.nodes, 'depth': field.depth})
            guard.require(0)
            return result
        return self._call(handle)

    def repair(self, target: str, strategy: str = REPAIR_STRATEGY) -> dict:
        """Clean local defects and record one reversible edit. E.g. ``session.repair('body')``."""
        def handle(guard: Guard) -> dict:
            args = prepare_tool_call('repair', {'target': target, 'strategy': strategy})
            names = self._scene._select(args['target'])
            return self._append([{'op': 'repair', **args}], guard, repair_targets=names)
        return self._call(handle)

    def render(self, views: str = RENDER_VIEW, wireframe: bool = RENDER_WIREFRAME, section: dict | None = None,
               focus: str | dict | None = None, size: int = RENDER_SIZE, highlight_issues: bool = RENDER_HIGHLIGHT,
               *, mode: str = RENDER_MODES[0]) -> dict:
        """Return a PNG as base64 plus source measurements. E.g. ``session.render('top', mode='normals')``."""
        def handle(guard: Guard) -> dict:
            from base64 import b64encode

            options = prepare_tool_call('render', {'views': views, 'wireframe': wireframe, 'section': section,
                'focus': focus, 'size': size, 'highlight_issues': highlight_issues, 'mode': mode})
            target = options['focus']
            names = self._scene._select(target if type(target) is str else None)
            objects = {name: self._scene.objects[name] for name in names}
            try:
                png, info, peak = render_objects(objects, options, self._preview_face_cap, guard, self._workspace)
            except MemoryError as exc:
                raise MemoryError(f'{exc} Try a smaller image, an object focus, or highlight_issues=false.') from exc
            units = self._scene.units
            bounds = 'none' if info['bbox'] is None else ' to '.join(
                '(' + ', '.join(f'{x:.4g}' for x in point) + ')' for point in info['bbox']) + f' {units}'
            volume = 'unknown' if info['volume'] is None else f"{info['volume']:.5g} {units}³"
            closed = 'yes' if info['watertight'] else 'no'
            lod = f"preview LOD ({info['preview_faces']:,} faces)" if info['preview_lod'] else 'full detail'
            views_text = '1 view' if len(info['views']) == 1 else f"{len(info['views'])} views"
            summary = (f"{views_text}, {info['faces']:,} faces; bbox {bounds}; volume {volume}; "
                       f"watertight: {closed}; {info['issue_count']:,} findings; {lod}.")
            result = _report(summary, 'Use inspect(level="full") for detailed findings and check coverage.',
                             warnings=info.pop('warnings'))
            result.update(info, image={'mime_type': 'image/png', 'data': b64encode(png).decode('ascii')},
                          units=units, worker_peak_bytes=peak)
            guard.require(0)
            return result
        return self._call(handle)

    def export(self, *, path: str, format: str = EXPORT_FORMAT, target: str | None = None) -> dict:
        """Validate and save meshes inside the workspace. E.g. ``session.export(path='block.glb', target='block')``."""
        def handle(guard: Guard) -> dict:
            args = prepare_tool_call('export', {'path': path, 'format': format, 'target': target})
            objects = {name: self._scene.objects[name] for name in self._scene._select(args['target'])}
            info = export_objects(objects, args['format'], args['path'], self._scene.units, guard, self._files)
            result = _report(f"Exported {info['faces']:,} triangles to {path!r} ({info['bytes']:,} bytes).",
                             'Review any validation warnings before using the mesh.', warnings=info.pop('warnings'))
            result.update(info, units=self._scene.units)
            return result
        return self._call(handle)

    def help(self, topic: str | None = None) -> dict:
        """Read bundled docs and generated schemas. E.g. ``session.help('op:create_sphere')``."""
        def handle(guard: Guard) -> dict:
            from mini3d.reference import help_text

            args = prepare_tool_call('help', {'topic': topic})
            selected = args['topic'] or HELP_TOPIC
            guard.require(2_000_000)
            document = help_text(selected)
            result = _report(f'Help: {selected}.', 'Use help("ops") to browse edits or help("tool:<name>") for call arguments.')
            result.update(topic=selected, documentation=document)
            guard.require(0)
            return result
        return self._call(handle)

    def replay(self, ops: list[Schema], *, units: str = DEFAULT_UNITS) -> dict:
        """Replace the scene by replaying a complete JSON operation list. E.g. ``other.replay(log['ops'], units=log['units'])``."""
        return self._call(lambda guard: self._append(ops, guard, replace=True, units=units))

    def new_scene(self, units: str = DEFAULT_UNITS) -> dict:
        """Clear objects, groups, history and cache. E.g. ``session.new_scene('cm')``."""
        def reset(guard: Guard) -> dict:
            base = Scene(_units(units))
            return self._finish(base, Plan(base, {}), OperationLog(), guard, 'Reset', reset=True)
        return self._call(reset)

    @staticmethod
    def _plan_item(plan: Plan, item: Schema, index: int, guard: Guard) -> None:
        members = plan.groups.get(item.get('target'), ())
        reserve = 512_000 + 4096 * len(members)
        if item['op'] in ('rename', 'delete'):
            reserve += sum(128 + 16 * len(group) for group in plan.groups.values())
        if item['op'] == 'create_polygon_profile':
            count = min(MAX_PROFILE_POINTS, len(item['points']) + sum(map(len, item['holes'])))
            reserve += 96 * count**2
        if item['op'] == 'import_mesh':
            reserve += 4 * len(item['snapshot']['data'])
        guard.require(reserve)
        plan.apply(item, index)

    def _seek(self, step: int | None, guard: Guard, *, fresh: bool = False) -> dict:
        if type(step) is not int or not 0 <= step <= len(self._log.entries):
            raise ValueError(f'History step is out of range. Choose an integer from 0 to {len(self._log.entries)}.')
        base = Scene(self._scene.units)
        plan = self._plan(base, cached=not fresh)
        for i, entry in enumerate(self._log.entries[:step]):
            guard.require(512_000 + 8 * len(entry))
            self._plan_item(plan, json.loads(entry), i, guard)
        if not fresh:
            plan.prune_for_restore()
        return self._finish(base, plan, OperationLog(self._log.entries, step), guard, 'Rebuilt' if fresh else 'Restored')

    def rebuild(self) -> dict:
        """Recompute the active prefix without any mesh cache hits. E.g. ``session.rebuild()`` after undo."""
        return self._call(lambda guard: self._seek(self._log.step, guard, fresh=True))

    def history(self, action: str = HISTORY_ACTIONS[0], step: int | None = None) -> dict:
        """List, undo, redo or seek to an operation count. E.g. ``session.history('goto', 0)`` keeps the redo tail."""
        def handle(guard: Guard) -> dict:
            if type(action) is not str or action not in HISTORY_ACTIONS:
                raise ValueError('Unknown history action. Choose list, undo, redo, or goto.')
            if action != 'goto' and step is not None:
                raise ValueError('Only goto accepts a step. Omit step for list, undo, and redo.')
            if action == 'list':
                guard.require(sum(map(len, self._log.entries)) * 32)
                entries = []
                for entry in self._log.entries:
                    guard.remaining()
                    entries.append(json.loads(entry))
                result = _report(f'History step {self._log.step}/{len(entries)}.', 'Use goto with a step from this log.')
                result.update(step=self._log.step, total=len(entries), units=self._scene.units, ops=entries,
                              cache={'entries': len(self._cache.items), 'bytes': self._cache.nbytes})
                guard.require(0)
                return result
            if action == 'goto':
                return self._seek(step, guard)
            return self._seek(self._log.step + (1 if action == 'redo' else -1), guard)
        return self._call(handle)
