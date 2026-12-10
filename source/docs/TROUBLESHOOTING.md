# Troubleshooting

<!-- Generated from mini3d/registry.py and mini3d/reference.py. -->

| Operation | Symptom, cause and fix |
| --- | --- |
| `create_box` | Invalid size: lengths must be finite and positive. Supply one full length per axis. |
| `create_sphere` | Invalid segments: a ring needs 3 to 512 samples. Try segments=32. |
| `create_sphere` | Invalid rings: latitude needs 2 to 256 intervals. Try rings=16. |
| `create_cylinder` | Invalid segments: a ring needs 3 to 512 samples. Try segments=32. |
| `create_cone` | Invalid segments: a ring needs 3 to 512 samples. Try segments=32. |
| `create_torus` | Invalid segments: a ring needs 3 to 512 samples. Try segments=32. |
| `create_torus` | Tube closes the center hole: use minor_radius smaller than major_radius. |
| `create_plane` | Invalid size: lengths must be finite and positive. Supply one full length per axis. |
| `create_polygon_profile` | Profile loops must be simple; holes must be strictly inside and cannot touch, overlap, or contain each other. |
| `extrude_profile` | Use a nonzero height whose geometry survives float32 storage. |
| `revolve_profile` | Radius is the first profile coordinate and cannot be negative. |
| `loft` | Loft needs strictly increasing heights and matching loop and vertex counts. Align corresponding first vertices. |
| `sweep` | Remove repeated stations and split the path at reversals. Use a smaller profile at tight bends. |
| `bevel` | Bevel needs a convex, watertight mesh. Reduce the width if it consumes an original face. |
| `subdivide` | The mesh needs consistently wound manifold triangles. Inspect and repair invalid faces, edges, or vertex fans. |
| `subdivide` | Subdivision exceeds the face or RAM limit: lower levels or simplify the source first. |
| `smooth` | The mesh needs consistently wound manifold triangles. Inspect and repair invalid faces, edges, or vertex fans. |
| `smooth` | A face folded or collapsed: lower strength or iterations. |
| `simplify` | The mesh needs consistently wound manifold triangles. Inspect and repair invalid faces, edges, or vertex fans. |
| `simplify` | Target is unreachable safely: choose a higher face count or allow boundary collapses. |
| `sdf_create` | Invalid primitive: use positive dimensions and a nonzero plane normal. |
| `sdf_combine` | Both operands must be named SDFs. Create them with sdf_create first. |
| `sdf_domain` | Repeat spacing must contain the centered field on each repeated axis; a bend must fit within one arc. |
| `sdf_to_mesh` | Unbounded field: provide a sampling AABB. |
| `sdf_to_mesh` | Surface reaches the sampling boundary: enlarge bounds or allow an open clipped mesh. |
| `sdf_to_mesh` | SDF memory or output budget exceeded: lower resolution or chunk_size, tighten bounds, or split the field. |
| `transform` | Zero scale collapses faces. Use a nonzero factor on each axis, or create_plane for a sheet. |
| `boolean` | Operands must be watertight and consistently wound: repair the named mesh first. |
| `boolean` | Boolean could not produce a watertight result: simplify the operands, adjust contact, or try the fast backend. |
| `mirror` | Mirror requires a nonzero plane normal. Use [1,0,0] for an X reflection. |
| `array` | Use nonzero spacing on repeated grid axes and a nonzero polar axis. |
| `group` | Missing member: create each mesh before grouping it. |
| `rename` | Name conflict: choose an unused object or group name. |
| `duplicate` | Target is a group: duplicate its individual mesh objects instead. |
| `delete` | Missing target: use an existing object or group name. |
| `create_mesh` | A face references a missing vertex: use zero-based indices into the supplied vertices. |
| `import_mesh` | The file must contain supported triangle geometry. Triangulate polygons before export. |
| `import_mesh` | If the GLB has several mesh nodes or primitives, select one explicitly. |
| `set_material` | Only mesh objects and groups can have materials. Convert a profile or field to a mesh first. |
| `repair` | Repair found no usable triangles: rebuild the object or supply intact faces. |
| `new_scene` | Unknown units: choose mm, cm, m, or in. |
| `apply_ops` | An operation failed: fix the reported ops[index] and resubmit the batch. |
| `render` | Invalid section: give a nonzero normal and an offset in scene units. |
| `render` | Invalid focus: use a scene name or a box with min < max along each axis. |
| `inspect` | Missing target: use an existing name or omit target for the scene. |
| `history` | Only goto accepts a step; use list to see the active cursor and total. |
| `export` | Unsafe path: use a workspace-relative path without links or traversal. |
| `export` | No triangles to export: create a mesh or select a nonempty target. |
| `help` | Unknown topic: use help() for the index, or help("ops") for operation names. |

## File and measurement issues

| Symptom | Cause | Fix |
| --- | --- | --- |
| GLB needs a triangle | No faces to export | Supply a mesh with at least one triangle. |
| STL or OBJ imports at a different scale | These encoders preserve unitless numbers | Select your scene units in the receiving app. |
| GLB appears rotated if only positions are read | glTF applies a node matrix to local coordinates | Apply the node transform for Y-up metres. |
| Volume is zero on a plane | A sheet has no enclosed interior | Measure surface area, or build a closed solid. |
| Small features disappear far from the origin | float32 spacing grows with coordinate magnitude | Model closer to the origin or enlarge the feature relative to the part. |

## Scene and history

| Symptom | Cause | Fix |
| --- | --- | --- |
| `ops[i]` failed | The zero-based operation at index i was invalid | Correct that entry and retry the whole batch; the original scene and redo tail are intact. |
| Memory budget exceeded | Host RSS plus estimated scratch exceeds the configured bytes | Reduce segments/rings or split the batch; increase the host budget if appropriate. |
| Worker timed out | The deadline included planning, worker startup and geometry | Split the feature into smaller batches or raise `timeout_seconds`. |
| History step out of range | Step 0 is empty; each operation adds one step | Use `history("list")` for the cursor and total. A successful branch replaces the redo tail. |

## Inspection and repair

| Finding | Cause | Fix |
| --- | --- | --- |
| Boundary edges | An open rim or unwelded vertices | Run `repair` on accidental seams or small holes. Keep intentional open sheets. |
| Inconsistent winding | Two faces traverse a shared edge in the same direction | Run `repair`, then check `inconsistent_winding` and `inward_shells`. |
| Ambiguous shell orientation | A negative shell overlaps another shell’s bounds | Confirm whether it is a cavity before changing its winding. |
| Self-intersections or thin walls | Faces cross or opposing surfaces are close | Use the reported location; edit local geometry and inspect again. |
| Intersection search capped | Part of a large or crowded mesh was skipped | Do not infer clearance from a zero count. Inspect simpler components separately. |

## Preview issues

| Finding | Cause | Fix |
| --- | --- | --- |
| Section or region looks empty | No visible geometry survived the clip | Check the sign of the section normal, the offset, and the focus box. |
| Preview LOD | The image used a simplified copy within the face budget | Focus on one part to retain more detail. Measurements and exported geometry still use the source mesh. |
| Geometry is visible but issue markers are incomplete | The render used a capped crossing search | Run `inspect(level="full")` for deeper coverage. |
