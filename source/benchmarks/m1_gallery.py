"""Fixed-camera wire projection for the M1 geometry proof; run as python -m benchmarks.m1_gallery."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import numpy as np
    from mini3d.core import Mesh


def _panel(mesh: Mesh, color: tuple[int, int, int], width: int, height: int) -> np.ndarray:
    import numpy as np

    # Orthographic screen basis: camera at (4, -6, 3), looking at the origin.
    eye = np.array([4., -6., 3.])
    eye /= np.linalg.norm(eye)
    right = np.cross([0., 0., 1.], eye)
    right /= np.linalg.norm(right)
    up = np.cross(eye, right)
    xy = mesh.vertices.astype(np.float64) @ np.stack((right, -up), axis=1)
    extent = np.ptp(xy, axis=0)
    xy -= (xy.min(axis=0) + xy.max(axis=0)) / 2
    xy *= min((width - 35) / extent[0], (height - 28) / extent[1])
    xy += [(width - 1) / 2, (height - 1) / 2]

    a, b, c = mesh.vertices[mesh.faces].astype(np.float64).transpose(1, 0, 2)
    front = (np.cross(b - a, c - a) @ eye) > 0
    faces = mesh.faces[front]
    edges = np.unique(np.sort(np.concatenate((faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]])), axis=1), axis=0)
    # Supersample just the triangle edges. This proof has no z-buffer or scene API.
    aa = 3
    pixels = np.empty((height * aa, width * aa, 3), dtype=np.uint8)
    pixels[:] = (18, 28, 40)
    for start, end in xy[edges] * aa:
        length = int(np.ceil(np.abs(end - start).max())) + 1
        x, y = np.rint(np.linspace(start, end, length)).astype(int).T
        pixels[y, x] = pixels[y + 1, x] = pixels[y, x + 1] = color
    return pixels.reshape(height, aa, width, aa, 3).mean(axis=(1, 3)).astype(np.uint8)


def gallery_pixels() -> np.ndarray:
    """Project six real meshes into an RGB array. E.g. ``gallery_pixels().shape == (344, 600, 3)``."""
    import numpy as np
    from mini3d.core import create_box, create_cone, create_cylinder, create_plane, create_sphere, create_torus

    meshes = (create_box([3, 2, 1.6]), create_sphere(segments=20, rings=12),
              create_cylinder(height=1.8, segments=18), create_cone(height=2.5, segments=18),
              create_torus(2, .65, segments=28, sides=12), create_plane([3, 2]))
    colors = [(123, 223, 233), (145, 211, 166), (251, 192, 121),
              (243, 157, 143), (178, 179, 245), (139, 207, 225)]
    image = np.empty((344, 600, 3), dtype=np.uint8)
    image[:] = (41, 57, 72)
    for index, (mesh, color) in enumerate(zip(meshes, colors)):
        x, y = (index % 3) * 200, (index // 3) * 172
        image[y + 1:y + 171, x + 1:x + 199] = _panel(mesh, color, 198, 170)
    return image


def _main() -> None:
    from mini3d.render import encode_png

    image = gallery_pixels()
    height, width, _ = image.shape
    file = Path(__file__).resolve().parents[1] / 'docs/images/m1-primitives.png'
    file.parent.mkdir(exist_ok=True)
    size = file.write_bytes(encode_png(width, height, memoryview(image)))
    print(f'{file.name}: {width} x {height} RGB, {size} bytes')


if __name__ == '__main__':
    _main()
