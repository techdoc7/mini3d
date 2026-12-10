"""Streaming mesh encoders. Byte layout, text formatting, and normals use the stdlib."""

from __future__ import annotations

import io
import json
import math
import re
import struct
from collections.abc import Iterator, Mapping
from typing import BinaryIO

from mini3d.core.mesh import Mesh, Point
from mini3d.material import Material
from mini3d.registry import DEFAULT_UNITS, EXPORT_FORMATS, UNIT_METRES

_VERTEX = struct.Struct("<3f")
_FACE = struct.Struct("<3I")
_FACET = struct.Struct("<12fH")
_PLY_TRI = struct.Struct('<B3I')
NamedMeshes = list[tuple[str | None, Mesh]]


def _xyz(vector: Point) -> str:
    # Nine significant decimal digits round-trip binary32.
    return " ".join(format(x, ".9g") for x in vector)


def encode_obj(mesh: Mesh) -> bytes:
    """Encode a 1-indexed, triangle-only Wavefront OBJ. E.g. ``encode_obj(create_box())``."""
    out = io.BytesIO()
    _write_obj(out, [(None, mesh)])
    return out.getvalue()


def _write_obj(out: BinaryIO, meshes: NamedMeshes) -> None:
    base = 1
    for index, (name, mesh) in enumerate(meshes, 1):
        label = f'{index}_{re.sub(r"[^a-zA-Z0-9_-]", "_", name)}' if name is not None else 'mesh'
        out.write(f'o {label}\n'.encode('ascii'))
        for point in _VERTEX.iter_unpack(mesh.vertices):
            out.write(f'v {_xyz(point)}\n'.encode('ascii'))
        for a, b, c in _FACE.iter_unpack(mesh.faces):
            out.write(f'f {base + a} {base + b} {base + c}\n'.encode('ascii'))
        base += len(mesh.vertices)


def encode_ply(mesh: Mesh) -> bytes:
    """Encode binary little-endian PLY with uint32 indices. E.g. ``encode_ply(create_sphere())``."""
    out = io.BytesIO()
    _write_ply(out, [(None, mesh)])
    return out.getvalue()


def _write_ply(out: BinaryIO, meshes: NamedMeshes) -> None:
    vertices = sum(len(mesh.vertices) for _, mesh in meshes)
    faces = sum(len(mesh.faces) for _, mesh in meshes)
    if vertices > 2**32:
        raise ValueError('PLY vertex indices exceed uint32. Export a smaller selection.')
    header = (f'ply\nformat binary_little_endian 1.0\nelement vertex {vertices}\n'
              f'property float x\nproperty float y\nproperty float z\nelement face {faces}\n'
              'property list uchar uint vertex_indices\nend_header\n')
    out.write(header.encode('ascii'))
    for _, mesh in meshes:
        out.write(mesh.vertices)
    base = 0
    for _, mesh in meshes:
        for a, b, c in _FACE.iter_unpack(mesh.faces):
            out.write(_PLY_TRI.pack(3, base + a, base + b, base + c))
        base += len(mesh.vertices)


def _facets(mesh: Mesh) -> Iterator[tuple[Point, Point, Point, Point]]:
    vertices = mesh.vertices
    for i, j, k in _FACE.iter_unpack(mesh.faces):
        a, b, c = (_VERTEX.unpack_from(vertices, idx * _VERTEX.size) for idx in (i, j, k))
        ux, uy, uz = (b[n] - a[n] for n in range(3))
        vx, vy, vz = (c[n] - a[n] for n in range(3))
        nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
        length = math.hypot(nx, ny, nz)
        normal = (nx / length, ny / length, nz / length) if length else (0., 0., 0.)
        yield normal, a, b, c


def encode_stl(mesh: Mesh, *, binary: bool = True) -> bytes:
    """Encode STL with outward facet normals. E.g. ``encode_stl(create_cone(), binary=False)``."""
    out = io.BytesIO()
    _write_stl(out, [(None, mesh)], binary)
    return out.getvalue()


def _write_stl(out: BinaryIO, meshes: NamedMeshes, binary: bool) -> None:
    if binary:
        count = sum(len(mesh.faces) for _, mesh in meshes)
        if count > 0xFFFFFFFF:
            raise ValueError("STL count exceeds uint32. Simplify the mesh or split it before export.")
        out.write(struct.pack('<80sI', b'mini3d', count))
        for _, mesh in meshes:
            for normal, a, b, c in _facets(mesh):
                out.write(_FACET.pack(*normal, *a, *b, *c, 0))
        return
    out.write(b'solid mesh\n')
    for _, mesh in meshes:
        for normal, a, b, c in _facets(mesh):
            vertices = ''.join(f'      vertex {_xyz(vertex)}\n' for vertex in (a, b, c))
            text = f'  facet normal {_xyz(normal)}\n    outer loop\n{vertices}    endloop\n  endfacet\n'
            out.write(text.encode('ascii'))
    out.write(b'endsolid mesh\n')


def encode_glb(mesh: Mesh, *, units: str = DEFAULT_UNITS, material: Material | None = None) -> bytes:
    """Encode glTF 2.0 GLB, converting Z-up scene units to Y-up metres at the node.

    Example: ``encode_glb(create_box([1, 2, 3]), units='m', material=Material(roughness=.8))``.
    """
    out = io.BytesIO()
    _write_glb(out, [(None, mesh)], units, {None: material} if material is not None else None)
    return out.getvalue()


def _write_glb(out: BinaryIO, meshes: NamedMeshes, units: str,
               materials: Mapping[str | None, Material] | None) -> None:
    if units not in UNIT_METRES:
        raise ValueError(f"Unknown GLB units {units!r}. Choose from {', '.join(UNIT_METRES)}.")
    if not meshes or any(not len(mesh.faces) for _, mesh in meshes):
        raise ValueError("GLB needs at least one triangle. Select a non-empty mesh.")
    scale = UNIT_METRES[units]
    # glTF matrices are column-major. (x, y, z) -> scale * (x, z, -y).
    frame = [scale, 0, 0, 0, 0, 0, -scale, 0, 0, scale, 0, 0, 0, 0, 0, 1]
    nodes, primitives, views, accessors = [], [], [], []
    geometry, variants, factors = {}, {}, {}
    offset = 0
    for name, mesh in meshes:
        if mesh not in geometry:
            pos, idx = len(accessors), len(accessors) + 1
            geometry[mesh] = pos, idx
            positions, indices = mesh.vertices.nbytes, mesh.faces.nbytes
            views.extend([{'buffer': 0, 'byteOffset': offset, 'byteLength': positions, 'target': 34962},
                          {'buffer': 0, 'byteOffset': offset + positions, 'byteLength': indices, 'target': 34963}])
            low, high = mesh.bounds()
            accessors.extend([{'bufferView': pos, 'componentType': 5126, 'count': len(mesh.vertices),
                               'type': 'VEC3', 'min': low, 'max': high},
                              {'bufferView': idx, 'componentType': 5125, 'count': len(mesh.faces) * 3, 'type': 'SCALAR'}])
            offset += positions + indices
        material = materials.get(name) if materials is not None else None
        variant = mesh, material
        if variant not in variants:
            pos, idx = geometry[mesh]
            primitive = {'attributes': {'POSITION': pos}, 'indices': idx, 'mode': 4}
            if material is not None:
                primitive['material'] = factors.setdefault(material, len(factors))
            variants[variant] = len(primitives)
            primitives.append({'primitives': [primitive]})
        node = {'mesh': variants[variant], 'matrix': frame}
        if name is not None:
            # Lone UTF-16 surrogates are not portable names in a glTF JSON document.
            node['name'] = name.encode('utf-8', errors='replace').decode('utf-8')
        nodes.append(node)
    document = {
        'asset': {'version': '2.0', 'generator': 'mini3d'}, 'scene': 0,
        'scenes': [{'nodes': list(range(len(nodes)))}], 'nodes': nodes, 'meshes': primitives,
        'buffers': [{'byteLength': offset}], 'bufferViews': views, 'accessors': accessors,
    }
    if factors:
        document['materials'] = [{'pbrMetallicRoughness': {'baseColorFactor': [*m.base_color, 1.],
                                  'metallicFactor': m.metallic, 'roughnessFactor': m.roughness}} for m in factors]
    payload = json.dumps(document, allow_nan=False, separators=(",", ":"), sort_keys=True).encode("ascii")
    payload += b" " * (-len(payload) % 4)
    total = 28 + len(payload) + offset
    if total > 0xFFFFFFFF:
        raise ValueError("GLB exceeds its 32-bit length limit. Split the mesh into smaller files.")
    out.write(struct.pack('<4sIII4s', b'glTF', 2, total, len(payload), b'JSON'))
    out.write(payload)
    out.write(struct.pack('<I4s', offset, b'BIN\0'))
    for mesh in geometry:
        out.write(mesh.vertices)
        out.write(mesh.faces)


def write_meshes(out: BinaryIO, meshes: NamedMeshes, format: str, *, units: str = DEFAULT_UNITS,
                 materials: Mapping[str | None, Material] | None = None) -> None:
    """Write selected meshes to an open buffer. E.g. ``write_meshes(output, [('body', mesh)], 'glb')``."""
    if format == 'glb':
        _write_glb(out, meshes, units, materials)
    elif format == 'obj':
        _write_obj(out, meshes)
    elif format == 'ply':
        _write_ply(out, meshes)
    elif format in ('stl', 'stl_ascii'):
        _write_stl(out, meshes, format == 'stl')
    else:
        raise ValueError(f'Unknown mesh format. Choose {", ".join(EXPORT_FORMATS)}.')
