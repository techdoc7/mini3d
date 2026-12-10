"""Independent wire-format readers: exercise the files, not writer helpers."""

import json
import struct
import zlib
from collections.abc import Callable

import numpy as np
import pytest

from mini3d.core import Mesh, create_box, create_cone, transform
from mini3d.export import encode_glb, encode_obj, encode_ply, encode_stl
from mini3d.render import encode_png


def _obj(data: bytes) -> Mesh:
    lines = [line.split() for line in data.decode('ascii').splitlines()]
    return Mesh([[float(x) for x in row[1:]] for row in lines if row[0] == 'v'],
                [[int(x) - 1 for x in row[1:]] for row in lines if row[0] == 'f'])


def _ply(data: bytes) -> Mesh:
    header, buf = data.split(b'end_header\n', 1)
    assert header.startswith(b'ply\nformat binary_little_endian 1.0\n')
    elements = {row[1]: int(row[2]) for row in map(bytes.split, header.splitlines()) if row[0] == b'element'}
    offset = elements[b'vertex'] * 12
    vertices = list(struct.iter_unpack('<3f', buf[:offset]))
    faces = list(struct.iter_unpack('<B3I', buf[offset:]))
    assert len(faces) == elements[b'face'] and all(f[0] == 3 for f in faces)
    return Mesh(vertices, [f[1:] for f in faces])


def _stl(data: bytes) -> Mesh:
    if data.startswith(b'solid '):
        rows = [row.split() for row in data.splitlines()]
        vertices = np.array([[float(x) for x in r[1:]] for r in rows if r[0] == b'vertex'])
        normals = np.array([[float(x) for x in r[2:]] for r in rows if r[:2] == [b'facet', b'normal']])
        assert rows[-1][0] == b'endsolid'
    else:
        count, = struct.unpack_from('<I', data, 80)
        assert len(data) == 84 + count * 50
        records = list(struct.iter_unpack('<12fH', data[84:]))
        assert all(r[-1] == 0 for r in records)
        normals = np.array([r[:3] for r in records])
        vertices = np.array([r[3:12] for r in records]).reshape(-1, 3)
    a, b, c = vertices.reshape(-1, 3, 3).transpose(1, 0, 2)
    expected = np.cross(b - a, c - a)
    assert np.allclose(normals, expected / np.linalg.norm(expected, axis=1)[:, None], atol=1e-6)
    return Mesh(vertices, np.arange(len(vertices)).reshape(-1, 3))


def _glb(data: bytes) -> Mesh:
    magic, version, size = struct.unpack_from('<4sII', data)
    assert (magic, version, size) == (b'glTF', 2, len(data))
    json_size, kind = struct.unpack_from('<I4s', data, 12)
    assert kind == b'JSON' and json_size % 4 == 0
    gltf = json.loads(data[20:20 + json_size])
    bin_size, kind = struct.unpack_from('<I4s', data, 20 + json_size)
    buf = data[28 + json_size:]
    assert kind == b'BIN\0' and bin_size % 4 == 0 and len(buf) == bin_size
    assert gltf['asset']['version'] == '2.0' and gltf['buffers'][0]['byteLength'] == bin_size
    node = gltf['nodes'][gltf['scenes'][gltf['scene']]['nodes'][0]]
    primitive, = gltf['meshes'][node['mesh']]['primitives']
    assert primitive.get('mode', 4) == 4

    def accessor(index: int, fmt: str, kind: int, shape: str) -> list[tuple]:
        info = gltf['accessors'][index]
        view = gltf['bufferViews'][info['bufferView']]
        assert info['componentType'] == kind and info['type'] == shape and view['buffer'] == 0
        offset = view.get('byteOffset', 0) + info.get('byteOffset', 0)
        length = struct.calcsize(fmt) * info['count']
        assert offset % 4 == 0 and length <= view['byteLength'] and offset + length <= len(buf)
        return list(struct.iter_unpack(fmt, buf[offset:offset + length]))

    pos = primitive['attributes']['POSITION']
    vertices = np.array(accessor(pos, '<3f', 5126, 'VEC3'))
    assert np.array_equal(vertices.min(axis=0), gltf['accessors'][pos]['min'])
    assert np.array_equal(vertices.max(axis=0), gltf['accessors'][pos]['max'])
    indices = np.array(accessor(primitive['indices'], '<I', 5125, 'SCALAR')).reshape(-1, 3)
    frame = np.array(node['matrix']).reshape(4, 4, order='F')
    homogeneous = np.column_stack((vertices, np.ones(len(vertices))))
    world = (frame @ homogeneous.T).T[:, :3]
    assert np.allclose(world, vertices[:, [0, 2, 1]] * [0.001, 0.001, -0.001])
    mm = world[:, [0, 2, 1]] * [1000, -1000, 1000]
    return Mesh(mm, indices)


@pytest.mark.parametrize('encode,decode', [(encode_obj, _obj), (encode_ply, _ply), (encode_glb, _glb),
    (encode_stl, _stl), (lambda m: encode_stl(m, binary=False), _stl)])
def test_exported_geometry(encode: Callable, decode: Callable) -> None:
    def model() -> Mesh:
        return transform(create_cone(3, 7, 19), move=(4, -2, 8), rotate=(15, 20, 25))

    mesh = model()
    data = encode(mesh)
    assert data == encode(model())
    other = decode(data)
    assert np.allclose(other.bounds(), mesh.bounds())
    assert other.volume() == pytest.approx(mesh.volume(), rel=1e-6)
    assert other.surface_area() == pytest.approx(mesh.surface_area(), rel=1e-6)
    assert len(other.faces) == len(mesh.faces)


def test_glb_rejects_empty_geometry_and_unknown_units() -> None:
    with pytest.raises(ValueError, match='triangle'):
        encode_glb(Mesh([], []))
    with pytest.raises(ValueError, match='units'):
        encode_glb(create_box(), units='parsecs')


@pytest.mark.parametrize('units,metres', [('mm', .001), ('cm', .01), ('m', 1.), ('in', .0254)])
def test_glb_unit_scale(units: str, metres: float) -> None:
    buf = encode_glb(create_box(), units=units)
    size, = struct.unpack_from('<I', buf, 12)
    node = json.loads(buf[20:20 + size])['nodes'][0]
    frame = np.array(node['matrix']).reshape(4, 4, order='F')
    assert np.allclose(frame @ [1, 2, 3, 1], [metres, 3 * metres, -2 * metres, 1])


@pytest.mark.parametrize('channels,color_type', [(1, 0), (3, 2), (4, 6)])
def test_png_decodes_pixel_for_pixel(channels: int, color_type: int) -> None:
    width, height = 13, 7
    pixels = bytes(i % 251 for i in range(width * height * channels))
    png = encode_png(width, height, pixels, channels=channels)
    assert png[:8] == b'\x89PNG\r\n\x1a\n'
    offset = 8
    chunks = []
    while offset < len(png):
        size, tag = struct.unpack_from('>I4s', png, offset)
        body = png[offset + 8:offset + 8 + size]
        crc, = struct.unpack_from('>I', png, offset + 8 + size)
        assert crc == zlib.crc32(tag + body)
        chunks.append((tag, body))
        offset += 12 + size
    assert offset == len(png) and [tag for tag, _ in chunks] == [b'IHDR', b'IDAT', b'IEND']
    assert struct.unpack('>IIBBBBB', chunks[0][1]) == (width, height, 8, color_type, 0, 0, 0)
    raw = zlib.decompress(chunks[1][1])
    stride = width * channels
    assert raw == b''.join(b'\0' + pixels[i:i + stride] for i in range(0, len(pixels), stride))
    assert chunks[-1][1] == b'' and png == encode_png(width, height, pixels, channels=channels)


@pytest.mark.parametrize('width,height,channels,length', [(0, 1, 3, 0), (1, 1, 2, 2),
    (1, 1, 3, 4), (1, 1, 4, 3), (1025, 1, 1, 1025)])
def test_png_rejects_bad_dimensions_or_buffer(width: int, height: int, channels: int, length: int) -> None:
    with pytest.raises(ValueError):
        encode_png(width, height, bytes(length), channels=channels)
