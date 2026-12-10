# SDF modeling

A signed-distance field is negative inside, positive outside, and zero on the modeled surface. `sdf_create` makes a named sphere, box, capsule, torus, cylinder, or plane. A field can be reused in other expressions. Run `sdf_to_mesh` before rendering or exporting it; inspect the resulting mesh, not just the expression.

| What you want | Options |
| --- | --- |
| Organic joins or cutouts | `sdf_combine` with `mode` and `k`. `k=0` uses min/max; positive `k` blends the join. The target is updated and the other operand is retained. |
| Twist along a part | `sdf_domain`, `mode="twist"`; `amount` is degrees per scene unit along Z. |
| Curve a straight part | `mode="bend"`; `amount` is degrees per unit along X, bending into the XY plane around the origin. The bounded source must fit within one arc and avoid the bend center. |
| Repeat a pattern | `mode="repeat"`; use a positive `period` along each repeated axis. The source must fit within the centered repeat cell with clearance. Explicit meshing bounds select the copies. |
| Add subtle surface variation | `mode="noise_displace"`; `amount` is the scene-unit amplitude, `frequency` the cells per unit, and `seed` controls the deterministic pattern. |

Capsule `start` and `end` are relative to `center`. Cylinder and torus axes are Z. Plane `offset` is measured along its normalized `normal` relative to `center`. Blended and warped fields model shape but are not exact Euclidean distances everywhere.

## Choose a grid

- Start with `resolution=64`, or use `[nx, ny, nz]` for an elongated model. These are cell counts. Each brick uses at most `chunk_size` cells per axis and samples one extra lattice plane per axis. The default is 24. Chunk size trades RAM for repeated samples; it does not change the mesh geometry.
- Bounded fields use an automatically padded window. For a plane, repeated field, or other unbounded expression, provide `bounds` with three-component `min` and `max`. If a surface touches the window, enlarge it, or use `allow_open=true` for a deliberately clipped mesh. Open results are uncapped and the dual rim can fall inside the outermost cell layer.
- The session estimates field-sample work, brick RAM, and output buffers before launching the worker. A refusal does not alter your scene. Lower resolution to reduce work, lower `chunk_size` to reduce brick scratch, or split a dense field into pieces. See `help("op:sdf_to_mesh")` for exact limits.
- A coarse grid can miss thin features. The extractor splits separate cell contours and uses the same decision on shared checkerboard faces. It still rejects degenerate or non-manifold results, for example at some tangencies. Adjust clearance, shift sampling bounds, or change resolution. Compare renders and read `inspect(level="full")` coverage before treating a mesh as checked.

Try the [organic creature workflow](WORKFLOWS.md#blend-an-organic-creature-with-sdfs). `inspect` on a field reports its bounds, expanded node count, and depth.
