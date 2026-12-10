"""Read a static GLB 2.0 triangle primitive and bake its world transform."""

from __future__ import annotations

import math
import struct
from typing import TYPE_CHECKING

from mini3d.jsonio import decode_json
from mini3d.material import Material
from mini3d.registry import MAX_GLB_JSON_BYTES, MAX_IMPORT_ELEMENTS
from .geometry import check_size, indexed_mesh

if TYPE_CHECKING:
    import numpy as np
    from mini3d.core import Mesh

_MAX_NODES = 4096
_MAX_DEPTH = 128
_COMPONENTS = {5121: 'u1', 5123: '<u2', 5125: '<u4', 5126: '<f4'}


def _object(value: object, label: str) -> dict:
    if type(value) is not dict:
        raise ValueError(f'GLB {label} must be an object.')
    return value


def _list(value: object, label: str) -> list:
    if type(value) is not list:
        raise ValueError(f'GLB {label} must be an array.')
    return value


def _uint(value: object, label: str) -> int:
    if type(value) is not int or value < 0:
        raise ValueError(f'GLB {label} must be a nonnegative integer.')
    return value


def _entry(items: object, index: object, label: str) -> dict:
    records = _list(items, label)
    idx = _uint(index, f'{label} index')
    if idx >= len(records):
        raise ValueError(f'GLB {label} index is out of range.')
    return _object(records[idx], f'{label} entry')


def _numbers(value: object, size: int, label: str) -> list[float]:
    values = _list(value, label)
    if len(values) != size or any(type(x) not in (float, int) or not math.isfinite(x) for x in values):
        raise ValueError(f'GLB {label} must contain {size} finite numbers.')
    return values


def _chunks(data: bytes) -> tuple[dict, memoryview]:
    if len(data) < 28 or struct.unpack_from('<4sII', data) != (b'glTF', 2, len(data)):
        raise ValueError('Invalid GLB header. Use a complete glTF 2.0 binary file.')
    size, kind = struct.unpack_from('<I4s', data, 12)
    if kind != b'JSON' or not 0 < size <= MAX_GLB_JSON_BYTES or size % 4 or 28 + size > len(data):
        raise ValueError(f'Invalid GLB JSON chunk: use aligned embedded JSON up to {MAX_GLB_JSON_BYTES:,} bytes.')
    offset = 20 + size
    length, kind = struct.unpack_from('<I4s', data, offset)
    if kind != b'BIN\0' or length % 4 or offset + 8 + length != len(data):
        raise ValueError('Invalid GLB binary chunk. Use a GLB with one embedded BIN chunk.')
    doc = _object(decode_json(data[20:offset]), 'document')
    asset = _object(doc.get('asset'), 'asset')
    if asset.get('version') != '2.0' or asset.get('minVersion', '2.0') not in ('2.0', '1.0'):
        raise ValueError('GLB asset must be glTF 2.0.')
    if _list(doc.get('extensionsRequired', []), 'extensionsRequired'):
        raise ValueError('GLB required extensions are unsupported. Export uncompressed static geometry.')
    buffers = _list(doc.get('buffers'), 'buffers')
    if len(buffers) != 1 or 'uri' in (buffer := _entry(buffers, 0, 'buffer')):
        raise ValueError('GLB needs one embedded buffer; external and data URIs are unsupported.')
    used = _uint(buffer.get('byteLength'), 'buffer byteLength')
    if not 0 <= length - used <= 3:
        raise ValueError('GLB buffer length does not match the embedded BIN chunk.')
    return doc, memoryview(data)[offset + 8:offset + 8 + used]


def _node_matrix(node: dict) -> np.ndarray:
    import numpy as np

    if 'matrix' in node:
        if any(k in node for k in ('translation', 'rotation', 'scale')):
            raise ValueError('GLB node must use a matrix or translation/rotation/scale, not both.')
        matrix = np.array(_numbers(node['matrix'], 16, 'node matrix'), dtype=np.float64).reshape(4, 4).T
        if not np.array_equal(matrix[3], [0, 0, 0, 1]):
            raise ValueError('GLB node matrix must be affine.')
        return matrix
    x, y, z, w = _numbers(node.get('rotation', [0, 0, 0, 1]), 4, 'node rotation')
    length = math.hypot(x, y, z, w)
    if not math.isclose(length, 1.0, rel_tol=1e-5):
        raise ValueError('GLB rotation must be a unit quaternion.')
    x, y, z, w = (t / length for t in (x, y, z, w))
    matrix = np.eye(4)
    matrix[:3, :3] = [
        [1 - 2 * (y*y + z*z), 2 * (x*y - z*w), 2 * (x*z + y*w)],
        [2 * (x*y + z*w), 1 - 2 * (x*x + z*z), 2 * (y*z - x*w)],
        [2 * (x*z - y*w), 2 * (y*z + x*w), 1 - 2 * (x*x + y*y)],
    ]
    matrix[:3, :3] *= _numbers(node.get('scale', [1, 1, 1]), 3, 'node scale')
    matrix[:3, 3] = _numbers(node.get('translation', [0, 0, 0]), 3, 'node translation')
    return matrix


def _selected_node(doc: dict, selector: str | int | None) -> tuple[dict, np.ndarray]:
    import numpy as np

    nodes = _list(doc.get('nodes'), 'nodes')
    if len(nodes) > _MAX_NODES:
        raise ValueError(f'GLB exceeds {_MAX_NODES:,} nodes. Export a smaller scene.')
    scene = _entry(doc.get('scenes'), doc.get('scene', 0), 'scene')
    roots = _list(scene.get('nodes', []), 'scene nodes')
    if len(roots) > len(nodes):
        raise ValueError('GLB scene contains repeated or invalid root nodes.')
    identity = np.eye(4)
    stack = [(index, identity, 1) for index in reversed(roots)]
    visited = set()
    selected = None
    while stack:
        index, parent, depth = stack.pop()
        node = _entry(nodes, index, 'node')
        if index in visited or depth > _MAX_DEPTH:
            raise ValueError('GLB node hierarchy must be a tree with depth at most 128.')
        visited.add(index)
        with np.errstate(over='ignore', invalid='ignore'):
            matrix = parent @ _node_matrix(node)
        if not np.isfinite(matrix).all():
            raise ValueError('GLB world transform became nonfinite. Rescale the source scene.')
        match = index if type(selector) is int else node.get('name')
        if 'mesh' in node and (selector is None or selector == match):
            if selected is not None:
                raise ValueError('Several GLB mesh nodes match. Supply a unique node name or zero-based node index.')
            selected = node, matrix
        children = _list(node.get('children', []), 'node children')
        if len(stack) + len(visited) + len(children) > len(nodes):
            raise ValueError('GLB node hierarchy contains repeated or invalid nodes.')
        stack.extend((child, matrix, depth + 1) for child in reversed(children))
    if selected is None:
        raise ValueError('No matching GLB mesh node in the active scene. Check the node name or index.')
    return selected


def _accessor(doc: dict, data: memoryview, idx: object, *, position: bool) -> np.ndarray:
    import numpy as np

    accessor = _entry(doc.get('accessors'), idx, 'accessor')
    if 'sparse' in accessor or accessor.get('normalized', False) is not False:
        raise ValueError('Sparse and normalized GLB accessors are unsupported.')
    component = _uint(accessor.get('componentType'), 'accessor componentType')
    kind, width, valid = ('VEC3', 3, (5126,)) if position else ('SCALAR', 1, (5121, 5123, 5125))
    if accessor.get('type') != kind or component not in valid:
        raise ValueError('GLB needs float32 VEC3 positions and unsigned scalar indices.')
    count = _uint(accessor.get('count'), 'accessor count')
    if not 0 < count <= MAX_IMPORT_ELEMENTS * (1 if position else 3):
        raise ValueError('GLB accessor count is empty or exceeds the import limit.')
    view = _entry(doc.get('bufferViews'), accessor.get('bufferView'), 'bufferView')
    if _uint(view.get('buffer'), 'bufferView buffer') != 0:
        raise ValueError('GLB accessor must reference the embedded buffer.')
    offset = _uint(view.get('byteOffset', 0), 'bufferView byteOffset')
    span = _uint(view.get('byteLength'), 'bufferView byteLength')
    start = _uint(accessor.get('byteOffset', 0), 'accessor byteOffset')
    dtype = np.dtype(_COMPONENTS[component])
    size = width * dtype.itemsize
    stride = _uint(view.get('byteStride', size), 'bufferView byteStride')
    if (not size <= stride <= 252 or stride % dtype.itemsize or ('byteStride' in view and (not position or stride % 4))
            or start % dtype.itemsize or (offset + start) % dtype.itemsize or offset + span > len(data)
            or start + (count - 1) * stride + size > span):
        raise ValueError('GLB accessor layout exceeds its buffer view or has invalid stride/alignment.')
    return np.ndarray((count, width), dtype=dtype, buffer=data, offset=offset + start, strides=(stride, dtype.itemsize))


def _material(doc: dict, primitive: dict) -> Material | None:
    if 'material' not in primitive:
        return None
    source = _entry(doc.get('materials'), primitive['material'], 'material')
    factors = _object(source.get('pbrMetallicRoughness', {}), 'pbrMetallicRoughness')
    color = _numbers(factors.get('baseColorFactor', [1, 1, 1, 1]), 4, 'baseColorFactor')
    if not 0 <= color[3] <= 1:
        raise ValueError('GLB baseColorFactor alpha must be in [0, 1].')
    return Material(tuple(color[:3]), factors.get('metallicFactor', 1.), factors.get('roughnessFactor', 1.))


def read_glb(data: bytes, scale: float, selector: str | int | None, primitive_index: int | None) -> tuple[Mesh, Material | None]:
    import numpy as np

    doc, binary = _chunks(data)
    node, world = _selected_node(doc, selector)
    mesh = _entry(doc.get('meshes'), node['mesh'], 'mesh')
    primitives = _list(mesh.get('primitives'), 'mesh primitives')
    if primitive_index is None and len(primitives) > 1:
        raise ValueError('GLB mesh has multiple primitives. Select one with a zero-based primitive index.')
    primitive = _entry(primitives, 0 if primitive_index is None else primitive_index, 'primitive')
    if _uint(primitive.get('mode', 4), 'primitive mode') != 4 or 'targets' in primitive or 'skin' in node:
        raise ValueError('GLB supports static triangles only. Bake skins/morphs and triangulate before importing.')
    attributes = _object(primitive.get('attributes'), 'primitive attributes')
    positions = _accessor(doc, binary, attributes.get('POSITION'), position=True)
    indices = _accessor(doc, binary, primitive['indices'], position=False) if 'indices' in primitive else None
    count = len(positions) if indices is None else len(indices)
    if count % 3:
        raise ValueError('GLB triangle index count must be divisible by three.')
    check_size(len(positions), count // 3)
    if indices is None:
        indices = np.arange(count, dtype=np.uint32)
    faces = indices.reshape(-1, 3)
    with np.errstate(over='ignore', invalid='ignore', under='ignore'):
        orientation, _ = np.linalg.slogdet(world[:3, :3])
        if not orientation or not math.isfinite(orientation):
            raise ValueError('GLB world transform collapses an axis. Export a non-singular transform.')
        points = positions.astype(np.float64) @ world[:3, :3].T + world[:3, 3]
    if orientation < 0:
        faces = faces[:, ::-1]
    # glTF world Y-up metres -> right-handed Z-up scene coordinates.
    vertices = points[:, [0, 2, 1]]
    vertices[:, 1] *= -1
    return indexed_mesh(vertices, faces, scale), _material(doc, primitive)
