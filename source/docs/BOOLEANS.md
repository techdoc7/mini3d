# Solid booleans and patterns

Use mesh booleans for hard surfaces, cutouts, and joins. Start with two closed, consistently wound meshes with positive enclosed volume. Use `inspect(target, level="full")` if a part may cross itself; the Boolean acceptance check verifies topology and winding.

| Operation | What happens |
| --- | --- |
| `boolean` with `target`, `other`, `mode` | `union` joins the solids, `subtract` removes the `other` volume, and `intersect` retains their shared volume. The target is updated and `other` remains available. |
| `mirror` with `target`, `normal`, `offset` | Reflect through `dot(unit_normal, point) = offset`; triangle winding is corrected. Duplicate the target first if you want both versions. |
| `array` with `target`, `pattern`, `count`, `step` | Repeat indexed shells without welding or unioning them. Group targets repeat each member about the same origin or pivot. |

See `help(topic="op:boolean")`, `op:mirror`, or `op:array` for exact fields. For a polar array, move the seed away from the axis, then specify `axis`, `center`, and `angle` as needed. A full turn omits the repeated endpoint; a partial sweep includes both endpoints. Grid counts are `[nx, ny, nz]`, with Z changing fastest in the copy order. Copies can overlap; this does not make their summed mesh volume a union volume.

## Backend choice and failure modes

- The default `backend="auto"` chooses the installed `manifold3d` extension if present, and otherwise uses the built-in backend. `python -m pip install ".[fast]"` installs the optional accelerator. `backend="builtin"` pins the portable solver; `backend="manifold3d"` requires the extra. Reports and history record the actual backend. For byte-for-byte replay, use the same backend and version.
- The built-in BSP classifies and clips faces in float64 relative to the operands' combined bounding box. A deterministic seam pass welds nearby vertices, splits long edges to match neighboring cuts, and triangulates with shared boundaries. It can subdivide flat faces substantially. Its input/output and work limits are in the [generated reference](API_REFERENCE.md#boolean).
- Empty intersections and complete subtractions produce an empty mesh, including contact without shared volume. Union of face-touching solids can succeed; an edge- or point-only join can fail when the result is not manifold. For a join, use a clear overlap. Repair an open or flipped operand before retrying.
- Small features near the scale-relative weld tolerance can be lost. Very complex cuts, almost coincident surfaces, and some degenerate contacts may fail rather than publish invalid geometry. Use lower tessellation or the optional accelerator. For many organic blends, smooth SDF combinations are planned for M9.

Start with the [through-hole bracket](WORKFLOWS.md#mechanical-bracket-with-two-through-holes) or the [polar pattern](WORKFLOWS.md#repeating-pattern-around-a-pivot).
