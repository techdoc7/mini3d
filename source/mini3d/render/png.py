"""8-bit non-interlaced PNG encoding without an imaging library."""

import struct
import zlib

_COLOR_TYPES = {1: 0, 3: 2, 4: 6}


def _chunk(tag: bytes, body: bytes) -> bytes:
    crc = zlib.crc32(body, zlib.crc32(tag))
    return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", crc)


def encode_png(width: int, height: int, pixels: bytes | bytearray | memoryview, *, channels: int = 3) -> bytes:
    """Encode packed, top-to-bottom grayscale/RGB/RGBA rows (up to 1024 per side).

    Example: ``encode_png(1, 1, bytes([255, 0, 0]))`` makes an opaque red RGB pixel.
    """
    if any(type(n) is not int or not 1 <= n <= 1024 for n in (width, height)):
        raise ValueError("Invalid PNG dimensions. Set width and height to integers from 1 to 1024.")
    if type(channels) is not int or channels not in _COLOR_TYPES:
        raise ValueError("Invalid PNG channels. Supply 1 (gray), 3 (RGB), or 4 (RGBA).")
    source = memoryview(pixels).cast("B")
    stride = width * channels
    if len(source) != stride * height:
        raise ValueError(f"Invalid PNG buffer length. Supply {stride * height} packed pixel bytes.")
    rows = bytearray((stride + 1) * height)
    for row in range(height):
        dest = row * (stride + 1) + 1  # Each row starts with a zero filter byte.
        rows[dest:dest + stride] = source[row * stride:(row + 1) * stride]
    header = struct.pack(">IIBBBBB", width, height, 8, _COLOR_TYPES[channels], 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", header) + _chunk(b"IDAT", zlib.compress(rows, 6)) + _chunk(b"IEND", b"")
