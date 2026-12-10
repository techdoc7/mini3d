"""Build the labeled sheet and the report from a single, read-only scene snapshot."""

from __future__ import annotations

import hashlib
from typing import TYPE_CHECKING

from mini3d.core import Mesh
from mini3d.registry import RENDER_AA_VIEWPORT, RENDER_VIEW, RENDER_VIEWS
from mini3d.validate.inspect import preview_report
from .camera import Camera
from .geometry import CLIP_TOLERANCE, clip_lines, clip_triangles, face_quotas, preview_triangles
from .overlay import CUT, ISSUE, axis_labels, label, line
from .png import encode_png
from .raster import FRAGMENTS, edge_weights, rasterize

if TYPE_CHECKING:
    import numpy as np

_BACKGROUND = (22, 31, 43)
_BAND = (15, 23, 34)
_DIVIDER = (43, 57, 72)
_INK = (229, 237, 248)
_WIRE = (13, 21, 34)
_PALETTE = ((151, 192, 234), (159, 217, 202), (227, 185, 127), (194, 180, 234),
            (228, 165, 179), (180, 212, 147), (131, 211, 233), (231, 188, 146))
_MARK_LIMIT = 256


def _frame_box(bbox: list | None) -> tuple[np.ndarray, float, np.ndarray]:
    import numpy as np

    lo, hi = np.asarray(bbox if bbox is not None else [[-1, -1, -1], [1, 1, 1]], dtype=np.float64)
    extent = hi - lo
    scale = float(extent.max()) or 1.
    return lo + extent / 2, scale, extent / scale


def _planes(spans: np.ndarray, center: np.ndarray, scale: float, region: bool,
            section: dict | None) -> tuple[np.ndarray, np.ndarray | None]:
    import numpy as np

    planes = []
    if region:
        for i, axis in enumerate(np.eye(3)):
            planes.extend(([*axis, spans[i] / 2], [*-axis, spans[i] / 2]))
    cut = None
    if section is not None:
        normal = np.asarray(section['normal'], dtype=np.float64)
        normal /= np.max(np.abs(normal))
        normal /= np.linalg.norm(normal)
        cut = np.r_[normal, (section['offset'] - np.dot(center, normal)) / scale]
        planes.append(cut)
    return np.asarray(planes, dtype=np.float64).reshape(-1, 4), cut


def _candidates(mesh: Mesh, box: list | None) -> np.ndarray:
    import numpy as np

    faces = mesh.faces
    if box is None or not len(faces):
        return faces
    v = mesh.vertices
    low, high = np.asarray(box, dtype=np.float64)
    kept = []
    for start in range(0, len(faces), 32768):
        batch = faces[start:start + 32768]
        triangles = v[batch]
        overlap = (triangles.max(axis=1) >= low) & (triangles.min(axis=1) <= high)
        kept.append(batch[overlap.all(axis=1)])
    return np.concatenate(kept)


def _markers(mesh: Mesh, issues: list[dict], allowance: int) -> tuple[list, list, int]:
    vertices, faces = mesh.vertices, mesh.faces
    lines, points = [], []
    available = 0
    for issue in issues:
        edges = issue.get('edges', ())
        ids = [*issue.get('faces', []), *(i for pair in issue.get('face_pairs', ()) for i in pair)]
        samples = issue['locations'] if not edges else []
        available += len(edges) + 3 * len(ids) + len(samples)
        for edge in edges:
            if len(lines) + len(points) < allowance:
                lines.append(vertices[edge])
        for face in ids:
            triangle = vertices[faces[face]]
            for i in range(3):
                if len(lines) + len(points) < allowance:
                    lines.append(triangle[[i, (i + 1) % 3]])
        for point in samples:
            if len(lines) + len(points) < allowance:
                points.append(point)
    return lines, points, available


def _shade(triangles: np.ndarray, normals: np.ndarray, colors: np.ndarray, camera: Camera, mode: str) -> np.ndarray:
    import numpy as np

    if mode == 'normals':
        return (normals * .5 + .5) * 255
    toward = camera.basis[:, 2]
    facing = normals @ toward
    if camera.distance is not None:
        facing = facing * camera.distance - np.einsum('ij,ij->i', normals, triangles.mean(axis=1))
    light = camera.basis @ np.array([-.34, .52, .78])
    light /= np.linalg.norm(light)
    diffuse = (normals @ light) * np.where(facing >= 0, 1, -1)
    return colors * (.39 + .61 * np.maximum(0, diffuse[:, None]))


def _paint(viewport: np.ndarray, camera: Camera, tris: np.ndarray, normals: np.ndarray, colors: np.ndarray,
           cuts: np.ndarray | None, options: dict) -> None:
    import numpy as np

    height, width = viewport.shape[:2]
    samples = 2 if max(height, width) <= RENDER_AA_VIEWPORT else 1
    projected = camera.project(tris)
    projected[..., :2] *= samples
    w, h = width * samples, height * samples
    owner, depth = rasterize(projected, w, h)
    rows, cols = np.nonzero(owner >= 0)
    if not len(rows):
        return
    pixels = viewport
    if samples > 1:
        pixels = np.empty((h, w, 3), dtype=np.uint8)
        pixels[:] = _BACKGROUND
    mode = options['mode']
    shaded = _shade(tris, normals, colors, camera, mode) if mode != 'depth' else None
    wireframe = options['wireframe']
    for start in range(0, len(rows), FRAGMENTS):
        y, x = rows[start:start + FRAGMENTS], cols[start:start + FRAGMENTS]
        indices = owner[y, x]
        if mode == 'depth':
            value = 45 + 210 * camera.depth_level(depth[y, x])
            rgb = np.repeat(value[:, None], 3, axis=1)
        else:
            rgb = shaded[indices]
        if wireframe or cuts is not None:
            wire, rim = edge_weights(projected[indices], x, y, cuts[indices] if cuts is not None else None, samples)
            if wireframe:
                rgb = rgb * (1 - wire[:, None]) + wire[:, None] * _WIRE
            if rim is not None:
                rgb = rgb * (1 - rim[:, None]) + rim[:, None] * CUT
        pixels[y, x] = np.rint(np.clip(rgb, 0, 255)).astype(np.uint8)
    if samples > 1:
        summed = pixels.reshape(height, samples, width, samples, 3).sum(axis=(1, 3), dtype=np.uint16)
        viewport[:] = (summed + 2) // 4


def _panel(canvas: np.ndarray, view: str, spans: np.ndarray, tris: np.ndarray, normals: np.ndarray,
           colors: np.ndarray, cuts: np.ndarray | None, markers: tuple[np.ndarray, np.ndarray], options: dict,
           *, preview: bool) -> None:
    import numpy as np

    h, w = canvas.shape[:2]
    compact = min(h, w) < 178
    lines, points = markers
    marked = bool(len(lines) or len(points))
    margin = 4 if compact else 10
    header = (22 if marked or cuts is not None else 14) if compact else 30
    footer = 29 if compact else 51
    canvas[:] = _BACKGROUND
    canvas[:header] = _BAND
    canvas[-footer:] = _BAND
    canvas[header - 1] = canvas[-footer] = _DIVIDER
    viewport = canvas[header:-footer, margin:-margin]
    camera = Camera.fit(view, spans, viewport.shape[1], viewport.shape[0], shared_scale=options['views'] == RENDER_VIEW)
    if len(tris):
        _paint(viewport, camera, tris, normals, colors, cuts, options)
    else:
        text = 'CLIPPED' if options['section'] or type(options['focus']) is dict else 'EMPTY'
        label(viewport, text, max(1, (viewport.shape[1] - 6 * len(text)) // 2),
              max(1, (viewport.shape[0] - 7) // 2), (136, 154, 176))
    for a, b in camera.project(lines)[..., :2]:
        line(viewport, a, b, ISSUE, 2)
    for x, y in camera.project(points)[..., :2]:
        line(viewport, np.array([x - 3, y]), np.array([x + 3, y]), ISSUE, 2)
        line(viewport, np.array([x, y - 3]), np.array([x, y + 3]), ISSUE, 2)

    title = view.upper()
    label(canvas, title, margin, 3 if compact else 7, _INK, 1 if compact else 2,
          space=0 if compact and 6 * len(title) + 2 * margin > w else 1)
    badges = []
    if marked:
        badges.append(('ISSUE' if compact else 'RED: ISSUE', ISSUE))
    if cuts is not None:
        badges.append(('CUT', CUT))
    for index, (text, color) in enumerate(badges):
        x = margin + index * 32 if compact else w - 6 * len(text) - margin
        y = 13 if compact else h - 12 - 11 * index
        label(canvas, text, x, y, color)
    mode = options['mode']
    status = 'PREVIEW' if preview else ('NEAR WHITE' if mode == 'depth' else mode.upper() if mode != 'solid' else '')
    if status and not compact:
        x = w - 6 * len(status) - margin
        if x > margin + 12 * len(title):
            label(canvas, status, x, 11, (157, 177, 201))
    axis_labels(canvas, camera)


def render_scene(meshes: list[tuple[list[str], Mesh]], options: dict, cap: int, *,
                 colors_by_name: dict[str, list[float]] | None = None) -> tuple[bytes, dict]:
    """Render validated options to one PNG. E.g. ``render_scene([(['part'], mesh)], options, 150000)``."""
    import numpy as np
    from mini3d.scene.inspection import inspection_totals, inspection_warnings

    highlight = options['highlight_issues']
    reports = {name: report for names, mesh in meshes for report in [preview_report(mesh, highlight)] for name in names}
    source = inspection_totals(reports)
    del source['objects']
    region = options['focus'] if type(options['focus']) is dict else None
    box = [region['min'], region['max']] if region is not None else None
    frame_box = box if box is not None else source['bbox']
    center, scale, spans = _frame_box(frame_box)
    planes, cut = _planes(spans, center, scale, region is not None, options['section'])
    faces = [_candidates(mesh, box) for _, mesh in meshes]
    counts = [len(f) for f in faces]
    quotas = face_quotas(counts, cap)
    parts, colors, lines, points = [], [], [], []
    preview_faces = marks = 0
    for (names, mesh), selected, quota in zip(meshes, faces, quotas):
        tris = preview_triangles(mesh.vertices, selected, quota)
        preview_faces += len(tris)
        tris, _ = clip_triangles((tris - center) / scale, planes)
        parts.append(tris)
        color = colors_by_name.get(names[0]) if colors_by_name is not None else None
        if color is None:
            color = _PALETTE[hashlib.sha256(names[0].encode('utf-8', errors='surrogatepass')).digest()[0] % len(_PALETTE)]
        else:
            # Base-color factors are linear RGB. The solid preview uses display RGB for its colors.
            linear = np.asarray(color)
            color = 255 * np.where(linear <= .0031308, 12.92 * linear, 1.055 * linear**(1 / 2.4) - .055)
        colors.append(np.broadcast_to(color, (len(tris), 3)))
        if highlight:
            a, b, count = _markers(mesh, reports[names[0]]['issues'], _MARK_LIMIT - len(lines) - len(points))
            lines.extend(a)
            points.extend(b)
            marks += count
    kept = len(lines) + len(points)
    xyz = (np.asarray(lines, dtype=np.float64).reshape(-1, 2, 3) - center) / scale
    dots = (np.asarray(points, dtype=np.float64).reshape(-1, 3) - center) / scale
    xyz = clip_lines(xyz, planes)
    dots = dots[((dots @ planes[:, :3].T) <= planes[:, 3] + CLIP_TOLERANCE).all(axis=1)]
    tris = np.concatenate(parts) if parts else np.empty((0, 3, 3))
    rgb = np.concatenate(colors) if colors else np.empty((0, 3))
    del parts, colors
    a, b, c = tris.transpose(1, 0, 2)
    normals = np.cross(b - a, c - a)
    length = np.linalg.norm(normals, axis=1)
    np.divide(normals, length[:, None], out=normals, where=length[:, None] > 0)
    cuts = None
    if cut is not None:
        on = np.abs(tris @ cut[:3] - cut[3]) <= CLIP_TOLERANCE
        cuts = np.roll(on, 1, axis=1) & np.roll(on, 2, axis=1) & ~on.all(axis=1)[:, None]

    size = options['size']
    picture = np.empty((size, size, 3), dtype=np.uint8)
    picture[:] = _DIVIDER
    views = list(RENDER_VIEWS[1:]) if options['views'] == RENDER_VIEW else [options['views']]
    lo, hi = size // 2 - 1, size // 2 + 1
    tiles = [picture[:lo, :lo], picture[:lo, hi:], picture[hi:, :lo], picture[hi:, hi:]] if len(views) == 4 else [picture]
    preview = counts != quotas
    for name, tile in zip(views, tiles):
        _panel(tile, name, spans, tris, normals, rgb, cuts, (xyz, dots), options, preview=preview)

    warnings = inspection_warnings(reports)
    if preview:
        warnings.append(f'Preview LOD: {preview_faces:,} of {sum(counts):,} candidate triangles retained before clipping.')
    if marks > kept:
        warnings.append('Issue overlays capped; use inspect for additional locations.')
    complete = all(report['checks']['self_intersections']['complete'] for report in reports.values()) if highlight else None
    source.update(views=views, mode=options['mode'], width=size, height=size, frame_bbox=frame_box,
                  preview_lod=preview, preview_faces=preview_faces, preview_face_cap=cap, drawn_faces=len(tris),
                  intersection_search_complete=complete, warnings=warnings)
    return encode_png(size, size, memoryview(picture)), source
