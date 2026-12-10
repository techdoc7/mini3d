# Operation reference

<!-- Generated from mini3d/registry.py. Do not edit. -->

Pass a list of these JSON objects to `Session.apply_ops(ops)`. A batch commits atomically.
Each `default` applies when a field is omitted. Dimensions must survive float32 storage.
Examples that refer to `part` expect an existing mesh of that name. The Boolean example also needs a mesh named `tool`.
Examples that refer to `outline` expect a named profile; create one with `create_polygon_profile` first.
The SDF examples that refer to `body` and `lobe` expect existing fields with those names.
The `import_mesh` example expects `part.stl` in the workspace. See the [interchange guide](INTERCHANGE.md).
See [scene calls](#scene-calls) for rendering, inspection, and repair.

## `create_box`

Make a centered, axis-aligned solid box.

**Schema, defaults and limits**

```json
{
  "type": "object",
  "required": ["op", "name"],
  "additionalProperties": false,
  "properties": {
    "op": {"const": "create_box"},
    "name": {"type": "string", "minLength": 1, "maxLength": 128},
    "size": {"type": "array", "minItems": 3, "maxItems": 3, "items": {"type": "number", "exclusiveMinimum": 0}, "default": [1, 1, 1], "description": "Full lengths along X, Y, Z."}
  }
}
```

**Example**

```json
{"op": "create_box", "name": "part", "size": [20, 10, 6]}
```

**Common errors**

- Invalid size: lengths must be finite and positive. Supply one full length per axis.

## `create_sphere`

Make a UV sphere with one vertex at each pole.

**Schema, defaults and limits**

```json
{
  "type": "object",
  "required": ["op", "name"],
  "additionalProperties": false,
  "properties": {
    "op": {"const": "create_sphere"},
    "name": {"type": "string", "minLength": 1, "maxLength": 128},
    "radius": {"type": "number", "exclusiveMinimum": 0, "default": 1.0, "description": "Radius in scene units."},
    "segments": {"type": "integer", "minimum": 3, "maximum": 512, "default": 32, "description": "Samples around one full turn; the seam shares vertices."},
    "rings": {"type": "integer", "minimum": 2, "maximum": 256, "default": 16, "description": "Pole-to-pole intervals."}
  }
}
```

**Example**

```json
{"op": "create_sphere", "name": "part", "radius": 5, "segments": 32, "rings": 16}
```

**Common errors**

- Invalid segments: a ring needs 3 to 512 samples. Try segments=32.
- Invalid rings: latitude needs 2 to 256 intervals. Try rings=16.

## `create_cylinder`

Make a centered, capped Z-axis cylinder.

**Schema, defaults and limits**

```json
{
  "type": "object",
  "required": ["op", "name"],
  "additionalProperties": false,
  "properties": {
    "op": {"const": "create_cylinder"},
    "name": {"type": "string", "minLength": 1, "maxLength": 128},
    "radius": {"type": "number", "exclusiveMinimum": 0, "default": 1.0, "description": "Radius in scene units."},
    "height": {"type": "number", "exclusiveMinimum": 0, "default": 1.0, "description": "Full height along Z in scene units."},
    "segments": {"type": "integer", "minimum": 3, "maximum": 512, "default": 32, "description": "Samples around one full turn; the seam shares vertices."}
  }
}
```

**Example**

```json
{"op": "create_cylinder", "name": "part", "radius": 3, "height": 10}
```

**Common errors**

- Invalid segments: a ring needs 3 to 512 samples. Try segments=32.

## `create_cone`

Make a capped cone with its apex at +height/2 on Z.

**Schema, defaults and limits**

```json
{
  "type": "object",
  "required": ["op", "name"],
  "additionalProperties": false,
  "properties": {
    "op": {"const": "create_cone"},
    "name": {"type": "string", "minLength": 1, "maxLength": 128},
    "radius": {"type": "number", "exclusiveMinimum": 0, "default": 1.0, "description": "Radius in scene units."},
    "height": {"type": "number", "exclusiveMinimum": 0, "default": 1.0, "description": "Full height along Z in scene units."},
    "segments": {"type": "integer", "minimum": 3, "maximum": 512, "default": 32, "description": "Samples around one full turn; the seam shares vertices."}
  }
}
```

**Example**

```json
{"op": "create_cone", "name": "part", "radius": 4, "height": 8}
```

**Common errors**

- Invalid segments: a ring needs 3 to 512 samples. Try segments=32.

## `create_torus`

Make a ring torus around the Z axis.

**Schema, defaults and limits**

```json
{
  "type": "object",
  "required": ["op", "name"],
  "additionalProperties": false,
  "properties": {
    "op": {"const": "create_torus"},
    "name": {"type": "string", "minLength": 1, "maxLength": 128},
    "major_radius": {"type": "number", "exclusiveMinimum": 0, "default": 2.0, "description": "Distance from the origin to the tube centerline."},
    "minor_radius": {"type": "number", "exclusiveMinimum": 0, "default": 0.5, "description": "Tube radius."},
    "segments": {"type": "integer", "minimum": 3, "maximum": 512, "default": 32, "description": "Samples around one full turn; the seam shares vertices."},
    "sides": {"type": "integer", "minimum": 3, "maximum": 256, "default": 16, "description": "Samples around the tube cross-section."}
  }
}
```
- minor_radius < major_radius (a ring torus)

**Example**

```json
{"op": "create_torus", "name": "part", "major_radius": 6, "minor_radius": 2}
```

**Common errors**

- Invalid segments: a ring needs 3 to 512 samples. Try segments=32.
- Tube closes the center hole: use minor_radius smaller than major_radius.

## `create_plane`

Make an open XY rectangle facing +Z.

**Schema, defaults and limits**

```json
{
  "type": "object",
  "required": ["op", "name"],
  "additionalProperties": false,
  "properties": {
    "op": {"const": "create_plane"},
    "name": {"type": "string", "minLength": 1, "maxLength": 128},
    "size": {"type": "array", "minItems": 2, "maxItems": 2, "items": {"type": "number", "exclusiveMinimum": 0}, "default": [1, 1], "description": "Full lengths along X and Y."}
  }
}
```
- An open sheet has no enclosed volume.

**Example**

```json
{"op": "create_plane", "name": "part", "size": [20, 12]}
```

**Common errors**

- Invalid size: lengths must be finite and positive. Supply one full length per axis.

## `create_polygon_profile`

Save a reusable closed 2D outline with optional holes.

**Schema, defaults and limits**

```json
{
  "type": "object",
  "required": ["op", "name", "points"],
  "additionalProperties": false,
  "properties": {
    "op": {"const": "create_polygon_profile"},
    "name": {"type": "string", "minLength": 1, "maxLength": 128},
    "points": {"type": "array", "minItems": 3, "maxItems": 513, "items": {"type": "array", "minItems": 2, "maxItems": 2, "items": {"type": "number", "minimum": -6.805646932770577e+38, "maximum": 6.805646932770577e+38}}, "description": "Outer loop of [x,y] points, in boundary order."},
    "holes": {"type": "array", "minItems": 0, "maxItems": 16, "items": {"type": "array", "minItems": 3, "maxItems": 513, "items": {"type": "array", "minItems": 2, "maxItems": 2, "items": {"type": "number", "minimum": -6.805646932770577e+38, "maximum": 6.805646932770577e+38}}}, "default": []}
  }
}
```
- At most 512 total vertices after removing repeated closing points.
- Cap triangulation stops after 12,000,000 point tests.
- The profile has no mesh until it is extruded, revolved, lofted or swept.

**Example**

```json
{"op": "create_polygon_profile", "name": "part", "points": [[0, 0], [6, 0], [6, 4], [0, 4]], "holes": [[[2, 1], [4, 1], [4, 3], [2, 3]]]}
```

**Common errors**

- Profile loops must be simple; holes must be strictly inside and cannot touch, overlap, or contain each other.

## `extrude_profile`

Extrude an XY profile from zero along Z, capping the outline and holes.

**Schema, defaults and limits**

```json
{
  "type": "object",
  "required": ["op", "name", "profile"],
  "additionalProperties": false,
  "properties": {
    "op": {"const": "extrude_profile"},
    "name": {"type": "string", "minLength": 1, "maxLength": 128},
    "profile": {"type": "string", "minLength": 1, "maxLength": 128},
    "height": {"type": "number", "minimum": -6.805646932770577e+38, "maximum": 6.805646932770577e+38, "not": {"const": 0}, "default": 1.0, "description": "Signed Z displacement in scene units."}
  }
}
```
- At most 600,000 vertices or triangles in the result.

**Example**

```json
{"op": "extrude_profile", "name": "part", "profile": "outline", "height": 5}
```

**Common errors**

- Use a nonzero height whose geometry survives float32 storage.

## `revolve_profile`

Turn a radius-height profile around Z, sharing seam and axis vertices.

**Schema, defaults and limits**

```json
{
  "type": "object",
  "required": ["op", "name", "profile"],
  "additionalProperties": false,
  "properties": {
    "op": {"const": "revolve_profile"},
    "name": {"type": "string", "minLength": 1, "maxLength": 128},
    "profile": {"type": "string", "minLength": 1, "maxLength": 128},
    "angle": {"type": "number", "exclusiveMinimum": 0, "maximum": 360, "default": 360.0, "description": "Positive sweep in degrees; a partial sweep has planar end caps."},
    "segments": {"type": "integer", "minimum": 3, "maximum": 512, "default": 64, "description": "Angular intervals across the sweep."}
  }
}
```
- Use a closed section in the half-plane radius ≥ 0. Axis edges collapse to the axis.
- At most 600,000 vertices or triangles in the result.

**Example**

```json
{"op": "revolve_profile", "name": "part", "profile": "outline", "segments": 48}
```

**Common errors**

- Radius is the first profile coordinate and cannot be negative.

## `loft`

Join corresponding 2D section vertices at increasing Z levels.

**Schema, defaults and limits**

```json
{
  "type": "object",
  "required": ["op", "name", "sections"],
  "additionalProperties": false,
  "properties": {
    "op": {"const": "loft"},
    "name": {"type": "string", "minLength": 1, "maxLength": 128},
    "sections": {"type": "array", "minItems": 2, "maxItems": 64, "items": {"type": "object", "required": ["profile", "z"], "additionalProperties": false, "properties": {"profile": {"type": "string", "minLength": 1, "maxLength": 128}, "z": {"type": "number", "minimum": -6.805646932770577e+38, "maximum": 6.805646932770577e+38}}}}
  }
}
```
- Vertex correspondence is by loop and index; align every section before lofting.
- At most 600,000 vertices or triangles in the result.

**Example**

```json
{"op": "loft", "name": "part", "sections": [{"profile": "outline", "z": 0}, {"profile": "outline", "z": 5}]}
```

**Common errors**

- Loft needs strictly increasing heights and matching loop and vertex counts. Align corresponding first vertices.

## `sweep`

Carry a profile along a 3D polyline using parallel-transport frames.

**Schema, defaults and limits**

```json
{
  "type": "object",
  "required": ["op", "name", "profile", "path"],
  "additionalProperties": false,
  "properties": {
    "op": {"const": "sweep"},
    "name": {"type": "string", "minLength": 1, "maxLength": 128},
    "profile": {"type": "string", "minLength": 1, "maxLength": 128},
    "path": {"type": "array", "minItems": 2, "maxItems": 256, "items": {"type": "array", "minItems": 3, "maxItems": 3, "items": {"type": "number", "minimum": -6.805646932770577e+38, "maximum": 6.805646932770577e+38}}},
    "up": {"type": "array", "minItems": 3, "maxItems": 3, "items": {"type": "number"}, "default": [0, 1, 0], "description": "Direction hint for the initial profile +Y axis."},
    "closed": {"type": "boolean", "default": false}
  }
}
```
- Open paths are capped; closed paths need at least three distinct stations.
- At most 600,000 vertices or triangles in the result.

**Example**

```json
{"op": "sweep", "name": "part", "profile": "outline", "path": [[0, 0, 0], [0, 0, 5], [3, 0, 9]]}
```

**Common errors**

- Remove repeated stations and split the path at reversals. Use a smaller profile at tight bends.

## `bevel`

Chamfer the sharp edges of a closed convex mesh.

**Schema, defaults and limits**

```json
{
  "type": "object",
  "required": ["op", "target"],
  "additionalProperties": false,
  "properties": {
    "op": {"const": "bevel"},
    "target": {"type": "string", "minLength": 1, "maxLength": 128},
    "width": {"type": "number", "exclusiveMinimum": 0, "default": 0.1, "description": "Setback from each sharp edge along its incident faces."}
  }
}
```
- At most 2,048 input triangles and 256 distinct sharp-edge cuts.
- Single straight chamfer; flat triangulation diagonals are unchanged.

**Example**

```json
{"op": "bevel", "target": "part", "width": 0.08}
```

**Common errors**

- Bevel needs a convex, watertight mesh. Reduce the width if it consumes an original face.

## `subdivide`

Round a mesh using Loop subdivision on shared triangle edges.

**Schema, defaults and limits**

```json
{
  "type": "object",
  "required": ["op", "target"],
  "additionalProperties": false,
  "properties": {
    "op": {"const": "subdivide"},
    "target": {"type": "string", "minLength": 1, "maxLength": 128},
    "levels": {"type": "integer", "minimum": 0, "maximum": 4, "default": 1, "description": "Loop refinement levels; zero keeps the input."}
  }
}
```
- Each level produces four triangles per input face. Boundaries use the Loop boundary stencil.
- At most 1,000,000 vertices or triangles. The session RAM and time budgets also apply.

**Example**

```json
{"op": "subdivide", "target": "part", "levels": 1}
```

**Common errors**

- The mesh needs consistently wound manifold triangles. Inspect and repair invalid faces, edges, or vertex fans.
- Subdivision exceeds the face or RAM limit: lower levels or simplify the source first.

## `smooth`

Smooth vertex positions with uniform Laplacian or paired Taubin passes.

**Schema, defaults and limits**

```json
{
  "type": "object",
  "required": ["op", "target"],
  "additionalProperties": false,
  "properties": {
    "op": {"const": "smooth"},
    "target": {"type": "string", "minLength": 1, "maxLength": 128},
    "method": {"type": "string", "enum": ["taubin", "laplacian"], "default": "taubin"},
    "iterations": {"type": "integer", "minimum": 1, "maximum": 50, "default": 1, "description": "Number of steps (two passes per Taubin step)."},
    "strength": {"type": "number", "exclusiveMinimum": 0, "maximum": 1, "default": 0.5, "description": "Positive Laplacian weight; Taubin accepts at most 0.5."},
    "preserve_boundary": {"type": "boolean", "default": true, "description": "Keep the original open boundary vertices fixed."}
  }
}
```
- Open rims are pinned by default; otherwise they use only their two boundary neighbors.
- At most 1,000,000 vertices or triangles. The session RAM and time budgets also apply.

**Example**

```json
{"op": "smooth", "target": "part", "method": "taubin", "iterations": 2}
```

**Common errors**

- The mesh needs consistently wound manifold triangles. Inspect and repair invalid faces, edges, or vertex fans.
- A face folded or collapsed: lower strength or iterations.

## `simplify`

Reduce face count with topology-checked quadric edge collapses.

**Schema, defaults and limits**

```json
{
  "type": "object",
  "required": ["op", "target"],
  "additionalProperties": false,
  "properties": {
    "op": {"const": "simplify"},
    "target": {"type": "string", "minLength": 1, "maxLength": 128},
    "target_faces": {"type": ["integer", "null"], "minimum": 1, "maximum": 1000000, "default": null, "description": "Upper bound on output triangles, per selected mesh."},
    "ratio": {"type": ["number", "null"], "exclusiveMinimum": 0, "maximum": 1, "default": null, "description": "Fraction of input faces to retain. Omit both target options for half."},
    "preserve_boundary": {"type": "boolean", "default": true, "description": "Keep the original open boundary vertices fixed."}
  }
}
```
- Choose target_faces or ratio; the implicit ratio is 0.5. A fractional target rounds up.
- At most 20,000,000 face visits in collapse rounds. A failed reduction publishes no partial mesh.
- At most 1,000,000 vertices or triangles. The session RAM and time budgets also apply.

**Example**

```json
{"op": "simplify", "target": "part", "target_faces": 8}
```

**Common errors**

- The mesh needs consistently wound manifold triangles. Inspect and repair invalid faces, edges, or vertex fans.
- Target is unreachable safely: choose a higher face count or allow boundary collapses.

## `sdf_create`

Create a named signed-distance primitive (negative inside).

**Schema, defaults and limits**

```json
{
  "type": "object",
  "required": ["op", "name"],
  "additionalProperties": false,
  "properties": {
    "op": {"const": "sdf_create"},
    "name": {"type": "string", "minLength": 1, "maxLength": 128},
    "shape": {"type": "string", "enum": ["sphere", "box", "capsule", "torus", "cylinder", "plane"], "default": "sphere"},
    "center": {"type": "array", "minItems": 3, "maxItems": 3, "items": {"type": "number", "minimum": -6.805646932770577e+38, "maximum": 6.805646932770577e+38}, "default": [0, 0, 0], "description": "World-space translation."},
    "radius": {"type": "number", "exclusiveMinimum": 0, "maximum": 3.4028234663852886e+38, "default": 1.0, "description": "Sphere, capsule or cylinder radius."},
    "size": {"type": "array", "minItems": 3, "maxItems": 3, "items": {"type": "number", "exclusiveMinimum": 0, "maximum": 3.4028234663852886e+38}, "default": [2, 2, 2], "description": "Full box sizes."},
    "height": {"type": "number", "exclusiveMinimum": 0, "maximum": 3.4028234663852886e+38, "default": 2.0, "description": "Full cylinder height along Z."},
    "major_radius": {"type": "number", "exclusiveMinimum": 0, "maximum": 3.4028234663852886e+38, "default": 2.0, "description": "Torus ring radius."},
    "minor_radius": {"type": "number", "exclusiveMinimum": 0, "maximum": 3.4028234663852886e+38, "default": 0.5, "description": "Torus tube radius."},
    "normal": {"type": "array", "minItems": 3, "maxItems": 3, "items": {"type": "number"}, "default": [0, 0, 1], "description": "Plane normal, normalized internally."},
    "offset": {"type": "number", "minimum": -6.805646932770577e+38, "maximum": 6.805646932770577e+38, "default": 0.0, "description": "Signed plane offset from center."},
    "start": {"type": "array", "minItems": 3, "maxItems": 3, "items": {"type": "number", "minimum": -6.805646932770577e+38, "maximum": 6.805646932770577e+38}, "default": [0, 0, -1], "description": "Capsule start relative to center."},
    "end": {"type": "array", "minItems": 3, "maxItems": 3, "items": {"type": "number", "minimum": -6.805646932770577e+38, "maximum": 6.805646932770577e+38}, "default": [0, 0, 1], "description": "Capsule end relative to center."}
  }
}
```
- Fields are reusable; only sdf_to_mesh creates exportable geometry.

**Example**

```json
{"op": "sdf_create", "name": "part", "shape": "sphere", "radius": 2}
```

**Common errors**

- Invalid primitive: use positive dimensions and a nonzero plane normal.

## `sdf_combine`

Combine signed fields and update the target.

**Schema, defaults and limits**

```json
{
  "type": "object",
  "required": ["op", "target", "other"],
  "additionalProperties": false,
  "properties": {
    "op": {"const": "sdf_combine"},
    "target": {"type": "string", "minLength": 1, "maxLength": 128},
    "other": {"type": "string", "minLength": 1, "maxLength": 128},
    "mode": {"type": "string", "enum": ["union", "subtract", "intersect"], "default": "union"},
    "k": {"type": "number", "minimum": 0, "maximum": 3.4028234663852886e+38, "default": 0.0, "description": "Smoothing radius; zero uses exact min/max."}
  }
}
```
- At most 256 expanded expression nodes and depth 48.

**Example**

```json
{"op": "sdf_combine", "target": "body", "other": "lobe", "k": 0.6}
```

**Common errors**

- Both operands must be named SDFs. Create them with sdf_create first.

## `sdf_domain`

Warp the target field without allocating a mesh.

**Schema, defaults and limits**

```json
{
  "type": "object",
  "required": ["op", "target"],
  "additionalProperties": false,
  "properties": {
    "op": {"const": "sdf_domain"},
    "target": {"type": "string", "minLength": 1, "maxLength": 128},
    "mode": {"type": "string", "enum": ["twist", "bend", "repeat", "noise_displace"], "default": "twist"},
    "amount": {"type": "number", "minimum": -6.805646932770577e+38, "maximum": 6.805646932770577e+38, "default": 0.0, "description": "Degrees per unit for twist/bend; amplitude for noise."},
    "period": {"type": "array", "minItems": 3, "maxItems": 3, "items": {"type": "number", "minimum": 0, "maximum": 3.4028234663852886e+38}, "default": [0, 0, 0], "description": "Repeat spacing per axis; zero leaves that axis unchanged."},
    "frequency": {"type": "number", "exclusiveMinimum": 0, "maximum": 3.4028234663852886e+38, "default": 1.0, "description": "Noise lattice cells per scene unit."},
    "seed": {"type": "integer", "minimum": 0, "maximum": 4294967295, "default": 0, "description": "Deterministic noise seed."}
  }
}
```
- Twist is about Z. Bend curves X into the XY plane. Repeated fields have no automatic bounds.

**Example**

```json
{"op": "sdf_domain", "target": "body", "mode": "noise_displace", "amount": 0.12, "frequency": 2}
```

**Common errors**

- Repeat spacing must contain the centered field on each repeated axis; a bend must fit within one arc.

## `sdf_to_mesh`

Sample a field in bricks and join an indexed surface-net mesh.

**Schema, defaults and limits**

```json
{
  "type": "object",
  "required": ["op", "name", "field"],
  "additionalProperties": false,
  "properties": {
    "op": {"const": "sdf_to_mesh"},
    "name": {"type": "string", "minLength": 1, "maxLength": 128},
    "field": {"type": "string", "minLength": 1, "maxLength": 128},
    "resolution": {"anyOf": [{"type": "integer", "minimum": 8, "maximum": 512}, {"type": "array", "minItems": 3, "maxItems": 3, "items": {"type": "integer", "minimum": 8, "maximum": 512}}], "default": 64, "description": "Cell count on each axis, or [nx, ny, nz]."},
    "bounds": {"anyOf": [{"type": "object", "required": ["min", "max"], "additionalProperties": false, "properties": {"min": {"type": "array", "minItems": 3, "maxItems": 3, "items": {"type": "number", "minimum": -6.805646932770577e+38, "maximum": 6.805646932770577e+38}}, "max": {"type": "array", "minItems": 3, "maxItems": 3, "items": {"type": "number", "minimum": -6.805646932770577e+38, "maximum": 6.805646932770577e+38}}}}, {"type": "null"}], "default": null, "description": "World AABB; null uses padded field bounds."},
    "chunk_size": {"type": "integer", "minimum": 4, "maximum": 32, "default": 24, "description": "Maximum cells along a brick side."},
    "allow_open": {"type": "boolean", "default": false, "description": "Allow clipping a field at the domain boundary."}
  }
}
```
- Output cap: 300,000 vertices / 512,000 triangles. Bricks are sampled independently.
- At most 640,000,000 weighted field-sample operations; the session also checks RAM and timeout.

**Example**

```json
{"op": "sdf_to_mesh", "name": "part", "field": "body", "resolution": 36}
```

**Common errors**

- Unbounded field: provide a sampling AABB.
- Surface reaches the sampling boundary: enlarge bounds or allow an open clipped mesh.
- SDF memory or output budget exceeded: lower resolution or chunk_size, tighten bounds, or split the field.

## `transform`

Scale, rotate around fixed X/Y/Z axes, then translate an object or group.

**Schema, defaults and limits**

```json
{
  "type": "object",
  "required": ["op", "target"],
  "additionalProperties": false,
  "properties": {
    "op": {"const": "transform"},
    "target": {"type": "string", "minLength": 1, "maxLength": 128},
    "move": {"type": "array", "minItems": 3, "maxItems": 3, "items": {"type": "number"}, "default": [0, 0, 0], "description": "Translation in scene units."},
    "rotate": {"type": "array", "minItems": 3, "maxItems": 3, "items": {"type": "number"}, "default": [0, 0, 0], "description": "Euler angles in degrees; pivot is the origin."},
    "scale": {"type": "array", "minItems": 3, "maxItems": 3, "items": {"type": "number", "not": {"const": 0}}, "default": [1, 1, 1], "description": "Per-axis factors. Reflections preserve outward winding."}
  }
}
```

**Example**

```json
{"op": "transform", "target": "part", "rotate": [0, 0, 90], "move": [0, 0, 5]}
```

**Common errors**

- Zero scale collapses faces. Use a nonzero factor on each axis, or create_plane for a sheet.

## `boolean`

Combine two oriented solids; update the target and keep the other mesh.

**Schema, defaults and limits**

```json
{
  "type": "object",
  "required": ["op", "target", "other"],
  "additionalProperties": false,
  "properties": {
    "op": {"const": "boolean"},
    "target": {"type": "string", "minLength": 1, "maxLength": 128},
    "other": {"type": "string", "minLength": 1, "maxLength": 128},
    "mode": {"type": "string", "enum": ["union", "subtract", "intersect"], "default": "union"},
    "backend": {"type": "string", "enum": ["auto", "builtin", "manifold3d"], "default": "auto"}
  }
}
```
- Combined input/output face caps: built-in 4,096/64,000; manifold3d 250,000/500,000.
- A scene job reserves at most 24 times the input face bounds (with a 256-face minimum, subject to the backend cap).
- Built-in work caps: 3,000,000 plane classifications and 4,000,000 seam candidates.
- Built-in plane tolerance is 5e-08 × the combined bounds diagonal.
- Built-in seam welding uses 2e-07 × the combined bounds diagonal.
- A failed seam check can retry at 4e-07 × the combined bounds diagonal.
- Empty intersections or complete subtraction produce an empty mesh. The operation requires mesh objects, not groups.
- Auto chooses an installed manifold3d backend when available. History records the resolved backend.

**Example**

```json
{"op": "boolean", "target": "part", "other": "tool", "mode": "union"}
```

**Common errors**

- Operands must be watertight and consistently wound: repair the named mesh first.
- Boolean could not produce a watertight result: simplify the operands, adjust contact, or try the fast backend.

## `mirror`

Reflect a mesh or group through a plane, preserving outward winding.

**Schema, defaults and limits**

```json
{
  "type": "object",
  "required": ["op", "target"],
  "additionalProperties": false,
  "properties": {
    "op": {"const": "mirror"},
    "target": {"type": "string", "minLength": 1, "maxLength": 128},
    "normal": {"type": "array", "minItems": 3, "maxItems": 3, "items": {"type": "number"}, "default": [1, 0, 0], "description": "Nonzero normal; normalized before use."},
    "offset": {"type": "number", "minimum": -6.805646932770577e+38, "maximum": 6.805646932770577e+38, "default": 0.0, "description": "Signed plane distance from the origin."}
  }
}
```
- Updates the target in place. Duplicate the mesh first to keep both versions.

**Example**

```json
{"op": "mirror", "target": "part", "offset": 3}
```

**Common errors**

- Mirror requires a nonzero plane normal. Use [1,0,0] for an X reflection.

## `array`

Repeat each selected mesh in a linear, polar, or Cartesian grid pattern.

**Schema, defaults and limits**

```json
{
  "type": "object",
  "required": ["op", "target"],
  "additionalProperties": false,
  "properties": {
    "op": {"const": "array"},
    "target": {"type": "string", "minLength": 1, "maxLength": 128},
    "pattern": {"type": "string", "enum": ["linear", "polar", "grid"], "default": "linear"},
    "count": {"anyOf": [{"type": "integer", "minimum": 1, "maximum": 512}, {"type": "array", "minItems": 3, "maxItems": 3, "items": {"type": "integer", "minimum": 1, "maximum": 512}}, {"type": "null"}], "default": null, "description": "Include the original: integer for linear/polar or XYZ counts for grid."},
    "step": {"anyOf": [{"type": "array", "minItems": 3, "maxItems": 3, "items": {"type": "number", "minimum": -6.805646932770577e+38, "maximum": 6.805646932770577e+38}}, {"type": "null"}], "default": null, "description": "Translation per linear copy or spacing per grid axis."},
    "angle": {"type": "number", "minimum": -360, "maximum": 360, "default": 360.0, "description": "Total polar sweep in degrees. A full turn omits the repeated endpoint."},
    "axis": {"type": "array", "minItems": 3, "maxItems": 3, "items": {"type": "number"}, "default": [0, 0, 1], "description": "Polar rotation axis, through center."},
    "center": {"type": "array", "minItems": 3, "maxItems": 3, "items": {"type": "number", "minimum": -6.805646932770577e+38, "maximum": 6.805646932770577e+38}, "default": [0, 0, 0], "description": "Polar pivot in scene units."}
  }
}
```
- At most 512 copies or 1,000,000 vertices or faces per result.
- Defaults: 2 copies (linear/polar) or [2,2,1] (grid); step [1,0,0] (linear) or [1,1,1] (grid).
- Copies remain separate shells, even when they touch or overlap.

**Example**

```json
{"op": "array", "target": "part", "pattern": "linear", "count": 3, "step": [2, 0, 0]}
```

**Common errors**

- Use nonzero spacing on repeated grid axes and a nonzero polar axis.

## `group`

Create or replace an ordered group of mesh objects.

**Schema, defaults and limits**

```json
{
  "type": "object",
  "required": ["op", "name", "members"],
  "additionalProperties": false,
  "properties": {
    "op": {"const": "group"},
    "name": {"type": "string", "minLength": 1, "maxLength": 128},
    "members": {"type": "array", "minItems": 1, "maxItems": 256, "uniqueItems": true, "items": {"type": "string", "minLength": 1, "maxLength": 128}}
  }
}
```
- Groups may overlap; groups cannot contain groups.

**Example**

```json
{"op": "group", "name": "assembly", "members": ["part"]}
```

**Common errors**

- Missing member: create each mesh before grouping it.

## `rename`

Rename an item and update its group memberships.

**Schema, defaults and limits**

```json
{
  "type": "object",
  "required": ["op", "target", "name"],
  "additionalProperties": false,
  "properties": {
    "op": {"const": "rename"},
    "target": {"type": "string", "minLength": 1, "maxLength": 128},
    "name": {"type": "string", "minLength": 1, "maxLength": 128}
  }
}
```

**Example**

```json
{"op": "rename", "target": "part", "name": "stock"}
```

**Common errors**

- Name conflict: choose an unused object or group name.

## `duplicate`

Share a mesh, profile or SDF under a new name.

**Schema, defaults and limits**

```json
{
  "type": "object",
  "required": ["op", "target", "name"],
  "additionalProperties": false,
  "properties": {
    "op": {"const": "duplicate"},
    "target": {"type": "string", "minLength": 1, "maxLength": 128},
    "name": {"type": "string", "minLength": 1, "maxLength": 128}
  }
}
```

**Example**

```json
{"op": "duplicate", "target": "part", "name": "copy"}
```

**Common errors**

- Target is a group: duplicate its individual mesh objects instead.

## `delete`

Remove a mesh, profile or SDF, or dissolve a group.

**Schema, defaults and limits**

```json
{
  "type": "object",
  "required": ["op", "target"],
  "additionalProperties": false,
  "properties": {
    "op": {"const": "delete"},
    "target": {"type": "string", "minLength": 1, "maxLength": 128}
  }
}
```

**Example**

```json
{"op": "delete", "target": "part"}
```

**Common errors**

- Missing target: use an existing object or group name.

## `create_mesh`

Create a small indexed mesh from inline JSON triangles.

**Schema, defaults and limits**

```json
{
  "type": "object",
  "required": ["op", "name", "vertices", "faces"],
  "additionalProperties": false,
  "properties": {
    "op": {"const": "create_mesh"},
    "name": {"type": "string", "minLength": 1, "maxLength": 128},
    "vertices": {"type": "array", "minItems": 0, "maxItems": 8192, "description": "Finite XYZ rows in scene units.", "items": {"type": "array", "minItems": 3, "maxItems": 3, "items": {"type": "number"}}},
    "faces": {"type": "array", "minItems": 0, "maxItems": 16384, "description": "Zero-based triangle indices into vertices.", "items": {"type": "array", "minItems": 3, "maxItems": 3, "items": {"type": "integer", "minimum": 0, "maximum": 8191}}}
  }
}
```
- Small data fixture for inspection and repair; only inline arrays are accepted.

**Example**

```json
{"op": "create_mesh", "name": "part", "vertices": [[0, 0, 0], [1, 0, 0], [0, 1, 0]], "faces": [[0, 1, 2]]}
```

**Common errors**

- A face references a missing vertex: use zero-based indices into the supplied vertices.

## `import_mesh`

Import one indexed triangle mesh from a workspace file.

**Schema, defaults and limits**

```json
{
  "type": "object",
  "required": ["op", "name"],
  "additionalProperties": false,
  "properties": {
    "op": {"const": "import_mesh"},
    "name": {"type": "string", "minLength": 1, "maxLength": 128},
    "path": {"type": ["string", "null"], "minLength": 1, "maxLength": 512, "default": null, "description": "Relative workspace input; required unless replaying a captured snapshot."},
    "format": {"type": "string", "enum": ["auto", "obj", "stl", "ply", "glb"], "default": "auto", "description": "Auto uses the filename extension. STL accepts binary and ASCII."},
    "units": {"anyOf": [{"type": "string", "enum": ["mm", "cm", "m", "in"]}, {"type": "null"}], "default": null, "description": "Units for OBJ, STL or PLY; null means scene units. GLB is in metres."},
    "node": {"anyOf": [{"type": "string", "minLength": 1, "maxLength": 128}, {"type": "integer", "minimum": 0}, {"type": "null"}], "default": null, "description": "GLB only: mesh node name or zero-based node index in the active scene."},
    "primitive": {"type": ["integer", "null"], "minimum": 0, "default": null, "description": "GLB only: zero-based primitive index for a node with multiple primitives."},
    "snapshot": {"anyOf": [{"type": "object", "additionalProperties": false, "required": ["vertex_count", "face_count", "data"], "properties": {"vertex_count": {"type": "integer", "minimum": 1, "maximum": 300000}, "face_count": {"type": "integer", "minimum": 1, "maximum": 300000}, "data": {"type": "string", "minLength": 32, "maxLength": 6000000, "contentEncoding": "base64", "description": "Packed little-endian float32 XYZ followed by uint32 triangles."}, "material": {"anyOf": [{"type": "object", "additionalProperties": false, "properties": {"base_color": {"type": "array", "minItems": 3, "maxItems": 3, "items": {"type": "number", "minimum": 0, "maximum": 1}, "default": [1.0, 1.0, 1.0], "description": "Linear RGB channels from 0 to 1."}, "metallic": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.0}, "roughness": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.5}}}, {"type": "null"}]}}}, {"type": "null"}], "default": null, "description": "History supplies normalized mesh bytes and optional material in place of a path."}
  }
}
```
- Files: up to 24,000,000 bytes; output: up to 300,000 vertices or triangles and 4,500,000 packed geometry bytes. The session RAM, history and time limits also apply.
- GLB needs embedded buffers and static triangles. OBJ, STL and PLY import geometry only.

**Example**

```json
{"op": "import_mesh", "name": "imported", "path": "part.stl"}
```

**Common errors**

- The file must contain supported triangle geometry. Triangulate polygons before export.
- If the GLB has several mesh nodes or primitives, select one explicitly.

## `set_material`

Replace or clear the material on a mesh or each member of a group.

**Schema, defaults and limits**

```json
{
  "type": "object",
  "required": ["op", "target", "material"],
  "additionalProperties": false,
  "properties": {
    "op": {"const": "set_material"},
    "target": {"type": "string", "minLength": 1, "maxLength": 128},
    "material": {"anyOf": [{"type": "object", "additionalProperties": false, "properties": {"base_color": {"type": "array", "minItems": 3, "maxItems": 3, "items": {"type": "number", "minimum": 0, "maximum": 1}, "default": [1.0, 1.0, 1.0], "description": "Linear RGB channels from 0 to 1."}, "metallic": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.0}, "roughness": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.5}}}, {"type": "null"}]}
  }
}
```
- One opaque material per mesh object. GLB preserves factors; solid previews display base color.

**Example**

```json
{"op": "set_material", "target": "part", "material": {"base_color": [0.04, 0.36, 0.72], "metallic": 0.1, "roughness": 0.4}}
```

**Common errors**

- Only mesh objects and groups can have materials. Convert a profile or field to a mesh first.

## `repair`

Clean local mesh defects on an object or group.

**Schema, defaults and limits**

```json
{
  "type": "object",
  "required": ["op", "target"],
  "additionalProperties": false,
  "properties": {
    "op": {"const": "repair"},
    "target": {"type": "string", "minLength": 1, "maxLength": 128},
    "strategy": {"type": "string", "enum": ["auto"], "default": "auto"}
  }
}
```
- Weld tolerance: 1e-08 of the referenced bounding-box diagonal.
- Cap simple planar loops of 3–12 edges, at most 85% of the shell diagonal, with a noncoplanar rim.
- Remove detached shells below 1% of the main shell span and 0.01% of its area.
- Conservative cleanup; inspect the result before export.

**Example**

```json
{"op": "repair", "target": "part"}
```

**Common errors**

- Repair found no usable triangles: rebuild the object or supply intact faces.

## Scene calls

Pass these argument objects to the corresponding `Session` methods.

### `new_scene`

Reset the current scene and history.

**Schema, defaults and limits**

```json
{
  "type": "object",
  "required": [],
  "additionalProperties": false,
  "properties": {
    "units": {"type": "string", "enum": ["mm", "cm", "m", "in"], "default": "mm"}
  }
}
```

**Example**

```json
{"units": "mm"}
```

**Common errors**

- Unknown units: choose mm, cm, m, or in.

### `apply_ops`

Apply a batch of modeling edits atomically.

**Schema, defaults and limits**

```json
{
  "type": "object",
  "required": ["ops"],
  "additionalProperties": false,
  "properties": {
    "ops": {"type": "array", "minItems": 1, "maxItems": 256, "items": {"type": "object", "required": ["op"], "properties": {"op": {"type": "string", "enum": ["create_box", "create_sphere", "create_cylinder", "create_cone", "create_torus", "create_plane", "create_polygon_profile", "extrude_profile", "revolve_profile", "loft", "sweep", "bevel", "subdivide", "smooth", "simplify", "sdf_create", "sdf_combine", "sdf_domain", "sdf_to_mesh", "transform", "boolean", "mirror", "array", "group", "rename", "duplicate", "delete", "create_mesh", "import_mesh", "set_material", "repair"]}}}, "description": "Use help(op:<name>) for each operation\u2019s parameters."}
  }
}
```
- One call accepts 1–256 operations.

**Example**

```json
{"ops": [{"op": "create_box", "name": "block"}]}
```

**Common errors**

- An operation failed: fix the reported ops[index] and resubmit the batch.

### `render`

Render a labeled PNG with source-mesh measurements.

**Schema, defaults and limits**

```json
{
  "type": "object",
  "required": [],
  "additionalProperties": false,
  "properties": {
    "views": {"type": "string", "enum": ["contact_sheet", "front", "right", "top", "perspective"], "default": "contact_sheet"},
    "wireframe": {"type": "boolean", "default": false},
    "section": {"anyOf": [{"type": "object", "required": ["normal", "offset"], "additionalProperties": false, "properties": {"normal": {"type": "array", "minItems": 3, "maxItems": 3, "items": {"type": "number"}}, "offset": {"type": "number", "minimum": -6.805646932770577e+38, "maximum": 6.805646932770577e+38}}}, {"type": "null"}], "default": null, "description": "Keep dot(normalized normal, point) <= offset, in scene units."},
    "focus": {"anyOf": [{"type": "string", "minLength": 1, "maxLength": 128}, {"type": "object", "required": ["min", "max"], "additionalProperties": false, "properties": {"min": {"type": "array", "minItems": 3, "maxItems": 3, "items": {"type": "number", "minimum": -6.805646932770577e+38, "maximum": 6.805646932770577e+38}}, "max": {"type": "array", "minItems": 3, "maxItems": 3, "items": {"type": "number", "minimum": -6.805646932770577e+38, "maximum": 6.805646932770577e+38}}}}, {"type": "null"}], "default": null, "description": "Isolate a named object/group or crop to a world-space box."},
    "size": {"type": "integer", "minimum": 128, "maximum": 1024, "default": 512, "description": "Square PNG side in pixels."},
    "highlight_issues": {"type": "boolean", "default": true},
    "mode": {"type": "string", "enum": ["solid", "normals", "depth"], "default": "solid"}
  }
}
```
- Preview budget defaults to 150,000 triangles; the host can configure it.
- Highlighting searches at most 120,000 candidate visits and 20,000 triangle tests per source mesh. Use full inspect for deeper checks.

**Example**

```json
{"views": "contact_sheet", "focus": "part", "wireframe": true}
```

**Common errors**

- Invalid section: give a nonzero normal and an offset in scene units.
- Invalid focus: use a scene name or a box with min < max along each axis.

### `inspect`

Measure named meshes and locate geometry issues.

**Schema, defaults and limits**

```json
{
  "type": "object",
  "required": [],
  "additionalProperties": false,
  "properties": {
    "target": {"type": ["string", "null"], "minLength": 1, "maxLength": 128, "default": null},
    "level": {"type": "string", "enum": ["summary", "full"], "default": "summary"}
  }
}
```
- Spatial checks run at full level and are bounded per mesh.
- Intersection grid: up to 600,000 triangle-cell entries, 800,000 candidate visits and 120,000 narrow tests.
- Thin walls: up to 128 rays and 240,000 candidate visits; flag distances up to 2% of the shell diagonal.

**Example**

```json
{"target": "part", "level": "full"}
```

**Common errors**

- Missing target: use an existing name or omit target for the scene.

### `history`

List, undo, redo, or seek scene history.

**Schema, defaults and limits**

```json
{
  "type": "object",
  "required": [],
  "additionalProperties": false,
  "properties": {
    "action": {"type": "string", "enum": ["list", "undo", "redo", "goto"], "default": "list"},
    "step": {"type": ["integer", "null"], "minimum": 0, "maximum": 4096, "default": null}
  }
}
```
- History holds up to 4,096 operations and 8,000,000 bytes.

**Example**

```json
{"action": "goto", "step": 1}
```

**Common errors**

- Only goto accepts a step; use list to see the active cursor and total.

### `export`

Validate and save selected scene meshes.

**Schema, defaults and limits**

```json
{
  "type": "object",
  "required": ["path"],
  "additionalProperties": false,
  "properties": {
    "format": {"type": "string", "enum": ["glb", "obj", "stl", "stl_ascii", "ply"], "default": "glb"},
    "path": {"type": "string", "minLength": 1, "maxLength": 512, "description": "Relative output path in the workspace; parent must exist."},
    "target": {"type": ["string", "null"], "minLength": 1, "maxLength": 128, "default": null}
  }
}
```
- GLB uses Y-up metres and preserves material factors; OBJ, STL and PLY keep scene coordinates only.
- An existing regular destination is replaced only after validation and encoding succeed.

**Example**

```json
{"path": "part.glb", "target": "part"}
```

**Common errors**

- Unsafe path: use a workspace-relative path without links or traversal.
- No triangles to export: create a mesh or select a nonempty target.

### `repair`

Clean local mesh defects on an object or group.

**Schema, defaults and limits**

```json
{
  "type": "object",
  "required": ["target"],
  "additionalProperties": false,
  "properties": {
    "target": {"type": "string", "minLength": 1, "maxLength": 128},
    "strategy": {"type": "string", "enum": ["auto"], "default": "auto"}
  }
}
```
- Weld tolerance: 1e-08 of the referenced bounding-box diagonal.
- Cap simple planar loops of 3–12 edges, at most 85% of the shell diagonal, with a noncoplanar rim.
- Remove detached shells below 1% of the main shell span and 0.01% of its area.
- Conservative cleanup; inspect the result before export.

**Example**

```json
{"target": "part", "strategy": "auto"}
```

**Common errors**

- Repair found no usable triangles: rebuild the object or supply intact faces.

### `help`

Read examples, schemas, workflows, or limits.

**Schema, defaults and limits**

```json
{
  "type": "object",
  "required": [],
  "additionalProperties": false,
  "properties": {
    "topic": {"type": ["string", "null"], "minLength": 1, "maxLength": 128, "default": null, "description": "Topics: overview, workflow, ops, errors, limits, recipes, rendering, validation, booleans, profiles, modifiers, sdf, interchange, session, cli, op:<name>, tool:<name>."}
  }
}
```

**Example**

```json
{"topic": "op:create_box"}
```

**Common errors**

- Unknown topic: use help() for the index, or help("ops") for operation names.
