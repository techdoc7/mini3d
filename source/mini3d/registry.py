"""Operation contracts shared by geometry, reference generation, and future tools."""

from __future__ import annotations

import json
import math
import re
from collections.abc import Sequence
from numbers import Integral, Real
from typing import Any

Schema = dict[str, Any]

# Immutable Python defaults also feed the JSON schemas below.
BOX_SIZE = (1, 1, 1)
PLANE_SIZE = (1, 1)
RADIUS = 1.0
HEIGHT = 1.0
SEGMENTS = 32
RINGS = 16
MAJOR_RADIUS = 2.0
MINOR_RADIUS = 0.5
SIDES = 16
MOVE = (0, 0, 0)
ROTATE = (0, 0, 0)
SCALE = (1, 1, 1)
MIRROR_NORMAL = (1, 0, 0)
MIRROR_OFFSET = 0.
ARRAY_PATTERNS = ('linear', 'polar', 'grid')
ARRAY_COUNTS = (2, 2, 1)
ARRAY_COUNT = 2
ARRAY_AXIS = (0, 0, 1)
ARRAY_ANGLE = 360.
MAX_ARRAY_COPIES = 512
MAX_ARRAY_ELEMENTS = 1_000_000
BOOLEAN_MODES = ('union', 'subtract', 'intersect')
BOOLEAN_BACKENDS = ('auto', 'builtin', 'manifold3d')
BUILTIN_INPUT_FACES = 4096
BUILTIN_OUTPUT_FACES = 64_000
FAST_INPUT_FACES = 250_000
FAST_OUTPUT_FACES = 500_000
BOOLEAN_GROWTH_RESERVE = 24
BOOLEAN_MIN_RESERVE = 256
BOOLEAN_EPSILON = 5e-8
BOOLEAN_WELD = 4 * BOOLEAN_EPSILON
BOOLEAN_RETRY_WELD = 8 * BOOLEAN_EPSILON
BSP_CLASSIFICATIONS = 3_000_000
BSP_FRAGMENTS = 180_000
BSP_STITCH_TESTS = 4_000_000
MAX_PROFILE_POINTS = 512
MAX_PROFILE_HOLES = 16
MAX_PROFILE_CAP_TESTS = 12_000_000
MAX_LOFT_SECTIONS = 64
MAX_SWEEP_STATIONS = 256
MAX_PROFILE_MESH_ELEMENTS = 600_000
EXTRUSION_HEIGHT = 1.
REVOLVE_ANGLE = 360.
REVOLVE_SEGMENTS = 64
SWEEP_UP = (0, 1, 0)
SWEEP_CLOSED = False
BEVEL_WIDTH = .1
MAX_BEVEL_INPUT_FACES = 2048
MAX_BEVEL_EDGES = 256
MAX_BEVEL_OUTPUT_FACES = 64_000
SUBDIVIDE_LEVELS = 1
MAX_SUBDIVIDE_LEVELS = 4
SMOOTH_METHODS = ('taubin', 'laplacian')
SMOOTH_ITERATIONS = 1
MAX_SMOOTH_ITERATIONS = 50
SMOOTH_STRENGTH = .5
TAUBIN_PASS_BAND = .1
PIN_BOUNDARY = True
SIMPLIFY_RATIO = .5
MAX_MODIFIER_ELEMENTS = 1_000_000
MAX_COLLAPSE_VISITS = 20_000_000
SDF_SHAPES = ('sphere', 'box', 'capsule', 'torus', 'cylinder', 'plane')
SDF_DOMAINS = ('twist', 'bend', 'repeat', 'noise_displace')
SDF_SIZE = (2, 2, 2)
SDF_HEIGHT = 2.
SDF_NORMAL = (0, 0, 1)
SDF_START = (0, 0, -1)
SDF_END = (0, 0, 1)
SDF_OFFSET = 0.
SDF_SMOOTHNESS = 0.
SDF_AMOUNT = 0.
SDF_FREQUENCY = 1.
SDF_SEED = 0
SDF_RESOLUTION = 64
SDF_CHUNK = 24
SDF_ALLOW_OPEN = False
MIN_SDF_RESOLUTION = 8
MAX_SDF_RESOLUTION = 512
MIN_SDF_CHUNK = 4
MAX_SDF_CHUNK = 32
MAX_SDF_NODES = 256
MAX_SDF_DEPTH = 48
MAX_SDF_WORK = 640_000_000
MAX_SDF_VERTICES = 300_000
MAX_SDF_TRIANGLES = 512_000
UNIT_METRES = {"mm": 0.001, "cm": 0.01, "m": 1.0, "in": 0.0254}
DEFAULT_UNITS = 'mm'
MAX_BATCH = 256
MAX_HISTORY = 4096
MAX_LOG_BYTES = 8_000_000
EXPORT_FORMAT = 'glb'
EXPORT_FORMATS = (EXPORT_FORMAT, 'obj', 'stl', 'stl_ascii', 'ply')
IMPORT_FORMATS = ('auto', 'obj', 'stl', 'ply', 'glb')
MAX_IMPORT_FILE_BYTES = 24_000_000
MAX_IMPORT_MESH_BYTES = 4_500_000
MAX_IMPORT_ELEMENTS = 300_000
MAX_GLB_JSON_BYTES = 1_048_576
MATERIAL_COLOR = (1., 1., 1.)
MATERIAL_METALLIC = 0.
MATERIAL_ROUGHNESS = .5
HISTORY_ACTIONS = ('list', 'undo', 'redo', 'goto')
HELP_TOPIC = 'overview'
HELP_TOPICS = ('overview', 'workflow', 'ops', 'errors', 'limits', 'recipes', 'rendering', 'validation', 'booleans', 'profiles', 'modifiers', 'sdf', 'interchange', 'session', 'cli')
PATH_LIMIT = 512
_NAME = {"type": "string", "minLength": 1, "maxLength": 128}
INLINE_VERTICES = 8192
INLINE_FACES = 16384
INSPECT_LEVEL = 'summary'
REPAIR_STRATEGY = 'auto'
RENDER_VIEW = 'contact_sheet'
RENDER_MODES = ('solid', 'normals', 'depth')
RENDER_VIEWS = (RENDER_VIEW, 'front', 'right', 'top', 'perspective')
RENDER_SIZE = 512
RENDER_MIN_SIZE = 128
RENDER_MAX_SIZE = 1024
RENDER_WIREFRAME = False
RENDER_HIGHLIGHT = True
PREVIEW_FACE_CAP = 150_000
RENDER_AA_VIEWPORT = 256
RENDER_PAIR_LIMIT = 120_000
RENDER_TEST_LIMIT = 20_000
_FLOAT32_MAX = float.fromhex('0x1.fffffep127')
_FLOAT32_MIN_SPAN = float.fromhex('0x1p-149')
GRID_ASSIGNMENTS = 600_000
INTERSECTION_PAIR_LIMIT = 800_000
INTERSECTION_TEST_LIMIT = 120_000
WALL_SAMPLE_LIMIT = 128
WALL_CANDIDATE_LIMIT = 240_000
THIN_WALL_RATIO = 0.02
WELD_RATIO = 1e-8
TINY_SPAN = 0.01
TINY_AREA = 0.0001
MAX_HOLE_EDGES = 12
MAX_HOLE_RATIO = 0.85
_REPAIR_LIMITS = [
    f'Weld tolerance: {WELD_RATIO:g} of the referenced bounding-box diagonal.',
    f'Cap simple planar loops of 3–{MAX_HOLE_EDGES} edges, at most {MAX_HOLE_RATIO:.0%} of the shell diagonal, with a noncoplanar rim.',
    f'Remove detached shells below {TINY_SPAN:.0%} of the main shell span and {TINY_AREA:.2%} of its area.',
    'Conservative cleanup; inspect the result before export.',
]


def _positive(default: float, description: str) -> Schema:
    return {"type": "number", "exclusiveMinimum": 0, "default": default, "description": description}


def _count(default: int, low: int, high: int, description: str) -> Schema:
    return {"type": "integer", "minimum": low, "maximum": high, "default": default,
            "description": description}


def _vector(default: tuple, description: str, **item_rules: Any) -> Schema:
    return {"type": "array", "minItems": len(default), "maxItems": len(default),
            "items": {"type": "number", **item_rules}, "default": list(default),
            "description": description}


def _triples(limit: int, item: Schema, description: str) -> Schema:
    return {'type': 'array', 'minItems': 0, 'maxItems': limit, 'description': description,
            'items': {'type': 'array', 'minItems': 3, 'maxItems': 3, 'items': item}}


_XYZ = {'type': 'array', 'minItems': 3, 'maxItems': 3, 'items': {'type': 'number'}}
_SCENE_NUMBER = {'type': 'number', 'minimum': -2 * _FLOAT32_MAX, 'maximum': 2 * _FLOAT32_MAX}
_SCENE_XYZ = {**_XYZ, 'items': _SCENE_NUMBER}
_SECTION = {'type': 'object', 'required': ['normal', 'offset'], 'additionalProperties': False,
            'properties': {'normal': _XYZ, 'offset': _SCENE_NUMBER}}
_REGION = {'type': 'object', 'required': ['min', 'max'], 'additionalProperties': False,
           'properties': {'min': _SCENE_XYZ, 'max': _SCENE_XYZ}}
_POLYGON = {'type': 'array', 'minItems': 3, 'maxItems': MAX_PROFILE_POINTS + 1,
            'items': {'type': 'array', 'minItems': 2, 'maxItems': 2, 'items': _SCENE_NUMBER}}
_LOFT_SECTION = {'type': 'object', 'required': ['profile', 'z'], 'additionalProperties': False,
                 'properties': {'profile': _NAME, 'z': _SCENE_NUMBER}}
_PROFILE_OUTPUT = f'At most {MAX_PROFILE_MESH_ELEMENTS:,} vertices or triangles in the result.'
_MODIFIER_LIMIT = f'At most {MAX_MODIFIER_ELEMENTS:,} vertices or triangles. The session RAM and time budgets also apply.'
_MANIFOLD_HINT = 'The mesh needs consistently wound manifold triangles. Inspect and repair invalid faces, edges, or vertex fans.'
_PINNED = {'type': 'boolean', 'default': PIN_BOUNDARY, 'description': 'Keep the original open boundary vertices fixed.'}
_SDF_POSITIVE = {'type': 'number', 'exclusiveMinimum': 0, 'maximum': _FLOAT32_MAX}
_SDF_NONNEGATIVE = {'type': 'number', 'minimum': 0, 'maximum': _FLOAT32_MAX}
_SDF_AXIS_CELLS = {'type': 'integer', 'minimum': MIN_SDF_RESOLUTION, 'maximum': MAX_SDF_RESOLUTION}
_SDF_SHAPE_FIELDS = {
    'sphere': ('radius',), 'box': ('size',), 'capsule': ('radius', 'start', 'end'),
    'torus': ('major_radius', 'minor_radius'), 'cylinder': ('radius', 'height'), 'plane': ('normal', 'offset'),
}
_SDF_DOMAIN_FIELDS = {
    'twist': ('amount',), 'bend': ('amount',), 'repeat': ('period',), 'noise_displace': ('amount', 'frequency', 'seed'),
}
_FACTOR = {'type': 'number', 'minimum': 0, 'maximum': 1}
_MATERIAL = {'type': 'object', 'additionalProperties': False, 'properties': {
    'base_color': _vector(MATERIAL_COLOR, 'Linear RGB channels from 0 to 1.', minimum=0, maximum=1),
    'metallic': {**_FACTOR, 'default': MATERIAL_METALLIC},
    'roughness': {**_FACTOR, 'default': MATERIAL_ROUGHNESS},
}}
_MATERIAL_OR_NULL = {'anyOf': [_MATERIAL, {'type': 'null'}]}
_IMPORT_COUNT = {'type': 'integer', 'minimum': 1, 'maximum': MAX_IMPORT_ELEMENTS}
_IMPORT_SNAPSHOT = {'type': 'object', 'additionalProperties': False,
                    'required': ['vertex_count', 'face_count', 'data'], 'properties': {
    'vertex_count': _IMPORT_COUNT, 'face_count': _IMPORT_COUNT,
    'data': {'type': 'string', 'minLength': 32, 'maxLength': 4 * (MAX_IMPORT_MESH_BYTES // 3),
             'contentEncoding': 'base64', 'description': 'Packed little-endian float32 XYZ followed by uint32 triangles.'},
    'material': _MATERIAL_OR_NULL,
}}


def _definition(op: str, description: str, fields: Schema, example: Schema,
                errors: list[str], limits: list[str] | None = None, *, required: tuple[str, ...] = ("name",),
                kind: str = "primitive") -> Schema:
    properties = {"op": {"const": op}, **{k: _NAME for k in required}, **fields}
    return {"description": description, "kind": kind,
            "schema": {"type": "object", "required": ["op", *required], "additionalProperties": False,
                       "properties": properties},
            "example": {"op": op, required[0]: "part", **example}, "limits": limits or [], "errors": errors}


_SEGMENTS = _count(SEGMENTS, 3, 512, "Samples around one full turn; the seam shares vertices.")
_RADIUS = _positive(RADIUS, "Radius in scene units.")
_HEIGHT = _positive(HEIGHT, "Full height along Z in scene units.")
_RADIAL_HINT = "Invalid segments: a ring needs 3 to 512 samples. Try segments=32."
_SIZE_HINT = "Invalid size: lengths must be finite and positive. Supply one full length per axis."

REGISTRY: dict[str, Schema] = {
    "create_box": _definition("create_box", "Make a centered, axis-aligned solid box.", {
        "size": _vector(BOX_SIZE, "Full lengths along X, Y, Z.", exclusiveMinimum=0),
    }, {"size": [20, 10, 6]}, [_SIZE_HINT]),
    "create_sphere": _definition("create_sphere", "Make a UV sphere with one vertex at each pole.", {
        "radius": _RADIUS, "segments": _SEGMENTS, "rings": _count(RINGS, 2, 256, "Pole-to-pole intervals."),
    }, {"radius": 5, "segments": 32, "rings": 16}, [_RADIAL_HINT,
        "Invalid rings: latitude needs 2 to 256 intervals. Try rings=16."]),
    "create_cylinder": _definition("create_cylinder", "Make a centered, capped Z-axis cylinder.", {
        "radius": _RADIUS, "height": _HEIGHT, "segments": _SEGMENTS,
    }, {"radius": 3, "height": 10}, [_RADIAL_HINT]),
    "create_cone": _definition("create_cone", "Make a capped cone with its apex at +height/2 on Z.", {
        "radius": _RADIUS, "height": _HEIGHT, "segments": _SEGMENTS,
    }, {"radius": 4, "height": 8}, [_RADIAL_HINT]),
    "create_torus": _definition("create_torus", "Make a ring torus around the Z axis.", {
        "major_radius": _positive(MAJOR_RADIUS, "Distance from the origin to the tube centerline."),
        "minor_radius": _positive(MINOR_RADIUS, "Tube radius."), "segments": _SEGMENTS,
        "sides": _count(SIDES, 3, 256, "Samples around the tube cross-section."),
    }, {"major_radius": 6, "minor_radius": 2}, [_RADIAL_HINT,
        "Tube closes the center hole: use minor_radius smaller than major_radius."],
        ["minor_radius < major_radius (a ring torus)"]),
    "create_plane": _definition("create_plane", "Make an open XY rectangle facing +Z.", {
        "size": _vector(PLANE_SIZE, "Full lengths along X and Y.", exclusiveMinimum=0),
    }, {"size": [20, 12]}, [_SIZE_HINT], ["An open sheet has no enclosed volume."]),
    'create_polygon_profile': _definition('create_polygon_profile', 'Save a reusable closed 2D outline with optional holes.', {
        'points': {**_POLYGON, 'description': 'Outer loop of [x,y] points, in boundary order.'},
        'holes': {'type': 'array', 'minItems': 0, 'maxItems': MAX_PROFILE_HOLES, 'items': _POLYGON, 'default': []},
    }, {'points': [[0,0],[6,0],[6,4],[0,4]], 'holes': [[[2,1],[4,1],[4,3],[2,3]]]},
        ['Profile loops must be simple; holes must be strictly inside and cannot touch, overlap, or contain each other.'],
        [f'At most {MAX_PROFILE_POINTS} total vertices after removing repeated closing points.',
         f'Cap triangulation stops after {MAX_PROFILE_CAP_TESTS:,} point tests.',
         'The profile has no mesh until it is extruded, revolved, lofted or swept.'],
        required=('name', 'points'), kind='profile'),
    'extrude_profile': _definition('extrude_profile', 'Extrude an XY profile from zero along Z, capping the outline and holes.', {
        'height': {**_SCENE_NUMBER, 'not': {'const': 0}, 'default': EXTRUSION_HEIGHT,
                   'description': 'Signed Z displacement in scene units.'},
    }, {'profile': 'outline', 'height': 5}, ['Use a nonzero height whose geometry survives float32 storage.'], [_PROFILE_OUTPUT],
        required=('name', 'profile'), kind='profile_mesh'),
    'revolve_profile': _definition('revolve_profile', 'Turn a radius-height profile around Z, sharing seam and axis vertices.', {
        'angle': {'type': 'number', 'exclusiveMinimum': 0, 'maximum': 360, 'default': REVOLVE_ANGLE,
                  'description': 'Positive sweep in degrees; a partial sweep has planar end caps.'},
        'segments': _count(REVOLVE_SEGMENTS, 3, 512, 'Angular intervals across the sweep.'),
    }, {'profile': 'outline', 'segments': 48}, ['Radius is the first profile coordinate and cannot be negative.'],
        ['Use a closed section in the half-plane radius ≥ 0. Axis edges collapse to the axis.', _PROFILE_OUTPUT],
        required=('name', 'profile'), kind='profile_mesh'),
    'loft': _definition('loft', 'Join corresponding 2D section vertices at increasing Z levels.', {
        'sections': {'type': 'array', 'minItems': 2, 'maxItems': MAX_LOFT_SECTIONS, 'items': _LOFT_SECTION},
    }, {'sections': [{'profile': 'outline', 'z': 0}, {'profile': 'outline', 'z': 5}]},
        ['Loft needs strictly increasing heights and matching loop and vertex counts. Align corresponding first vertices.'],
        ['Vertex correspondence is by loop and index; align every section before lofting.', _PROFILE_OUTPUT],
        required=('name', 'sections'), kind='profile_mesh'),
    'sweep': _definition('sweep', 'Carry a profile along a 3D polyline using parallel-transport frames.', {
        'path': {'type': 'array', 'minItems': 2, 'maxItems': MAX_SWEEP_STATIONS, 'items': _SCENE_XYZ},
        'up': _vector(SWEEP_UP, 'Direction hint for the initial profile +Y axis.'),
        'closed': {'type': 'boolean', 'default': SWEEP_CLOSED},
    }, {'profile': 'outline', 'path': [[0,0,0],[0,0,5],[3,0,9]]},
        ['Remove repeated stations and split the path at reversals. Use a smaller profile at tight bends.'],
        ['Open paths are capped; closed paths need at least three distinct stations.', _PROFILE_OUTPUT],
        required=('name', 'profile', 'path'), kind='profile_mesh'),
    'bevel': _definition('bevel', 'Chamfer the sharp edges of a closed convex mesh.', {
        'width': _positive(BEVEL_WIDTH, 'Setback from each sharp edge along its incident faces.'),
    }, {'width': .08}, ['Bevel needs a convex, watertight mesh. Reduce the width if it consumes an original face.'],
        [f'At most {MAX_BEVEL_INPUT_FACES:,} input triangles and {MAX_BEVEL_EDGES} distinct sharp-edge cuts.',
         'Single straight chamfer; flat triangulation diagonals are unchanged.'],
        required=('target',), kind='bevel'),
    'subdivide': _definition('subdivide', 'Round a mesh using Loop subdivision on shared triangle edges.', {
        'levels': _count(SUBDIVIDE_LEVELS, 0, MAX_SUBDIVIDE_LEVELS, 'Loop refinement levels; zero keeps the input.'),
    }, {'levels': 1}, [_MANIFOLD_HINT, 'Subdivision exceeds the face or RAM limit: lower levels or simplify the source first.'],
        ['Each level produces four triangles per input face. Boundaries use the Loop boundary stencil.', _MODIFIER_LIMIT],
        required=('target',), kind='modifier'),
    'smooth': _definition('smooth', 'Smooth vertex positions with uniform Laplacian or paired Taubin passes.', {
        'method': {'type': 'string', 'enum': list(SMOOTH_METHODS), 'default': SMOOTH_METHODS[0]},
        'iterations': _count(SMOOTH_ITERATIONS, 1, MAX_SMOOTH_ITERATIONS, 'Number of steps (two passes per Taubin step).'),
        'strength': {'type': 'number', 'exclusiveMinimum': 0, 'maximum': 1, 'default': SMOOTH_STRENGTH,
                     'description': 'Positive Laplacian weight; Taubin accepts at most 0.5.'},
        'preserve_boundary': _PINNED,
    }, {'method': 'taubin', 'iterations': 2}, [_MANIFOLD_HINT, 'A face folded or collapsed: lower strength or iterations.'],
        ['Open rims are pinned by default; otherwise they use only their two boundary neighbors.', _MODIFIER_LIMIT],
        required=('target',), kind='modifier'),
    'simplify': _definition('simplify', 'Reduce face count with topology-checked quadric edge collapses.', {
        'target_faces': {'type': ['integer', 'null'], 'minimum': 1, 'maximum': MAX_MODIFIER_ELEMENTS, 'default': None,
                         'description': 'Upper bound on output triangles, per selected mesh.'},
        'ratio': {'type': ['number', 'null'], 'exclusiveMinimum': 0, 'maximum': 1, 'default': None,
                  'description': 'Fraction of input faces to retain. Omit both target options for half.'},
        'preserve_boundary': _PINNED,
    }, {'target_faces': 8}, [_MANIFOLD_HINT, 'Target is unreachable safely: choose a higher face count or allow boundary collapses.'],
        [f'Choose target_faces or ratio; the implicit ratio is {SIMPLIFY_RATIO}. A fractional target rounds up.',
         f'At most {MAX_COLLAPSE_VISITS:,} face visits in collapse rounds. A failed reduction publishes no partial mesh.',
        _MODIFIER_LIMIT], required=('target',), kind='modifier'),
    'sdf_create': _definition('sdf_create', 'Create a named signed-distance primitive (negative inside).', {
        'shape': {'type': 'string', 'enum': list(SDF_SHAPES), 'default': SDF_SHAPES[0]},
        'center': {**_SCENE_XYZ, 'default': list(MOVE), 'description': 'World-space translation.'},
        'radius': {**_SDF_POSITIVE, 'default': RADIUS, 'description': 'Sphere, capsule or cylinder radius.'},
        'size': _vector(SDF_SIZE, 'Full box sizes.', exclusiveMinimum=0, maximum=_FLOAT32_MAX),
        'height': {**_SDF_POSITIVE, 'default': SDF_HEIGHT, 'description': 'Full cylinder height along Z.'},
        'major_radius': {**_SDF_POSITIVE, 'default': MAJOR_RADIUS, 'description': 'Torus ring radius.'},
        'minor_radius': {**_SDF_POSITIVE, 'default': MINOR_RADIUS, 'description': 'Torus tube radius.'},
        'normal': _vector(SDF_NORMAL, 'Plane normal, normalized internally.'),
        'offset': {**_SCENE_NUMBER, 'default': SDF_OFFSET, 'description': 'Signed plane offset from center.'},
        'start': {**_SCENE_XYZ, 'default': list(SDF_START), 'description': 'Capsule start relative to center.'},
        'end': {**_SCENE_XYZ, 'default': list(SDF_END), 'description': 'Capsule end relative to center.'},
    }, {'shape': 'sphere', 'radius': 2}, ['Invalid primitive: use positive dimensions and a nonzero plane normal.'],
        ['Fields are reusable; only sdf_to_mesh creates exportable geometry.'], kind='sdf_create'),
    'sdf_combine': _definition('sdf_combine', 'Combine signed fields and update the target.', {
        'mode': {'type': 'string', 'enum': list(BOOLEAN_MODES), 'default': BOOLEAN_MODES[0]},
        'k': {**_SDF_NONNEGATIVE, 'default': SDF_SMOOTHNESS, 'description': 'Smoothing radius; zero uses exact min/max.'},
    }, {'target': 'body', 'other': 'lobe', 'k': .6}, ['Both operands must be named SDFs. Create them with sdf_create first.'],
        [f'At most {MAX_SDF_NODES} expanded expression nodes and depth {MAX_SDF_DEPTH}.'],
        required=('target', 'other'), kind='sdf_edit'),
    'sdf_domain': _definition('sdf_domain', 'Warp the target field without allocating a mesh.', {
        'mode': {'type': 'string', 'enum': list(SDF_DOMAINS), 'default': SDF_DOMAINS[0]},
        'amount': {**_SCENE_NUMBER, 'default': SDF_AMOUNT, 'description': 'Degrees per unit for twist/bend; amplitude for noise.'},
        'period': _vector(MOVE, 'Repeat spacing per axis; zero leaves that axis unchanged.', minimum=0, maximum=_FLOAT32_MAX),
        'frequency': {**_SDF_POSITIVE, 'default': SDF_FREQUENCY, 'description': 'Noise lattice cells per scene unit.'},
        'seed': _count(SDF_SEED, 0, 4_294_967_295, 'Deterministic noise seed.'),
    }, {'target': 'body', 'mode': 'noise_displace', 'amount': .12, 'frequency': 2},
        ['Repeat spacing must contain the centered field on each repeated axis; a bend must fit within one arc.'],
        ['Twist is about Z. Bend curves X into the XY plane. Repeated fields have no automatic bounds.'],
        required=('target',), kind='sdf_edit'),
    'sdf_to_mesh': _definition('sdf_to_mesh', 'Sample a field in bricks and join an indexed surface-net mesh.', {
        'resolution': {'anyOf': [_SDF_AXIS_CELLS, {'type': 'array', 'minItems': 3, 'maxItems': 3, 'items': _SDF_AXIS_CELLS}],
                       'default': SDF_RESOLUTION, 'description': 'Cell count on each axis, or [nx, ny, nz].'},
        'bounds': {'anyOf': [_REGION, {'type': 'null'}], 'default': None, 'description': 'World AABB; null uses padded field bounds.'},
        'chunk_size': _count(SDF_CHUNK, MIN_SDF_CHUNK, MAX_SDF_CHUNK, 'Maximum cells along a brick side.'),
        'allow_open': {'type': 'boolean', 'default': SDF_ALLOW_OPEN, 'description': 'Allow clipping a field at the domain boundary.'},
    }, {'field': 'body', 'resolution': 36}, ['Unbounded field: provide a sampling AABB.',
         'Surface reaches the sampling boundary: enlarge bounds or allow an open clipped mesh.',
         'SDF memory or output budget exceeded: lower resolution or chunk_size, tighten bounds, or split the field.'],
        [f'Output cap: {MAX_SDF_VERTICES:,} vertices / {MAX_SDF_TRIANGLES:,} triangles. Bricks are sampled independently.',
         f'At most {MAX_SDF_WORK:,} weighted field-sample operations; the session also checks RAM and timeout.'],
        required=('name', 'field'), kind='sdf_mesh'),
    "transform": _definition("transform", "Scale, rotate around fixed X/Y/Z axes, then translate an object or group.", {
        "move": _vector(MOVE, "Translation in scene units."),
        "rotate": _vector(ROTATE, "Euler angles in degrees; pivot is the origin."),
        "scale": _vector(SCALE, "Per-axis factors. Reflections preserve outward winding.",
                         **{"not": {"const": 0}}),
    }, {"rotate": [0, 0, 90], "move": [0, 0, 5]}, [
        "Zero scale collapses faces. Use a nonzero factor on each axis, or create_plane for a sheet."],
        required=("target",), kind="transform"),
    'boolean': _definition('boolean', 'Combine two oriented solids; update the target and keep the other mesh.', {
        'mode': {'type': 'string', 'enum': list(BOOLEAN_MODES), 'default': BOOLEAN_MODES[0]},
        'backend': {'type': 'string', 'enum': list(BOOLEAN_BACKENDS), 'default': BOOLEAN_BACKENDS[0]},
    }, {'other': 'tool', 'mode': 'union'}, ['Operands must be watertight and consistently wound: repair the named mesh first.',
         'Boolean could not produce a watertight result: simplify the operands, adjust contact, or try the fast backend.'],
        [f'Combined input/output face caps: built-in {BUILTIN_INPUT_FACES:,}/{BUILTIN_OUTPUT_FACES:,}; '
         f'manifold3d {FAST_INPUT_FACES:,}/{FAST_OUTPUT_FACES:,}.',
         f'A scene job reserves at most {BOOLEAN_GROWTH_RESERVE} times the input face bounds '
         f'(with a {BOOLEAN_MIN_RESERVE}-face minimum, subject to the backend cap).',
         f'Built-in work caps: {BSP_CLASSIFICATIONS:,} plane classifications and {BSP_STITCH_TESTS:,} seam candidates.',
         f'Built-in plane tolerance is {BOOLEAN_EPSILON:g} × the combined bounds diagonal.',
         f'Built-in seam welding uses {BOOLEAN_WELD:g} × the combined bounds diagonal.',
         f'A failed seam check can retry at {BOOLEAN_RETRY_WELD:g} × the combined bounds diagonal.',
         'Empty intersections or complete subtraction produce an empty mesh. The operation requires mesh objects, not groups.',
         'Auto chooses an installed manifold3d backend when available. History records the resolved backend.'],
        required=('target', 'other'), kind='boolean'),
    'mirror': _definition('mirror', 'Reflect a mesh or group through a plane, preserving outward winding.', {
        'normal': _vector(MIRROR_NORMAL, 'Nonzero normal; normalized before use.'),
        'offset': {**_SCENE_NUMBER, 'default': MIRROR_OFFSET, 'description': 'Signed plane distance from the origin.'},
    }, {'offset': 3}, ['Mirror requires a nonzero plane normal. Use [1,0,0] for an X reflection.'],
        ['Updates the target in place. Duplicate the mesh first to keep both versions.'], required=('target',), kind='mirror'),
    'array': _definition('array', 'Repeat each selected mesh in a linear, polar, or Cartesian grid pattern.', {
        'pattern': {'type': 'string', 'enum': list(ARRAY_PATTERNS), 'default': ARRAY_PATTERNS[0]},
        'count': {'anyOf': [{'type': 'integer', 'minimum': 1, 'maximum': MAX_ARRAY_COPIES},
                            {'type': 'array', 'minItems': 3, 'maxItems': 3,
                             'items': {'type': 'integer', 'minimum': 1, 'maximum': MAX_ARRAY_COPIES}},
                            {'type': 'null'}], 'default': None,
                  'description': 'Include the original: integer for linear/polar or XYZ counts for grid.'},
        'step': {'anyOf': [_SCENE_XYZ, {'type': 'null'}], 'default': None,
                 'description': 'Translation per linear copy or spacing per grid axis.'},
        'angle': {'type': 'number', 'minimum': -360, 'maximum': 360, 'default': ARRAY_ANGLE,
                  'description': 'Total polar sweep in degrees. A full turn omits the repeated endpoint.'},
        'axis': _vector(ARRAY_AXIS, 'Polar rotation axis, through center.'),
        'center': _vector(MOVE, 'Polar pivot in scene units.', minimum=-2 * _FLOAT32_MAX, maximum=2 * _FLOAT32_MAX),
    }, {'pattern': 'linear', 'count': 3, 'step': [2, 0, 0]}, ['Use nonzero spacing on repeated grid axes and a nonzero polar axis.'],
        [f'At most {MAX_ARRAY_COPIES} copies or {MAX_ARRAY_ELEMENTS:,} vertices or faces per result.',
         'Defaults: 2 copies (linear/polar) or [2,2,1] (grid); step [1,0,0] (linear) or [1,1,1] (grid).',
         'Copies remain separate shells, even when they touch or overlap.'], required=('target',), kind='array'),
    "group": _definition("group", "Create or replace an ordered group of mesh objects.", {
        "members": {"type": "array", "minItems": 1, "maxItems": 256, "uniqueItems": True, "items": _NAME},
    }, {"name": "assembly", "members": ["part"]}, ["Missing member: create each mesh before grouping it."],
        ["Groups may overlap; groups cannot contain groups."], required=("name", "members"), kind="group"),
    "rename": _definition("rename", "Rename an item and update its group memberships.", {},
        {"name": "stock"}, ["Name conflict: choose an unused object or group name."],
        required=("target", "name"), kind="rename"),
    "duplicate": _definition("duplicate", "Share a mesh, profile or SDF under a new name.", {},
        {"name": "copy"}, ["Target is a group: duplicate its individual mesh objects instead."],
        required=("target", "name"), kind="duplicate"),
    "delete": _definition("delete", "Remove a mesh, profile or SDF, or dissolve a group.", {}, {},
        ["Missing target: use an existing object or group name."], required=("target",), kind="delete"),
    'create_mesh': _definition('create_mesh', 'Create a small indexed mesh from inline JSON triangles.', {
        'vertices': _triples(INLINE_VERTICES, {'type': 'number'}, 'Finite XYZ rows in scene units.'),
        'faces': _triples(INLINE_FACES, {'type': 'integer', 'minimum': 0, 'maximum': INLINE_VERTICES - 1},
                          'Zero-based triangle indices into vertices.'),
    }, {'vertices': [[0, 0, 0], [1, 0, 0], [0, 1, 0]], 'faces': [[0, 1, 2]]},
        ['A face references a missing vertex: use zero-based indices into the supplied vertices.'],
         ['Small data fixture for inspection and repair; only inline arrays are accepted.'],
         required=('name', 'vertices', 'faces'), kind='mesh'),
    'import_mesh': _definition('import_mesh', 'Import one indexed triangle mesh from a workspace file.', {
        'path': {'type': ['string', 'null'], 'minLength': 1, 'maxLength': PATH_LIMIT, 'default': None,
                 'description': 'Relative workspace input; required unless replaying a captured snapshot.'},
        'format': {'type': 'string', 'enum': list(IMPORT_FORMATS), 'default': IMPORT_FORMATS[0],
                   'description': 'Auto uses the filename extension. STL accepts binary and ASCII.'},
        'units': {'anyOf': [{'type': 'string', 'enum': list(UNIT_METRES)}, {'type': 'null'}], 'default': None,
                  'description': 'Units for OBJ, STL or PLY; null means scene units. GLB is in metres.'},
        'node': {'anyOf': [_NAME, {'type': 'integer', 'minimum': 0}, {'type': 'null'}], 'default': None,
                 'description': 'GLB only: mesh node name or zero-based node index in the active scene.'},
        'primitive': {'type': ['integer', 'null'], 'minimum': 0, 'default': None,
                      'description': 'GLB only: zero-based primitive index for a node with multiple primitives.'},
        'snapshot': {'anyOf': [_IMPORT_SNAPSHOT, {'type': 'null'}], 'default': None,
                     'description': 'History supplies normalized mesh bytes and optional material in place of a path.'},
    }, {'name': 'imported', 'path': 'part.stl'},
        ['The file must contain supported triangle geometry. Triangulate polygons before export.',
         'If the GLB has several mesh nodes or primitives, select one explicitly.'],
        [f'Files: up to {MAX_IMPORT_FILE_BYTES:,} bytes; output: up to {MAX_IMPORT_ELEMENTS:,} vertices or triangles '
         f'and {MAX_IMPORT_MESH_BYTES:,} packed geometry bytes. The session RAM, history and time limits also apply.',
         'GLB needs embedded buffers and static triangles. OBJ, STL and PLY import geometry only.'],
        kind='import'),
    'set_material': _definition('set_material', 'Replace or clear the material on a mesh or each member of a group.', {
        'material': _MATERIAL_OR_NULL,
    }, {'material': {'base_color': [.04, .36, .72], 'metallic': .1, 'roughness': .4}},
        ['Only mesh objects and groups can have materials. Convert a profile or field to a mesh first.'],
        ['One opaque material per mesh object. GLB preserves factors; solid previews display base color.'],
        required=('target', 'material'), kind='material'),
    'repair': _definition('repair', 'Clean local mesh defects on an object or group.', {
        'strategy': {'type': 'string', 'enum': [REPAIR_STRATEGY], 'default': REPAIR_STRATEGY},
    }, {}, ['Repair found no usable triangles: rebuild the object or supply intact faces.'],
        _REPAIR_LIMITS, required=('target',), kind='repair'),
}

TOOL_REGISTRY: dict[str, Schema] = {
    'new_scene': {'description': 'Reset the current scene and history.',
                  'schema': {'type': 'object', 'required': [], 'additionalProperties': False, 'properties': {
                      'units': {'type': 'string', 'enum': list(UNIT_METRES), 'default': DEFAULT_UNITS},
                  }}, 'example': {'units': 'mm'}, 'limits': [], 'errors': ['Unknown units: choose mm, cm, m, or in.']},
    'apply_ops': {'description': 'Apply a batch of modeling edits atomically.',
                  'schema': {'type': 'object', 'required': ['ops'], 'additionalProperties': False, 'properties': {
                      'ops': {'type': 'array', 'minItems': 1, 'maxItems': MAX_BATCH, 'items': {
                          'type': 'object', 'required': ['op'], 'properties': {'op': {'type': 'string', 'enum': list(REGISTRY)}},
                      }, 'description': 'Use help(op:<name>) for each operation’s parameters.'},
                  }}, 'example': {'ops': [{'op': 'create_box', 'name': 'block'}]},
                  'limits': [f'One call accepts 1–{MAX_BATCH} operations.'],
                  'errors': ['An operation failed: fix the reported ops[index] and resubmit the batch.']},
    'render': {'description': 'Render a labeled PNG with source-mesh measurements.',
               'schema': {'type': 'object', 'required': [], 'additionalProperties': False, 'properties': {
                   'views': {'type': 'string', 'enum': list(RENDER_VIEWS), 'default': RENDER_VIEW},
                   'wireframe': {'type': 'boolean', 'default': RENDER_WIREFRAME},
                   'section': {'anyOf': [_SECTION, {'type': 'null'}], 'default': None,
                               'description': 'Keep dot(normalized normal, point) <= offset, in scene units.'},
                   'focus': {'anyOf': [_NAME, _REGION, {'type': 'null'}], 'default': None,
                             'description': 'Isolate a named object/group or crop to a world-space box.'},
                   'size': _count(RENDER_SIZE, RENDER_MIN_SIZE, RENDER_MAX_SIZE, 'Square PNG side in pixels.'),
                   'highlight_issues': {'type': 'boolean', 'default': RENDER_HIGHLIGHT},
                   'mode': {'type': 'string', 'enum': list(RENDER_MODES), 'default': RENDER_MODES[0]},
               }}, 'example': {'views': 'contact_sheet', 'focus': 'part', 'wireframe': True},
               'limits': [f'Preview budget defaults to {PREVIEW_FACE_CAP:,} triangles; the host can configure it.',
                          f'Highlighting searches at most {RENDER_PAIR_LIMIT:,} candidate visits and '
                          f'{RENDER_TEST_LIMIT:,} triangle tests per source mesh. Use full inspect for deeper checks.'],
               'errors': ['Invalid section: give a nonzero normal and an offset in scene units.',
                          'Invalid focus: use a scene name or a box with min < max along each axis.']},
    'inspect': {'description': 'Measure named meshes and locate geometry issues.',
                'schema': {'type': 'object', 'required': [], 'additionalProperties': False, 'properties': {
                    'target': {**_NAME, 'type': ['string', 'null'], 'default': None},
                    'level': {'type': 'string', 'enum': [INSPECT_LEVEL, 'full'], 'default': INSPECT_LEVEL},
                }}, 'example': {'target': 'part', 'level': 'full'},
                'limits': ['Spatial checks run at full level and are bounded per mesh.',
                           f'Intersection grid: up to {GRID_ASSIGNMENTS:,} triangle-cell entries, '
                           f'{INTERSECTION_PAIR_LIMIT:,} candidate visits and {INTERSECTION_TEST_LIMIT:,} narrow tests.',
                           f'Thin walls: up to {WALL_SAMPLE_LIMIT} rays and {WALL_CANDIDATE_LIMIT:,} candidate visits; '
                           f'flag distances up to {THIN_WALL_RATIO:.0%} of the shell diagonal.'],
                 'errors': ['Missing target: use an existing name or omit target for the scene.']},
    'history': {'description': 'List, undo, redo, or seek scene history.',
                'schema': {'type': 'object', 'required': [], 'additionalProperties': False, 'properties': {
                    'action': {'type': 'string', 'enum': list(HISTORY_ACTIONS), 'default': HISTORY_ACTIONS[0]},
                    'step': {'type': ['integer', 'null'], 'minimum': 0, 'maximum': MAX_HISTORY, 'default': None},
                }}, 'example': {'action': 'goto', 'step': 1},
                'limits': [f'History holds up to {MAX_HISTORY:,} operations and {MAX_LOG_BYTES:,} bytes.'],
                'errors': ['Only goto accepts a step; use list to see the active cursor and total.']},
    'export': {'description': 'Validate and save selected scene meshes.',
               'schema': {'type': 'object', 'required': ['path'], 'additionalProperties': False, 'properties': {
                   'format': {'type': 'string', 'enum': list(EXPORT_FORMATS), 'default': EXPORT_FORMAT},
                   'path': {'type': 'string', 'minLength': 1, 'maxLength': PATH_LIMIT,
                            'description': 'Relative output path in the workspace; parent must exist.'},
                   'target': {**_NAME, 'type': ['string', 'null'], 'default': None},
               }}, 'example': {'path': 'part.glb', 'target': 'part'},
                'limits': ['GLB uses Y-up metres and preserves material factors; OBJ, STL and PLY keep scene coordinates only.',
                          'An existing regular destination is replaced only after validation and encoding succeed.'],
               'errors': ['Unsafe path: use a workspace-relative path without links or traversal.',
                          'No triangles to export: create a mesh or select a nonempty target.']},
    'repair': {**REGISTRY['repair'], 'schema': {'type': 'object', 'required': ['target'], 'additionalProperties': False,
                'properties': {k: v for k, v in REGISTRY['repair']['schema']['properties'].items() if k != 'op'}},
               'example': {'target': 'part', 'strategy': REPAIR_STRATEGY}},
    'help': {'description': 'Read examples, schemas, workflows, or limits.',
             'schema': {'type': 'object', 'required': [], 'additionalProperties': False, 'properties': {
                 'topic': {'type': ['string', 'null'], 'minLength': 1, 'maxLength': 128, 'default': None,
                           'description': 'Topics: ' + ', '.join(HELP_TOPICS) + ', op:<name>, tool:<name>.'},
             }}, 'example': {'topic': 'op:create_box'}, 'limits': [],
             'errors': ['Unknown topic: use help() for the index, or help("ops") for operation names.']},
}


def _violation(rule: Schema, value: Any, strict: bool = False) -> str | None:
    if "const" in rule:
        return None if value == rule["const"] else f"expected {rule['const']!r}"
    if 'anyOf' in rule:
        # Select by decoded JSON type so a malformed box gets its actual field error.
        types = {'string': str, 'object': dict, 'null': type(None), 'array': list, 'integer': int}
        for option in rule['anyOf']:
            expected = types[option['type']]
            if type(value) is expected or (not strict and expected is list and isinstance(value, tuple)):
                return _violation(option, value, strict)
        return 'choose ' + ', '.join(option['type'] for option in rule['anyOf'])
    kind = rule["type"]
    if isinstance(kind, list) and 'null' in kind:
        if value is None:
            return None
        kind = next(item for item in kind if item != 'null')
    if 'enum' in rule:
        if type(value) is not str or value not in rule['enum']:
            return f"choose from {', '.join(rule['enum'])}"
        return None
    if kind == 'null':
        return None if value is None else 'use null'
    if kind == 'boolean':
        return None if type(value) is bool else 'use true or false'
    if kind == 'object':
        if type(value) is not dict:
            return 'supply a JSON object'
        fields = rule.get('properties', {})
        required = rule.get('required', [])
        if any(k not in value for k in required):
            return f'supply the required fields: {", ".join(required)}'
        if rule.get('additionalProperties') is False and any(type(k) is not str or k not in fields for k in value):
            return f'supply only these fields: {", ".join(fields)}'
        for key, field in fields.items():
            if key in value and (error := _violation(field, value[key], strict)):
                return f'{key}: {error}'
        return None
    if kind == "string":
        if (strict and type(value) is not str) or not isinstance(value, str) or not rule["minLength"] <= len(value) <= rule["maxLength"]:
            return f"use text with {rule['minLength']} to {rule['maxLength']} characters"
        return None
    if kind == "array":
        if ((strict and type(value) is not list) or isinstance(value, (str, bytes)) or
                not isinstance(value, Sequence) or not rule['minItems'] <= len(value) <= rule['maxItems']):
            return f"supply a JSON array with {rule['minItems']} to {rule['maxItems']} entries"
        for index, component in enumerate(value):
            message = _violation(rule["items"], component, strict)
            if message:
                return f"component {index}: {message}"
        if rule.get('uniqueItems') and len(set(value)) != len(value):
            return 'list each member only once'
        return None
    expected = Integral if kind == "integer" else Real
    if strict and type(value) not in (int, float):
        return f"supply a JSON {kind}"
    if isinstance(value, bool) or not isinstance(value, expected):
        return f"supply a JSON {kind}"
    try:
        finite = math.isfinite(value)
    except OverflowError:
        finite = False
    if not finite:
        return "supply a finite, representable number"
    if 'minimum' in rule and 'maximum' in rule and not rule['minimum'] <= value <= rule['maximum']:
        return f"choose a value from {rule['minimum']} to {rule['maximum']}"
    if 'minimum' in rule and value < rule['minimum']:
        return f"choose a value of at least {rule['minimum']}"
    if 'maximum' in rule and value > rule['maximum']:
        return f"choose a value no greater than {rule['maximum']}"
    if "exclusiveMinimum" in rule and value <= rule["exclusiveMinimum"]:
        return f"choose a value greater than {rule['exclusiveMinimum']}"
    if "not" in rule and value == rule["not"]["const"]:
        return f"choose a value other than {rule['not']['const']}"
    return None


def check_parameters(op: str, **values: Any) -> None:
    """Check supplied fields against the registry, e.g. ``check_parameters('create_cone', segments=12)``."""
    if op not in REGISTRY:
        raise ValueError(f"Unknown operation {op!r}. Choose a name from the API reference.")
    fields = REGISTRY[op]["schema"]["properties"]
    for field, value in values.items():
        if field not in fields:
            raise ValueError(f"{op}: unknown field {field!r}. Choose from {', '.join(fields)}.")
        problem = _violation(fields[field], value)
        if problem:
            raise ValueError(f"{op}: invalid {field}: {problem}.")
    _check_relations(op, values, fields)


def _check_relations(op: str, values: Schema, fields: Schema) -> None:
    if op in ('sdf_create', 'sdf_domain'):
        kind = 'shape' if op == 'sdf_create' else 'mode'
        selector = values.get(kind, fields[kind]['default'])
        allowed = _SDF_SHAPE_FIELDS[selector] if op == 'sdf_create' else _SDF_DOMAIN_FIELDS[selector]
        for name in values.keys() - {'op', 'name', 'target', kind, 'center', *allowed}:
            provided, default = values[name], fields[name]['default']
            if isinstance(provided, (tuple, list)):
                provided = list(provided)
            if provided != default:
                raise ValueError(f'{name} is not used by SDF {selector}. Omit it or choose the matching {kind}.')
        if selector == 'plane' and not any(values.get('normal', SDF_NORMAL)):
            raise ValueError('SDF plane normal must be nonzero.')
        if selector == 'torus' and values.get('minor_radius', MINOR_RADIUS) >= values.get('major_radius', MAJOR_RADIUS):
            raise ValueError('SDF torus minor_radius must be smaller than major_radius.')
        if selector == 'repeat' and not any(values.get('period', MOVE)):
            raise ValueError('SDF repeat needs a positive period on at least one axis.')
        if selector == 'noise_displace' and values.get('amount', SDF_AMOUNT) < 0:
            raise ValueError('SDF noise amplitude must be nonnegative.')
    if op == 'sdf_to_mesh' and (region := values.get('bounds')) is not None:
        if any(hi - lo < _FLOAT32_MIN_SPAN for lo, hi in zip(region['min'], region['max'])):
            raise ValueError('SDF bounds need min < max along all three axes.')
    if op == 'smooth' and values.get('method', SMOOTH_METHODS[0]) == 'taubin' and values.get('strength', SMOOTH_STRENGTH) > .5:
        raise ValueError('Taubin strength must be at most 0.5. Use a smaller weight or choose laplacian.')
    if op == 'simplify' and values.get('target_faces') is not None and values.get('ratio') is not None:
        raise ValueError('Choose either target_faces or ratio for simplify, not both.')
    if op == "create_torus":
        major = values.get("major_radius", fields["major_radius"]["default"])
        minor = values.get("minor_radius", fields["minor_radius"]["default"])
        if minor >= major:
            raise ValueError(f"{op}: {REGISTRY[op]['errors'][-1]}")
    if op == 'create_mesh' and {'vertices', 'faces'} <= values.keys():
        n = len(values['vertices'])
        for index, face in enumerate(values['faces']):
            if max(face) >= n:
                raise ValueError(f'create_mesh: face {index} references a missing vertex. Use zero-based indices into vertices.')
    if op == 'import_mesh':
        path, snapshot = values.get('path'), values.get('snapshot')
        if (path is None) == (snapshot is None):
            raise ValueError('import_mesh: supply exactly one of path or snapshot.')
        if snapshot is not None:
            if values.get('format', 'auto') != 'auto' or any(values.get(k) is not None for k in ('units', 'node', 'primitive')):
                raise ValueError('Import snapshots are already in scene coordinates. Omit format, units, node and primitive.')
            elements = snapshot['vertex_count'] + snapshot['face_count']
            if len(snapshot['data']) != 16 * elements or not re.fullmatch(r'[A-Za-z0-9+/]+', snapshot['data']):
                raise ValueError('Import snapshot data must be base64 matching its vertex and face counts.')
    if op == 'mirror' and not any(values.get('normal', MIRROR_NORMAL)):
        raise ValueError(REGISTRY['mirror']['errors'][0])
    if op == 'array':
        pattern = values.get('pattern', ARRAY_PATTERNS[0])
        count, step = values.get('count'), values.get('step')
        angle = values.get('angle', ARRAY_ANGLE)
        axis, center = values.get('axis', ARRAY_AXIS), values.get('center', MOVE)
        copies = array_copy_count(pattern, count)
        if pattern == 'polar':
            if step is not None or not angle or not any(axis):
                raise ValueError('Polar array needs a nonzero angle and axis; omit step.')
        elif angle != ARRAY_ANGLE or tuple(axis) != ARRAY_AXIS or tuple(center) != MOVE:
            raise ValueError('angle, axis and center are polar-only. Omit them for a linear or grid array.')
        elif step is not None and pattern == 'grid' and any(n > 1 and not d for n, d in zip(count or ARRAY_COUNTS, step)):
            raise ValueError('Grid array needs nonzero step on each repeated axis.')
        elif step is not None and pattern == 'linear' and copies > 1 and not any(step):
            raise ValueError('Linear array needs a nonzero step for multiple copies.')


def array_copy_count(pattern: str, count: int | Sequence[int] | None) -> int:
    """Count validated repeat slots. E.g. ``array_copy_count('grid', [2, 3, 1]) == 6``."""
    if pattern == 'grid':
        if count is not None and not isinstance(count, (list, tuple)):
            raise ValueError('Grid count must be [x, y, z].')
        copies = math.prod(count or ARRAY_COUNTS)
    else:
        if count is not None and type(count) is not int:
            raise ValueError('Linear and polar count must be an integer.')
        copies = ARRAY_COUNT if count is None else count
    if not 1 <= copies <= MAX_ARRAY_COPIES:
        raise ValueError(f'Array has {copies} copies; limit is {MAX_ARRAY_COPIES}. Reduce the counts.')
    return copies


def simplification_goal(faces: int, target_faces: int | None, ratio: float | None) -> int:
    """Resolve a per-mesh face budget. E.g. ``simplification_goal(19, None, .5) == 10``."""
    if target_faces is not None:
        return min(faces, target_faces)
    return math.ceil(faces * (SIMPLIFY_RATIO if ratio is None else ratio))


def _copy_data(value: Any) -> Any:
    if type(value) is list:
        return [_copy_data(item) for item in value]
    if type(value) is dict:
        return {key: _copy_data(item) for key, item in value.items()}
    return value


def _prepare(label: str, schema: Schema, raw: dict, *, copy_data: bool = True) -> Schema:
    fields = schema['properties']
    if len(raw) > len(fields) or any(type(k) is not str or len(k) > 64 or k not in fields for k in raw):
        raise ValueError(f'{label}: unknown field. Supply only {", ".join(fields)}.')
    for key in schema['required']:
        if key not in raw:
            raise ValueError(f'{label}: missing {key}. Supply it as shown in the reference.')
    result = {}
    for key, rule in fields.items():
        value = raw[key] if key in raw else rule['default']
        problem = _violation(rule, value, strict=True)
        if problem:
            raise ValueError(f'{label}: invalid {key}: {problem}.')
        result[key] = _copy_data(value) if copy_data else value
    return result


def prepare_operation(raw: object) -> Schema:
    """Validate decoded JSON, copy its data and apply defaults. E.g. ``prepare_operation({'op':'create_box','name':'b'})``."""
    if type(raw) is not dict or type(raw.get('op')) is not str:
        raise ValueError('Expected a JSON object with an op string. Use an example from the operation reference.')
    op = raw['op']
    if len(op) > 64 or op not in REGISTRY:
        raise ValueError('Unknown operation. Choose an op from the operation reference.')
    schema = REGISTRY[op]['schema']
    result = _prepare(op, schema, raw)
    _check_relations(op, result, schema['properties'])
    return result


def prepare_tool_call(name: str, raw: object) -> Schema:
    """Validate tool arguments. E.g. ``prepare_tool_call('render', {'views': 'top'})``."""
    if name not in TOOL_REGISTRY or type(raw) is not dict:
        raise ValueError('Expected a registered tool name and a JSON object of arguments.')
    args = _prepare(name, TOOL_REGISTRY[name]['schema'], raw, copy_data=name != 'apply_ops')
    if name == 'render':
        section, focus = args['section'], args['focus']
        if section and not any(section['normal']):
            raise ValueError(TOOL_REGISTRY['render']['errors'][0])
        if type(focus) is dict and any(b - a < _FLOAT32_MIN_SPAN for a, b in zip(focus['min'], focus['max'])):
            raise ValueError(TOOL_REGISTRY['render']['errors'][1])
    return args


def canonical_json(value: object) -> bytes:
    """Encode stable JSON for a log entry or recipe key. E.g. ``canonical_json({'a': 1}) == b'{\"a\":1}'``."""
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('ascii')
