"""Tiny bitmap text and image-space annotation; no external fonts or libraries."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .camera import Camera

if TYPE_CHECKING:
    import numpy as np

# Five bits per row, seven rows per glyph; bit 4 is the leftmost pixel.
_FONT = {
    'A': (14, 17, 17, 31, 17, 17, 17), 'B': (30, 17, 17, 30, 17, 17, 30),
    'C': (14, 17, 16, 16, 16, 17, 14), 'D': (30, 17, 17, 17, 17, 17, 30),
    'E': (31, 16, 16, 30, 16, 16, 31), 'F': (31, 16, 16, 30, 16, 16, 16),
    'G': (14, 17, 16, 23, 17, 17, 15), 'H': (17, 17, 17, 31, 17, 17, 17),
    'I': (31, 4, 4, 4, 4, 4, 31), 'J': (7, 2, 2, 2, 18, 18, 12),
    'K': (17, 18, 20, 24, 20, 18, 17), 'L': (16, 16, 16, 16, 16, 16, 31),
    'M': (17, 27, 21, 21, 17, 17, 17), 'N': (17, 25, 21, 19, 17, 17, 17),
    'O': (14, 17, 17, 17, 17, 17, 14), 'P': (30, 17, 17, 30, 16, 16, 16),
    'Q': (14, 17, 17, 17, 21, 18, 13), 'R': (30, 17, 17, 30, 20, 18, 17),
    'S': (15, 16, 16, 14, 1, 1, 30), 'T': (31, 4, 4, 4, 4, 4, 4),
    'U': (17, 17, 17, 17, 17, 17, 14), 'V': (17, 17, 17, 17, 17, 10, 4),
    'W': (17, 17, 17, 21, 21, 21, 10), 'X': (17, 17, 10, 4, 10, 17, 17),
    'Y': (17, 17, 10, 4, 4, 4, 4), 'Z': (31, 1, 2, 4, 8, 16, 31),
    '+': (0, 4, 4, 31, 4, 4, 0), ':': (0, 4, 4, 0, 4, 4, 0),
    ' ': (0, 0, 0, 0, 0, 0, 0),
}
AXIS = ((247, 146, 94), (108, 225, 159), (128, 181, 255))
ISSUE = (255, 71, 83)
CUT = (255, 190, 83)


def label(image: np.ndarray, text: str, x: int, y: int, color: tuple[int, int, int], scale: int = 1,
          *, space: int = 1) -> None:
    """Draw bitmap text clipped to the image. E.g. ``label(tile, 'TOP', 8, 8, (255,255,255))``."""
    import numpy as np

    h, w = image.shape[:2]
    for ch in text:
        glyph = np.array(_FONT.get(ch, _FONT[' ']))[:, None]
        mask = (glyph & (16 >> np.arange(5))) != 0
        dy, dx = np.nonzero(np.repeat(np.repeat(mask, scale, axis=0), scale, axis=1))
        px, py = x + dx, y + dy
        keep = (px >= 0) & (px < w) & (py >= 0) & (py < h)
        image[py[keep], px[keep]] = color
        x += (5 + space) * scale


def line(image: np.ndarray, a: np.ndarray, b: np.ndarray, color: tuple[int, int, int], thickness: int = 1) -> None:
    """Draw a short clipped overlay stroke. E.g. ``line(tile, start, end, ISSUE)``."""
    import numpy as np

    width, height = image.shape[1], image.shape[0]
    steps = min(2 * max(width, height), int(np.ceil(np.abs(b - a).max())) + 1)
    x, y = np.rint(np.linspace(a, b, steps)).astype(np.intp).T
    for dx, dy in ((0, 0), (1, 0), (0, 1))[:1 if thickness == 1 else 3]:
        col, row = x + dx, y + dy
        visible = (col >= 0) & (col < width) & (row >= 0) & (row < height)
        image[row[visible], col[visible]] = color


def axis_labels(image: np.ndarray, camera: Camera) -> None:
    """Draw a positive-axis triad with in/out labels. E.g. ``axis_labels(panel, camera)``."""
    import numpy as np

    h, w = image.shape[:2]
    length = 18. if min(h, w) >= 180 else 9.
    origin = np.array([length + 12, h - length - 4])
    for axis, key in enumerate('XYZ'):
        x, y, z = camera.basis[axis]
        if not (x or y):
            text = '+' + key + (' OUT' if z > 0 else ' IN')
            label(image, text, min(w - 6 * len(text) - 2, int(origin[0] + length + 8)), h - 12, AXIS[axis])
            continue
        direction = np.array([x, -y])
        end = origin + length * direction
        unit = direction / np.linalg.norm(direction)
        normal = np.array([-unit[1], unit[0]])
        line(image, origin, end, AXIS[axis], 2 if length > 10 else 1)
        for side in (-1, 1):
            line(image, end - 3.5 * unit + side * 2.2 * normal, end, AXIS[axis])
        lx = int(end[0] + (4 if unit[0] >= -.25 else -8))
        ly = int(end[1] + (2 if unit[1] >= .25 else -8))
        label(image, key, lx, ly, AXIS[axis])
