"""Private worker format: sized JSON records and little-endian arrays."""

import json
import struct
from typing import BinaryIO

from mini3d.core import Mesh
from mini3d.registry import canonical_json

MAX_REQUEST_BYTES = 32_000_000


def read_exact(stream: BinaryIO, size: int) -> bytes:
    """Read a full record or fail. E.g. ``read_exact(stream, 4)`` for a uint32 length."""
    data = stream.read(size)
    if len(data) != size:
        raise ValueError('Incomplete geometry worker output. Retry the call.')
    return data


def read_record(stream: BinaryIO, limit: int = 65_536) -> dict:
    """Read one size-bounded JSON object. E.g. ``read_record(stream)['checks']``."""
    size, = struct.unpack('<I', read_exact(stream, 4))
    if size > limit:
        raise ValueError('Worker report exceeds its size limit. Use a smaller target.')
    record = json.loads(read_exact(stream, size))
    if type(record) is not dict:
        raise ValueError('Invalid geometry worker report. Retry the call.')
    return record


def write_record(stream: BinaryIO, record: dict, *, limit: int = 65_536) -> None:
    """Frame a JSON object. E.g. ``write_record(stream, {'faces': 12})``."""
    data = canonical_json(record)
    if len(data) > limit:
        raise ValueError('Geometry worker record exceeds its byte limit. Use a smaller target or split the batch.')
    stream.write(struct.pack('<I', len(data)))
    stream.write(data)


def read_mesh(stream: BinaryIO, vertices: int, faces: int) -> Mesh:
    """Read exactly the planned payload. E.g. ``read_mesh(stream, 8, 12)`` for a box."""
    import numpy as np

    points = read_exact(stream, 12 * vertices)
    triangles = read_exact(stream, 12 * faces)
    return Mesh(np.frombuffer(points, dtype='<f4').reshape(-1, 3), np.frombuffer(triangles, dtype='<u4').reshape(-1, 3))
