import io
import json
import math
import struct
from pathlib import Path

import numpy as np
import pytest

from mini3d.core import create_box
from mini3d.export import encode_obj, encode_ply, encode_stl
from mini3d.export.formats import write_meshes
from mini3d.importers.formats import read_obj, read_ply, read_stl
from mini3d.importers.glb import read_glb
from mini3d.material import Material
from mini3d.validate import inspect_mesh


@pytest.mark.parametrize('read,encode', [
    (read_obj, encode_obj), (read_ply, encode_ply),
    (read_stl, encode_stl), (read_stl, lambda mesh: encode_stl(mesh, binary=False)),
])
def test_geometry_format_round_trip(read, encode) -> None:
    box = create_box([2, 3, 5])
    result = read(encode(box), 10.0)
    assert len(result.vertices) == 8 and len(result.faces) == 12
    assert result.bounds() == ((-10, -15, -25), (10, 15, 25))
    assert result.signed_volume() == 30_000 and inspect_mesh(result)['watertight']


def test_obj_relative_indices_and_stl_solid_binary_header() -> None:
    obj = b'mtllib outside.mtl\nv 0 0 0\nv 2 0 0 2\nv 0 1 0\nf -3/1/2 -2//2 -1/2/2 # retain winding\n'
    mesh = read_obj(obj, 1.0)
    assert mesh.surface_area() == .5 and mesh.faces.tolist() == [[0, 1, 2]]
    binary = encode_stl(create_box())
    assert read_stl(b'solid' + binary[5:], 1.0).signed_volume() == 1


@pytest.mark.parametrize('encoding', ['ascii', 'binary_big_endian'])
def test_ply_additional_scalar_properties_and_signed_indices(encoding: str) -> None:
    header = (f'ply\nformat {encoding} 1.0\nelement vertex 3\nproperty uchar red\nproperty double z\n'
              'property float x\nproperty float y\nelement face 1\nproperty list uchar int vertex_index\nend_header\n').encode()
    rows = [(255, 0, 0, 0), (25, 0, 2, 0), (0, 0, 0, 1)]
    if encoding == 'ascii':
        body = b'255 0 0 0\n25 0 2 0\n0 0 0 1\n3 0 1 2\n'
    else:
        body = b''.join(struct.pack('>Bdff', *row) for row in rows) + struct.pack('>Biii', 3, 0, 1, 2)
    mesh = read_ply(header + body, 1.0)
    assert mesh.surface_area() == 1 and mesh.faces.tolist() == [[0, 1, 2]]


def _glb(doc: dict, data: bytes) -> bytes:
    header = json.dumps(doc).encode('utf-8')
    header += b' ' * (-len(header) % 4)
    data += b'\0' * (-len(data) % 4)
    return (struct.pack('<4sIII4s', b'glTF', 2, 28 + len(header) + len(data), len(header), b'JSON')
            + header + struct.pack('<I4s', len(data), b'BIN\0') + data)


def _fixture() -> tuple[dict, bytes]:
    positions = ((0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1))
    binary = b'pad!' + b''.join(struct.pack('<5f', 8, *p, 9) for p in positions)
    binary += struct.pack('<12H', 0, 2, 1, 0, 1, 3, 0, 3, 2, 1, 2, 3)
    factor = math.sqrt(.5)
    document = {
        'asset': {'version': '2.0'}, 'scene': 0, 'scenes': [{'nodes': [0, 2]}],
        'nodes': [
            {'rotation': [0, 0, factor, factor], 'translation': [2, 3, 4], 'children': [1]},
            {'name': 'reflected', 'mesh': 0, 'matrix': [-2,0,0,0, 0,3,0,0, 0,0,4,0, 1,2,3,1]},
            {'name': 'plain', 'mesh': 0},
        ],
        'meshes': [{'primitives': [{'attributes': {'POSITION': 0}, 'indices': 1, 'material': 0}]}],
        'materials': [{'pbrMetallicRoughness': {'baseColorFactor': [.25, .6, .11, .5], 'metallicFactor': .8}}],
        'buffers': [{'byteLength': len(binary)}],
        'bufferViews': [
            {'buffer': 0, 'byteOffset': 4, 'byteLength': 80, 'byteStride': 20},
            {'buffer': 0, 'byteOffset': 84, 'byteLength': 24},
        ],
        'accessors': [
            {'type': 'VEC3', 'componentType': 5126, 'bufferView': 0, 'byteOffset': 4, 'count': 4},
            {'type': 'SCALAR', 'componentType': 5123, 'bufferView': 1, 'count': 12},
        ],
    }
    return document, binary


def test_glb_world_transform_units_and_mirrored_winding() -> None:
    doc, data = _fixture()
    raw = _glb(doc, data)
    with pytest.raises(ValueError, match='Several GLB mesh nodes'):
        read_glb(raw, 100., None, None)
    mesh, material = read_glb(raw, 100., 'reflected', None)
    assert material == Material((.25, .6, .11), .8, 1.)
    assert np.allclose(mesh.vertices, [[0, -700, 400], [0, -700, 200], [-300, -700, 400], [0, -1100, 400]])
    assert inspect_mesh(mesh)['watertight'] and mesh.signed_volume() == pytest.approx(4_000_000)
    assert read_glb(raw, 1., 2, None)[0].signed_volume() == pytest.approx(1 / 6)


def test_glb_rejects_invalid_layout_external_buffers_and_required_extensions() -> None:
    doc, data = _fixture()
    doc['accessors'][0]['byteOffset'] = 80
    with pytest.raises(ValueError, match='layout'):
        read_glb(_glb(doc, data), 1., 1, None)
    doc['buffers'][0]['uri'] = 'other.bin'
    with pytest.raises(ValueError, match='embedded buffer'):
        read_glb(_glb(doc, data), 1., 1, None)
    doc['extensionsRequired'] = ['KHR_draco_mesh_compression']
    with pytest.raises(ValueError, match='required extensions'):
        read_glb(_glb(doc, data), 1., 1, None)


def test_glb_selects_nonindexed_primitive() -> None:
    doc, data = _fixture()
    doc['accessors'][0]['count'] = 3
    doc['meshes'][0]['primitives'].append({'attributes': {'POSITION': 0}})
    raw = _glb(doc, data)
    with pytest.raises(ValueError, match='multiple primitives'):
        read_glb(raw, 1., 2, None)
    triangle, material = read_glb(raw, 2., 2, 1)
    assert material is None and triangle.faces.tolist() == [[0, 1, 2]] and triangle.surface_area() == 2


def test_exported_material_variants_share_accessors_and_use_opaque_pbr_factors() -> None:
    mesh = create_box()
    copper = Material((.86, .3, .08), .9, .4)
    stream = io.BytesIO()
    write_meshes(stream, [('bare', mesh), ('copper', mesh), ('also copper', mesh)], 'glb', materials={
        'copper': copper, 'also copper': copper,
    })
    raw = stream.getvalue()
    size, = struct.unpack_from('<I', raw, 12)
    gltf = json.loads(raw[20:20 + size])
    assert [n['mesh'] for n in gltf['nodes']] == [0, 1, 1]
    bare, painted = [m['primitives'][0] for m in gltf['meshes']]
    assert 'material' not in bare and bare['indices'] == painted['indices'] and bare['attributes'] == painted['attributes']
    assert gltf['buffers'][0]['byteLength'] == mesh.vertices.nbytes + mesh.faces.nbytes
    assert gltf['materials'] == [{'pbrMetallicRoughness': {
        'baseColorFactor': [.86, .3, .08, 1.], 'metallicFactor': .9, 'roughnessFactor': .4,
    }}]
