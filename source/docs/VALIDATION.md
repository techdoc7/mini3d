# Validation and repair

For quick measurements, call `session.inspect("body")`. Use `session.inspect("body", level="full")` before exporting a suspect part, and inspect the same target again after a repair. A target may be an object or a group; omit it to inspect the whole scene.

## Read an inspection report

| Field | Meaning |
| --- | --- |
| `bbox`, `vertices`, `faces`, `surface_area` | Min/max XYZ, input buffer counts, and the sum of triangle areas. Bounds include unused vertices; duplicate triangles contribute area until removed. |
| `watertight` | The indexed surface has closed manifold topology with no detected degenerate or duplicate faces. This property is separate from winding and geometric crossings. |
| `signed_volume`, `volume` | Per-object signed shell sum and its magnitude. `null` for open/non-manifold meshes, inconsistent winding, or detected crossings and zero-volume shells in full mode. Nested inward shells contribute negative volume. Assembly volume and area are sums of the object measurements. |
| `issues` | Per-object `code`, total `count`, and up to four approximate XYZ `locations`; face IDs or face pairs are included for selected findings. `disconnected_parts` counts edge-connected shells beyond the largest; they may be intentional. |
| `checks` | Full-mode coverage. Check `self_intersections.complete`, `exact_tests`, and `candidate_visits`; inspect `thin_walls.samples`, `eligible_faces`, and `capped`. Read the [generated limits](API_REFERENCE.md#scene-calls). |

Full inspection distinguishes normal contact along a shared mesh feature from faces that overlap or cross beyond it. Touching faces without shared indices can be reported. The spatial pass is approximate overall: floating-point tolerance, skipped degenerate/duplicate faces, and work caps limit coverage. It tests each mesh separately, so contacts between scene objects are not tested. Locations for crossing pairs are the centers of their overlapping bounds.

Planar open shells and effectively zero-volume closed shells are flagged as `zero_thickness`. Curved open surfaces still report boundary edges and have no measured wall thickness. For consistently wound closed shells, the wall test samples triangle centroids and looks inward for the first opposing hit close enough to flag. It can miss unsampled thin spots and cannot certify minimum thickness. Reported `minimum` is the smallest detected distance, in scene units.

## What `repair` changes

`session.repair("body")` reports `before` and `after` vertex/face counts, welds, unused vertices removed, duplicate/degenerate faces removed, original faces flipped, holes filled and cap triangles added, and tiny detached parts/faces removed. The operation moves no retained vertex: it uses the earliest referenced representative for each weld. A cleaned object remains a separate object; repair does not join an assembly or repair a boolean intersection.

Repair uses conservative size limits for holes and tiny floating parts. It preserves planar sheets, rejects uncertain hole caps, and leaves nested or overlapping inward shells unchanged because they may be cavities. It refuses a cleanup that would discard all triangles from a nonempty input. If nothing changes, the dedicated call leaves the cursor and redo branch untouched.

See the [damaged housing workflow](WORKFLOWS.md#inspect-and-repair-a-damaged-housing) for exact changes and expected measurements. To diagnose an existing in-memory `Mesh` from trusted Python, use `mini3d.validate.inspect_mesh` or `mini3d.repair.repair_mesh`; the guarded agent-facing entry point is `Session`.
