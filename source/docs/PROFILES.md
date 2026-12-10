# Profile modeling

Create a named sketch with `create_polygon_profile`. Its `points` trace a closed boundary, and `holes` lists any inner loops. Repeat the first point at the end if convenient. Winding is normalized without changing the first point. Loops must be simple and have clearance; nested or touching holes are rejected.

Profiles are reusable scene items. `inspect(target="outline")` reports their area, bounds and hole count. Rename, duplicate and delete work on sketches. To render or export, create a mesh from the profile. The created mesh has its own name and remains available if the sketch is later deleted.

| Operation | Placement and caps |
| --- | --- |
| `extrude_profile` | Use XY coordinates at `Z = 0`; signed `height` moves the second section along Z. Both caps retain holes. |
| `revolve_profile` | Treat the same two coordinates as `[radius, height]` and turn around Z. Radius must be nonnegative. Full turns share the seam and axis vertices. Partial turns have two caps. |
| `loft` | List named sections at strictly increasing Z values. Sections must have the same loop and vertex counts. Align starts and corresponding corners; the tool does not guess correspondence. |
| `sweep` | Carry the XY section along a polyline. `up` hints at the initial +Y direction. Open paths are capped. Use `closed=true` for a periodic path with at least three distinct stations; a repeated closing point is optional. |
| `bevel` | Give a convex, closed mesh a straight chamfer. `width` is the setback along each adjoining face. Flat triangulation diagonals are ignored. Oversized widths that collapse a supporting face are rejected. |

`loft` and `sweep` join discrete stations with triangles. Tight bends, bad correspondence, or a thick section can create self-intersections; inspect the resulting mesh at full level before use. For bevels on an assembly, chamfer convex parts before joining them. Use `help(topic="op:<name>")` for exact fields and limits.

Try the [revolved vase](WORKFLOWS.md#revolve-a-hollow-vase) and the [mounting plate](WORKFLOWS.md#extrude-a-mounting-plate-and-loft-a-chamfered-post).
