"""Preflight, run, and collect one bounded geometry transaction."""

from __future__ import annotations

import struct
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path, PurePosixPath
from typing import BinaryIO, TYPE_CHECKING

from mini3d.jsonio import JSON_HEAP_FACTOR
from mini3d.limits import Guard
from mini3d.registry import (
    GRID_ASSIGNMENTS, IMPORT_FORMATS, MAX_GLB_JSON_BYTES, MAX_IMPORT_ELEMENTS, MAX_IMPORT_FILE_BYTES,
    MAX_IMPORT_MESH_BYTES, REGISTRY, RENDER_AA_VIEWPORT, UNIT_METRES, canonical_json,
)
from mini3d.sdf import Field
from mini3d.sdf.field import _pack
from mini3d.sdf.meshing import _brick_bytes
from mini3d.workspace import Workspace
from .model import SceneObject, Shape
from .plan import Job, Plan
from .wire import MAX_REQUEST_BYTES, read_exact, read_mesh, read_record, write_record

if TYPE_CHECKING:
    import subprocess


def _worker_bytes(jobs: list[Job], inputs: dict[str, SceneObject], fields: dict[str, Field]) -> int:
    # Count each source until its last consumer, instead of reserving the entire edit history.
    sizes = {k: v.shape.nbytes for k, v in inputs.items()}
    last = {key: i for i, job in enumerate(jobs) for key in job.sources}
    live = sum(sizes.values())
    peak = live + 3 * max(sizes.values(), default=0)
    for i, job in enumerate(jobs):
        shape = job.shape
        # Float64 grids, face construction, sorted edge keys, and the bounded float64 triangle batch.
        scratch = 192 * shape.vertices + 160 * shape.faces + 320 * min(32768, shape.faces)
        if job.op == 'repair':
            scratch += 640 * shape.vertices + 480 * shape.faces
        if job.op == 'boolean':
            scratch += 48_000_000 + 512 * shape.faces
        if job.op == 'bevel':
            scratch += 32_000_000 + 420 * shape.faces
        if REGISTRY[job.op]['kind'] == 'modifier':
            # Adjacency and shell checks use source buffers, even for a tiny simplify target.
            multiplier = 64 if job.op == 'simplify' else 40
            scratch += multiplier * sizes[job.sources[0]]
        if REGISTRY[job.op]['kind'] == 'profile_mesh':
            scratch += 96 * max(_outline_points(p) for p in _outlines(job))**2
        if job.op == 'sdf_to_mesh':
            args = job.args
            scratch += _brick_bytes(args['resolution'], args['chunk_size'], fields[args['field']].depth)
            # Sorting integer seam IDs and validating the completed mesh both need temporary buffers.
            scratch += 192 * shape.vertices + 320 * shape.faces
        peak = max(peak, live + scratch)
        if shape.key in last:
            sizes[shape.key] = shape.nbytes
            live += shape.nbytes
        for key in dict.fromkeys(job.sources):
            if last[key] == i:
                live -= sizes.pop(key)
    inline_json = sum(384 * (job.shape.vertices + job.shape.faces) for job in jobs if job.op == 'create_mesh')
    snapshots = sum(len(job.args['data']) for job in jobs if job.op == 'import_mesh')
    return 64_000_000 + peak + inline_json + 4 * snapshots + 4096 * len(jobs)


def _outlines(job: Job) -> list[dict]:
    return [profile for profile, _ in job.args['sections']] if job.op == 'loft' else [job.args['profile']]


def _outline_points(profile: dict) -> int:
    return len(profile['points']) + sum(map(len, profile['holes']))


def _profile_wire_bytes(jobs: list[Job]) -> int:
    return sum(64 * _outline_points(profile) + 256 for job in jobs if REGISTRY[job.op]['kind'] == 'profile_mesh'
               for profile in _outlines(job))


def _wait(process: subprocess.Popen, guard: Guard) -> None:
    import subprocess

    try:
        process.wait(timeout=guard.remaining())
    except subprocess.TimeoutExpired as exc:
        raise TimeoutError('Geometry worker timed out. Split the batch, reduce tessellation, or raise timeout_seconds.') from exc
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()


@contextmanager
def _worker(header: dict, inputs: dict[str, SceneObject], guard: Guard, workspace: Path,
            work_bytes: int, load_bytes: int, *, payload: bytes = b'') -> Iterator[BinaryIO]:
    import importlib.metadata
    import os
    import subprocess
    import tempfile

    slack = 8_000_000 + 4096 * len(header.get('jobs', ()))
    guard.require(slack + max(work_bytes, load_bytes))
    header['inputs'] = [[key, obj.shape.vertices, obj.shape.faces] for key, obj in inputs.items()]
    # OS-created private files avoid pipe deadlocks and do not retain a second in-memory scene.
    with (tempfile.TemporaryFile(dir=workspace) as inp, tempfile.TemporaryFile(dir=workspace) as out,
          tempfile.TemporaryFile(dir=workspace) as errors):
        write_record(inp, header, limit=MAX_REQUEST_BYTES)
        for obj in inputs.values():
            guard.remaining()
            inp.write(obj.mesh.vertices)
            inp.write(obj.mesh.faces)
        if payload:
            inp.write(payload)
        inp.seek(0)
        cap = guard.require(slack + work_bytes) - slack
        # On Windows the venv executable can be a redirector with a separate child PID.
        # Supervise the actual interpreter, loading only this installation's package paths.
        interpreter = sys._base_executable if os.name == 'nt' else sys.executable
        numpy_root = importlib.metadata.distribution('numpy').locate_file('').resolve()
        command = [interpreter, '-I', '-S', '-B', str(Path(__file__).with_name('worker.py').resolve()), str(cap), str(numpy_root)]
        env = dict(os.environ, OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1')
        with subprocess.Popen(command, stdin=inp, stdout=out, stderr=errors, env=env, shell=False) as process:
            _wait(process, guard)
        if process.returncode:
            errors.seek(0)
            message = errors.read(2048).decode('utf-8', errors='replace').strip()
            raise ValueError(message or 'Geometry worker stopped under its resource limit. Reduce tessellation or raise the budget.')
        guard.require(load_bytes)
        out.seek(0)
        yield out
        if out.read(1):
            raise ValueError('Unexpected worker output. Retry the call.')


def capture_import(item: dict, units: str, guard: Guard, workspace: Workspace) -> tuple[dict, int]:
    """Capture one normalized import as portable history. E.g. ``capture_import(item, 'mm', guard, ws)``."""
    from base64 import b64encode

    path, format = item['path'], item['format']
    if format == 'auto':
        format = PurePosixPath(path.replace('\\', '/')).suffix[1:].lower()
        if format not in IMPORT_FORMATS[1:]:
            raise ValueError('Unknown import extension. Use .obj, .stl, .ply or .glb, or supply format explicitly.')
    if format == 'glb':
        if item['units'] is not None:
            raise ValueError('GLB source units are metres. Omit units when importing GLB.')
        source_units = 'm'
    else:
        if item['node'] is not None or item['primitive'] is not None:
            raise ValueError('Only GLB imports accept node or primitive selectors.')
        source_units = item['units'] or units
    scale = UNIT_METRES[source_units] / UNIT_METRES[units]
    try:
        data = workspace.read_input(path, guard, limit=MAX_IMPORT_FILE_BYTES, label='Mesh')
    except FileNotFoundError as exc:
        raise ValueError(f'Import file {path!r} was not found in the workspace.') from exc

    # Bound allocations before spawning: lists and arrays are bounded by both
    # the shortest possible data records and the per-format output profiles.
    if format == 'stl':
        faces = min(MAX_IMPORT_ELEMENTS, len(data) // 50)
        elements = 4 * faces  # three unshared points and one triangle per facet
    else:
        minimum = {'obj': 7, 'ply': 3, 'glb': 1}[format]
        elements = min(MAX_IMPORT_MESH_BYTES // 12, len(data) // minimum)
    geometry_bytes = min(MAX_IMPORT_MESH_BYTES, 12 * elements)
    json_bytes = min(MAX_GLB_JSON_BYTES, struct.unpack_from('<I', data, 12)[0]) if format == 'glb' and len(data) >= 16 else 0
    work_bytes = 64_000_000 + 2 * len(data) + 128 * elements + JSON_HEAP_FACTOR * json_bytes
    header = {'mode': 'capture_import', 'op': item['op'], 'format': format, 'bytes': len(data), 'scale': scale,
              'node': item['node'], 'primitive': item['primitive']}
    with _worker(header, {}, guard, workspace.root, work_bytes, 1_000_000 + 5 * geometry_bytes, payload=data) as out:
        info = read_record(out)
        nv, nf = info['vertex_count'], info['face_count']
        size = 12 * (nv + nf)
        if not (0 < nv <= MAX_IMPORT_ELEMENTS and 0 < nf <= MAX_IMPORT_ELEMENTS and size <= geometry_bytes):
            raise ValueError('Import worker exceeded its preflight mesh size. Split the input into smaller parts.')
        info['data'] = b64encode(read_exact(out, size)).decode('ascii')
        peak, = struct.unpack('<Q', read_exact(out, 8))
    return info, peak


def execute(plan: Plan, guard: Guard, workspace: Path) -> tuple[dict[str, SceneObject], int]:
    """Materialize bounded recipe results. E.g. ``objects, worker_peak = execute(plan, guard, root)``."""
    if not plan.jobs:
        return {}, 0
    guard.require(8192 * len(plan.jobs) + 2_000_000)
    jobs = list(plan.jobs.values())
    profile_bytes = _profile_wire_bytes(jobs)
    fields = {job.args['field']: plan.field_recipes[job.args['field']] for job in jobs if job.op == 'sdf_to_mesh'}
    recipe_bytes = profile_bytes + 512 * sum(field.nodes for field in fields.values())
    if recipe_bytes > MAX_REQUEST_BYTES // 2:
        raise ValueError('This batch references too much profile or SDF data. Split the batch.')
    guard.require(4 * recipe_bytes)
    inputs = {key: plan.available[key] for j in jobs for key in j.sources if key in plan.available}
    needed = {shape.key for shape in plan.objects.values()}
    outputs = [j.shape for j in jobs if j.shape.key in needed]
    sizes = [s.nbytes for s in outputs]
    load_bytes = sum(sizes) + 3 * max(sizes, default=0) + (48_000_000 if 'numpy' not in sys.modules else 0)
    header = {'mode': 'edit', 'outputs': [s.key for s in outputs],
              'jobs': [{'key': j.shape.key, 'vertices': j.shape.vertices, 'faces': j.shape.faces, 'op': j.op,
                       'args': j.args, 'sources': j.sources, 'index': j.index} for j in jobs]}
    if fields:
        header['sdf_recipes'] = {key: _pack(field) for key, field in fields.items()}
    if any(j.op == 'boolean' and j.args['backend'] == 'manifold3d' for j in jobs):
        from mini3d.core.boolean import _accelerator_path

        path = _accelerator_path()
        if path is None:
            raise ValueError('Saved boolean uses manifold3d. Install mini3d[fast], or set backend="builtin" and replay.')
        header['manifold3d_path'] = str(path)
    work_bytes = _worker_bytes(jobs, inputs, fields) + 8 * recipe_bytes
    try:
        guard.require(max(work_bytes, load_bytes) + 8_000_000 + 4096 * len(jobs))
    except MemoryError as exc:
        if fields:
            raise MemoryError(f'{exc} For SDF meshing, lower resolution or chunk_size.') from exc
        raise
    with _worker(header, inputs, guard, workspace, work_bytes, load_bytes) as out:
        result = {}
        for shape in outputs:
            guard.remaining()
            info = read_record(out)
            nv, nf = info['vertices'], info['faces']
            if not (0 <= nv <= shape.vertices and 0 <= nf <= shape.faces):
                raise ValueError('Worker returned geometry above the preflight dimensions. Select a smaller target.')
            checks = info['checks']
            mesh = read_mesh(out, nv, nf)
            result[shape.key] = SceneObject(Shape(shape.key, nv, nf), mesh, checks['boundary_edges'],
                checks['non_manifold_edges'], checks['degenerate_faces'], checks['duplicate_faces'],
                checks['inconsistent_winding'], canonical_json(info['repair']) if info['repair'] else b'')
        peak, = struct.unpack('<Q', read_exact(out, 8))
    return result, peak


def _inspection_bytes(shape: Shape, level: str) -> int:
    vertices, faces = shape.vertices, shape.faces
    scratch = 128 * vertices + 640 * faces + 256 * min(32768, faces)
    if level == 'full' and faces <= GRID_ASSIGNMENTS:
        side = min(48, max(1, round(faces ** (1 / 3))))
        scratch += 256 * faces + 152 * min(GRID_ASSIGNMENTS, faces * side**3) + 6_000_000
    return 64_000_000 + scratch


def inspect_objects(objects: dict[str, SceneObject], level: str, guard: Guard, workspace: Path) -> tuple[dict[str, dict], int]:
    """Inspect unique meshes one at a time in a worker. E.g. ``reports, peak = inspect_objects(objects, 'full', guard, root)``."""
    if not objects:
        return {}, 0
    unique = {obj.shape.key: obj for obj in objects.values()}
    work_bytes = max(_inspection_bytes(obj.shape, level) for obj in unique.values())
    with _worker({'mode': 'inspect', 'level': level}, unique, guard, workspace, work_bytes, 32_768 * len(unique)) as out:
        reports = {}
        for key in unique:
            guard.remaining()
            reports[key] = read_record(out)
        peak, = struct.unpack('<Q', read_exact(out, 8))
    return {name: reports[obj.shape.key] for name, obj in objects.items()}, peak


def render_objects(objects: dict[str, SceneObject], options: dict, cap: int, guard: Guard,
                   workspace: Path) -> tuple[bytes, dict, int]:
    """Render a bounded preview in a worker. E.g. ``png, info, peak = render_objects(objects, args, cap, guard, root)``."""
    unique = {obj.shape.key: obj for obj in objects.values()}
    names: dict[str, list[str]] = {}
    for name, obj in objects.items():
        names.setdefault(obj.shape.key, []).append(name)
    source_bytes = sum(obj.shape.nbytes for obj in unique.values())
    source_faces = sum(obj.shape.faces for obj in unique.values())
    metrics = max((_inspection_bytes(obj.shape, 'full' if options['highlight_issues'] else 'summary')
                   for obj in unique.values()), default=0)
    pixels = options['size'] ** 2
    png_limit = 4 * pixels + 2048
    clip_planes = (6 if type(options['focus']) is dict else 0) + int(options['section'] is not None)
    # Each half-space adds at most one vertex to a convex clipped triangle.
    per_triangle = 336 * (1 + clip_planes) + 96
    samples = max(pixels, 4 * min(options['size'], RENDER_AA_VIEWPORT)**2)
    raster_base = 56_000_000 + 45 * samples + 16 * source_faces  # frame buffers, fragment batches, ROI index arrays
    headroom = guard.require(source_bytes + max(metrics, raster_base + per_triangle) + 8_000_000)
    capacity = (headroom - 8_000_000 - source_bytes - raster_base) // per_triangle
    preview_cap = min(cap, max(1, capacity))
    work_bytes = source_bytes + max(metrics, raster_base + per_triangle * min(source_faces, preview_cap))
    request = {'mode': 'render', 'options': options, 'names': names, 'cap': preview_cap}
    colors = {name: obj.material.base_color for name, obj in objects.items() if obj.material is not None}
    if colors:
        request['colors'] = colors
    with _worker(request, unique, guard, workspace, work_bytes, 5 * png_limit + 65_536) as out:
        info = read_record(out)
        length = info.pop('png_bytes')
        if type(length) is not int or not 0 < length <= png_limit:
            raise ValueError('Render worker returned an invalid image size. Retry with a smaller image.')
        png = read_exact(out, length)
        peak, = struct.unpack('<Q', read_exact(out, 8))
    if preview_cap < min(cap, source_faces) and info['preview_lod']:
        info['warnings'].append(f'Memory budget lowered this render’s preview cap to {preview_cap:,} triangles.')
    return png, info, peak


def export_objects(objects: dict[str, SceneObject], format: str, path: str, units: str,
                   guard: Guard, workspace: Workspace) -> dict:
    """Validate, encode and publish selected meshes. E.g. ``export_objects(objects, 'glb', 'part.glb', 'mm', guard, ws)``."""
    workspace.check_output(path)
    selection = [(name, obj.shape.key) for name, obj in objects.items() if obj.shape.faces]
    if not selection:
        raise ValueError('No triangles to export. Create a mesh or select a nonempty target.')
    unique = {obj.shape.key: obj for obj in objects.values() if obj.shape.faces}
    faces = sum(obj.shape.faces for obj in objects.values())
    vertices = sum(obj.shape.vertices for obj in objects.values() if obj.shape.faces)
    # Streaming keeps encoded bytes off the heap. Independently bound the worker output length.
    limits = {'glb': 12 * (vertices + faces) + 4096 * len(selection),
              'obj': 60 * vertices + 40 * faces + 160 * len(selection),
              'ply': 12 * vertices + 13 * faces, 'stl': 50 * faces, 'stl_ascii': 384 * faces}
    report_bytes = 4096 * len(selection)
    work_bytes = max(_inspection_bytes(obj.shape, 'summary') for obj in unique.values())
    work_bytes += sum(obj.shape.nbytes for obj in unique.values()) + report_bytes
    header = {'mode': 'export', 'selection': selection, 'format': format, 'units': units}
    materials = {name: obj.material.as_dict() for name, obj in objects.items() if obj.shape.faces and obj.material is not None}
    if materials and format == 'glb':
        header['materials'] = materials
    with _worker(header, unique, guard, workspace.root, work_bytes, 2_000_000) as out:
        info = read_record(out)
        start = out.tell()
        end = out.seek(-8, 2)
        peak, = struct.unpack('<Q', read_exact(out, 8))
        length = end - start
        if not 0 < length <= limits[format] + 1024:
            raise ValueError('Export worker returned an invalid size. Try a smaller selection.')
        if len(selection) < len(objects):
            info['warnings'].append(f'Skipped {len(objects) - len(selection)} objects without triangles.')
        if materials and format != 'glb':
            info['warnings'].append('This format stores geometry only. Export GLB to preserve material factors.')
        info.update(path=path, format=format, bytes=length, faces=faces, objects=len(selection), worker_peak_bytes=peak)
        out.seek(start)
        workspace.write(path, out, length, guard)
        out.seek(end + 8)
    return info
