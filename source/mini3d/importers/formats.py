"""Triangle geometry from OBJ, STL, and ASCII or binary PLY."""

from __future__ import annotations

import io
import math
import struct
from array import array
from collections.abc import Iterator
from typing import TYPE_CHECKING

from .geometry import check_size, indexed_mesh

if TYPE_CHECKING:
    import numpy as np
    from mini3d.core import Mesh

_LINE_LIMIT = 16_384
_PLY_HEADER_LIMIT = 65_536
_PLY_TYPES = {
    b'char': 'i1', b'int8': 'i1', b'uchar': 'u1', b'uint8': 'u1',
    b'short': 'i2', b'int16': 'i2', b'ushort': 'u2', b'uint16': 'u2',
    b'int': 'i4', b'int32': 'i4', b'uint': 'u4', b'uint32': 'u4',
    b'float': 'f4', b'float32': 'f4', b'double': 'f8', b'float64': 'f8',
}


def _rows(stream: io.BytesIO, *, obj: bool = False) -> Iterator[list[bytes]]:
    while line := stream.readline(_LINE_LIMIT + 1):
        if len(line) > _LINE_LIMIT:
            raise ValueError('Import text line exceeds the length limit. Export a triangle mesh with ordinary data rows.')
        if obj:
            line = line.split(b'#', 1)[0]
        if fields := line.split():
            yield fields


def read_obj(data: bytes, scale: float) -> Mesh:
    import numpy as np

    points, triangles = array('d'), array('I')
    for command, *args in _rows(io.BytesIO(data), obj=True):
        nv, nf = len(points) // 3, len(triangles) // 3
        if command == b'v':
            if len(args) not in (3, 4, 6, 7):
                raise ValueError('OBJ vertex needs XYZ, with optional weight or vertex colors.')
            check_size(nv + 1, nf)
            weight = float(args[3]) if len(args) == 4 else 1.0
            if not math.isfinite(weight) or not weight:
                raise ValueError('OBJ vertex weight must be finite and nonzero.')
            points.extend(float(component) / weight for component in args[:3])
        elif command == b'f':
            if len(args) != 3:
                raise ValueError('OBJ faces must be triangles. Triangulate the file before importing.')
            check_size(nv, nf + 1)
            for token in args:
                i = int(token.split(b'/', 1)[0])
                index = nv + i if i < 0 else i - 1
                if not 0 <= index < nv:
                    raise ValueError('OBJ face index out of range. Faces must reference previously declared vertices.')
                triangles.append(index)
    return indexed_mesh(np.asarray(points).reshape(-1, 3), np.asarray(triangles).reshape(-1, 3), scale)


def _ascii_stl(data: bytes) -> array:
    rows = _rows(io.BytesIO(data))
    if next(rows, [])[:1] != [b'solid']:
        raise ValueError('Invalid STL: expected a matching binary facet count or an ASCII solid.')
    points = array('d')
    for row in rows:
        if row[0] == b'endsolid' and next(rows, None) is None:
            return points
        if row[:2] != [b'facet', b'normal'] or len(row) != 5 or next(rows, []) != [b'outer', b'loop']:
            raise ValueError('Invalid ASCII STL facet: expected facet normal and outer loop.')
        check_size(0, len(points) // 9 + 1)
        for _ in range(3):
            vertex = next(rows, [])
            if len(vertex) != 4 or vertex[0] != b'vertex':
                raise ValueError('Invalid ASCII STL facet: expected three vertex lines.')
            points.extend(map(float, vertex[1:]))
        if next(rows, []) != [b'endloop'] or next(rows, []) != [b'endfacet']:
            raise ValueError('Invalid ASCII STL facet: expected endloop and endfacet.')
    raise ValueError('Incomplete ASCII STL: expected endsolid.')


def read_stl(data: bytes, scale: float) -> Mesh:
    import numpy as np

    nf = struct.unpack_from('<I', data, 80)[0] if len(data) >= 84 else 0
    if len(data) == 84 + nf * 50:
        check_size(0, nf)
        dtype = np.dtype([('normal', '<f4', 3), ('points', '<f4', (3, 3)), ('attr', '<u2')])
        points = np.frombuffer(data, dtype=dtype, count=nf, offset=84)['points'].reshape(-1, 3)
    else:
        points = np.asarray(_ascii_stl(data)).reshape(-1, 3)
    # STL has no shared indices. Weld exact positions at stored precision, keeping face order.
    with np.errstate(over='ignore', invalid='ignore'):
        if scale != 1.0:
            points = points.astype(np.float64) * scale
        points = points.astype('<f4', copy=False)
    if not np.isfinite(points).all():
        raise ValueError('STL vertex outside finite float32 range. Check the source coordinates and units.')
    vertices, inverse = np.unique(points, axis=0, return_inverse=True)
    return indexed_mesh(vertices, inverse.reshape(-1, 3), 1.0)


def _ply_header(stream: io.BytesIO) -> tuple[bytes, int, int, dict[bytes, str], tuple[str, str]]:
    rows = _rows(stream)
    if next(rows, []) != [b'ply']:
        raise ValueError('Invalid PLY header: expected ply.')
    version = next(rows, [])
    if (len(version) != 3 or version[0] != b'format' or version[2] != b'1.0'
            or version[1] not in (b'ascii', b'binary_little_endian', b'binary_big_endian')):
        raise ValueError('Invalid PLY format. Use ASCII or binary PLY 1.0.')
    counts: dict[bytes, int] = {}
    fields: dict[bytes, str] = {}
    indices = None
    element = None
    for row in rows:
        if stream.tell() > _PLY_HEADER_LIMIT:
            raise ValueError('PLY header exceeds the size limit.')
        if row[0] in (b'comment', b'obj_info'):
            continue
        if row == [b'end_header']:
            if tuple(counts) == (b'vertex', b'face') and indices and all(p in fields for p in (b'x', b'y', b'z')):
                return version[1], counts[b'vertex'], counts[b'face'], fields, indices
            break
        if row[0] == b'element' and len(row) == 3 and row[1] not in counts and row[1] in (b'vertex', b'face'):
            element = row[1]
            counts[element] = int(row[2])
            if counts[element] < 1:
                raise ValueError('PLY needs vertices and at least one triangle.')
            check_size(counts.get(b'vertex', 0), counts.get(b'face', 0))
        elif row[0] == b'property' and element == b'vertex' and len(row) == 3:
            if row[1] not in _PLY_TYPES or row[2] in fields or len(fields) >= 32:
                raise ValueError('PLY vertex properties must be unique scalar fields (at most 32).')
            fields[row[2]] = _PLY_TYPES[row[1]]
        elif row[:2] == [b'property', b'list'] and element == b'face' and len(row) == 5 and indices is None:
            types = [_PLY_TYPES.get(t, '') for t in row[2:4]]
            if not all(t.startswith(('i', 'u')) for t in types) or row[4] not in (b'vertex_indices', b'vertex_index'):
                raise ValueError('PLY face property must be an integer vertex_indices list.')
            indices = types[0], types[1]
        else:
            raise ValueError('Unsupported PLY header. Use scalar vertex properties and one face index list.')
    raise ValueError('PLY needs a complete header with XYZ vertices followed by triangle faces.')


def _ascii_ply(stream: io.BytesIO, nv: int, nf: int, fields: dict[bytes, str]) -> tuple[np.ndarray, np.ndarray]:
    import numpy as np

    rows = _rows(stream)
    keys = list(fields)
    xyz = [keys.index(key) for key in (b'x', b'y', b'z')]
    vertices = np.empty((nv, 3), dtype=np.float64)
    for i in range(nv):
        row = next(rows, [])
        if len(row) != len(fields):
            raise ValueError('Invalid PLY vertex row: expected the declared scalar fields.')
        vertices[i] = [float(row[j]) for j in xyz]
    triangles = np.empty((nf, 3), dtype=np.uint32)
    for i in range(nf):
        row = next(rows, [])
        if len(row) != 4 or int(row[0]) != 3:
            raise ValueError('PLY faces must be triangles. Triangulate the file before importing.')
        face = [int(index) for index in row[1:]]
        if min(face) < 0 or max(face) >= nv:
            raise ValueError('PLY face index out of range.')
        triangles[i] = face
    if next(rows, None) is not None:
        raise ValueError('Unexpected data after the declared PLY faces.')
    return vertices, triangles


def read_ply(data: bytes, scale: float) -> Mesh:
    import numpy as np

    stream = io.BytesIO(data)
    format, nv, nf, fields, (count, index) = _ply_header(stream)
    start = stream.tell()
    xyz = [list(fields).index(key) for key in (b'x', b'y', b'z')]
    if format == b'ascii':
        if len(data) - start < 6 * nv + 8 * nf - 1:
            raise ValueError('PLY data is too short for the declared vertex and face counts.')
        vertices, faces = _ascii_ply(stream, nv, nf, fields)
    else:
        endian = '<' if format == b'binary_little_endian' else '>'
        dtype = np.dtype([(f'f{i}', endian + code) for i, code in enumerate(fields.values())])
        face_dtype = np.dtype([('count', endian + count), ('ids', endian + index, 3)])
        face_start = start + nv * dtype.itemsize
        if len(data) != face_start + nf * face_dtype.itemsize:
            raise ValueError('PLY size does not match the declared vertex and triangle layout.')
        rows = np.frombuffer(data, dtype=dtype, count=nv, offset=start)
        vertices = np.column_stack([rows[f'f{i}'].astype(np.float64) for i in xyz])
        triangles = np.frombuffer(data, dtype=face_dtype, count=nf, offset=face_start)
        if not (triangles['count'] == 3).all():
            raise ValueError('PLY faces must be triangles. Triangulate the file before importing.')
        faces = triangles['ids']
    return indexed_mesh(vertices, faces, scale)
