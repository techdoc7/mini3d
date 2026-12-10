"""Private one-batch worker. The only executable actions come from mini3d's operation registry."""

from __future__ import annotations

import struct
import sys
from pathlib import Path
from typing import BinaryIO, TYPE_CHECKING

if TYPE_CHECKING:
    from mini3d.core import Mesh
    from mini3d.sdf import Field


def _inspect(plan: dict, inp: BinaryIO, out: BinaryIO) -> None:
    from mini3d.scene.wire import read_mesh, write_record
    from mini3d.validate import inspect_mesh

    for _, vertices, faces in plan['inputs']:
        mesh = read_mesh(inp, vertices, faces)
        write_record(out, inspect_mesh(mesh, plan['level']))
        del mesh


def _render(plan: dict, inp: BinaryIO, out: BinaryIO) -> None:
    from mini3d.render.frame import render_scene
    from mini3d.scene.wire import read_mesh, write_record

    meshes = [(plan['names'][key], read_mesh(inp, vertices, faces)) for key, vertices, faces in plan['inputs']]
    png, report = render_scene(meshes, plan['options'], plan['cap'], colors_by_name=plan.get('colors'))
    write_record(out, {**report, 'png_bytes': len(png)})
    out.write(png)


def _export(plan: dict, inp: BinaryIO, out: BinaryIO) -> None:
    from mini3d.export.formats import write_meshes
    from mini3d.material import Material
    from mini3d.scene.inspection import inspection_warnings
    from mini3d.scene.wire import read_mesh, write_record
    from mini3d.validate import inspect_mesh

    meshes, reports = {}, {}
    for key, vertices, faces in plan['inputs']:
        mesh = read_mesh(inp, vertices, faces)
        meshes[key] = mesh
        reports[key] = inspect_mesh(mesh)
    selected = [(name, meshes[key]) for name, key in plan['selection']]
    warnings = inspection_warnings({name: reports[key] for name, key in plan['selection']})
    closed = all(report['watertight'] for report in reports.values())
    if not closed:
        warnings.insert(0, 'Export includes non-watertight geometry. Inspect and repair accidental openings before fabrication.')
    write_record(out, {'watertight': closed, 'warnings': warnings})
    materials = {name: Material(**factors) for name, factors in plan.get('materials', {}).items()}
    write_meshes(out, selected, plan['format'], units=plan['units'], materials=materials)


def _capture_import(plan: dict, inp: BinaryIO, out: BinaryIO) -> None:
    from mini3d.registry import REGISTRY
    from mini3d.scene.wire import read_exact, write_record

    if REGISTRY[plan['op']]['kind'] != 'import':
        raise ValueError('Unsupported mesh import request.')
    data = read_exact(inp, plan['bytes'])
    format = plan['format']
    if format == 'glb':
        from mini3d.importers.glb import read_glb

        mesh, material = read_glb(data, plan['scale'], plan['node'], plan['primitive'])
    else:
        from mini3d.importers.formats import read_obj, read_ply, read_stl

        readers = {'obj': read_obj, 'ply': read_ply, 'stl': read_stl}
        mesh, material = readers[format](data, plan['scale']), None
    write_record(out, {'vertex_count': len(mesh.vertices), 'face_count': len(mesh.faces),
                       'material': material.as_dict() if material is not None else None})
    out.write(mesh.vertices)
    out.write(mesh.faces)


def _kernel(job: dict, originals: list[Mesh], extension: Path | None, fields: dict[str, Field]) -> tuple[Mesh, dict]:
    from mini3d import core
    from mini3d.registry import REGISTRY

    op, args = job['op'], job['args']
    kind = REGISTRY[op]['kind']
    if kind == 'primitive':
        return getattr(core, op)(**args), {}
    if kind == 'mesh':
        return core.Mesh(**args), {}
    if kind == 'import':
        from base64 import b64decode
        from io import BytesIO

        from mini3d.scene.wire import read_mesh

        data = BytesIO(b64decode(args['data'], validate=True))
        return read_mesh(data, args['vertex_count'], args['face_count']), {}
    if kind == 'sdf_mesh':
        from mini3d.sdf import sdf_to_mesh

        options = args.copy()
        field = fields[options.pop('field')]
        return sdf_to_mesh(field, **options), {}
    if kind in ('transform', 'mirror', 'array', 'modifier'):
        return getattr(core, op)(originals[0], **args), {}
    if kind == 'profile_mesh':
        if op == 'loft':
            sections = [(core.create_polygon_profile(**p), z) for p, z in args['sections']]
            return core.loft(sections), {}
        kwargs = args.copy()
        outline = core.create_polygon_profile(**kwargs.pop('profile'))
        return getattr(core, op)(outline, **kwargs), {}
    if kind == 'bevel':
        from mini3d.core.bevel import _bevel

        return _bevel(originals[0], args['width'], job['faces']), {}
    if kind == 'boolean':
        from mini3d.core.boolean import _combine

        return _combine(*originals, **args, extension=extension, limit=job['faces']), {}
    if kind == 'repair':
        from mini3d.repair import repair_mesh

        return repair_mesh(originals[0])
    raise ValueError('Unsupported geometry kernel. Use a registered mesh operation.')


def _edit(plan: dict, inp: BinaryIO, out: BinaryIO) -> None:
    from mini3d.scene.wire import read_mesh, write_record
    from mini3d.sdf.field import _unpack
    from mini3d.validate.inspect import basic_checks

    live = {key: read_mesh(inp, vertices, faces) for key, vertices, faces in plan['inputs']}
    wanted = set(plan['outputs'])
    last = {key: i for i, job in enumerate(plan['jobs']) for key in job['sources']}
    extension = Path(plan['manifold3d_path']) if 'manifold3d_path' in plan else None
    fields = {key: _unpack(recipe) for key, recipe in plan.get('sdf_recipes', {}).items()}
    for i, job in enumerate(plan['jobs']):
        op, key, sources = job['op'], job['key'], job['sources']
        try:
            mesh, repair = _kernel(job, [live[source] for source in sources], extension, fields)
            nv, nf = len(mesh.vertices), len(mesh.faces)
            if nv > job['vertices'] or nf > job['faces']:
                raise ValueError('Geometry exceeded its preflight dimensions. Retry with a simpler mesh.')
            if key in wanted:
                checks = basic_checks(mesh)
                write_record(out, {'vertices': nv, 'faces': nf, 'checks': checks, 'repair': repair})
                out.write(mesh.vertices)
                out.write(mesh.faces)
            if key in last:
                live[key] = mesh
            for source in dict.fromkeys(sources):
                if last[source] == i:
                    del live[source]
            del mesh
        except ValueError as exc:
            raise ValueError(f"ops[{job['index']}] {op}: {exc}") from exc


def _run() -> None:
    # -I excludes the working directory and PYTHONPATH. Use the package that launched us.
    sys.path[:0] = [str(Path(__file__).resolve().parents[2]), sys.argv[2]]
    from mini3d.limits import limit_worker, memory_usage

    try:
        limit_worker(int(sys.argv[1]))
    except (OSError, ValueError) as exc:
        raise ValueError(f'Could not install the native worker memory limit: {exc}. '
                         'Check the host process limits and memory_budget_bytes.') from exc
    from mini3d.scene.wire import MAX_REQUEST_BYTES, read_record

    inp, out = sys.stdin.buffer, sys.stdout.buffer
    plan = read_record(inp, limit=MAX_REQUEST_BYTES)
    if plan['mode'] == 'inspect':
        _inspect(plan, inp, out)
    elif plan['mode'] == 'render':
        _render(plan, inp, out)
    elif plan['mode'] == 'export':
        _export(plan, inp, out)
    elif plan['mode'] == 'edit':
        _edit(plan, inp, out)
    elif plan['mode'] == 'capture_import':
        _capture_import(plan, inp, out)
    else:
        raise ValueError('Unrecognized geometry worker request. Retry the call.')
    out.write(struct.pack('<Q', memory_usage()[1]))
    out.flush()


if __name__ == '__main__':
    try:
        _run()
    except MemoryError:
        sys.exit('Worker memory budget exhausted. Reduce segments/rings or increase memory_budget_bytes.')
    except (ValueError, ImportError, OSError, OverflowError) as error:
        sys.stderr.buffer.write(str(error).encode('utf-8', errors='backslashreplace'))
        sys.exit(1)
