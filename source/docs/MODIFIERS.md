# Mesh modifiers

Use a modifier on a named mesh or a group. `duplicate` a mesh first to keep a comparison object, or use `history("goto", step)` to inspect an earlier version. A modifier changes exportable geometry; the renderer's preview cap only affects the picture.

| Operation | When to use it | What to check |
| --- | --- | --- |
| `subdivide` | Round a coarse control mesh with Loop subdivision. Each triangle becomes four and each shared edge gets one new vertex. | Start with one level. Two levels multiply faces by 16; four multiply them by 256. Corners and open rims move, so remeasure dimensions. |
| `smooth` | Relax positions without changing triangle indices. `laplacian` averages neighbors; `taubin` adds a compensating negative pass. | Start with one or two iterations. Laplacian smoothing shrinks a solid. Taubin usually shrinks it less, but does not lock volume or bounds. |
| `simplify` | Reduce export triangles using `target_faces` for a budget or `ratio` for a fraction of the current mesh. | Compare silhouette, dimensions, and volume before and after. Fewer triangles can change curvature and small details. |

**Open borders:** smoothing and simplification pin original boundary positions by default. With `preserve_boundary=false`, smoothing uses the two rim neighbors at each boundary vertex, and simplification may collapse edges along a rim. These operations do not weld separate shells or fill holes. Loop subdivision uses its standard boundary weights and splits every boundary edge.

**Face budgets:** the simplification target applies to each group member separately. With neither target option, it keeps at most half the faces, rounding the budget up. A closed mesh loses two faces per contraction, so an odd target can yield the next smaller even count. An unreachable target returns an error and keeps the scene and redo history. Try a higher target or unlock the rim on an open sheet.

**Validity:** use consistently wound manifold triangles, including open surfaces with a well-defined rim. The modifiers check local geometry and the sign of each closed component's volume. They do not certify clearance between distant surfaces. Use `inspect(level="full")` on folded or thin parts and read the coverage report. `help("op:subdivide")`, `help("op:smooth")`, and `help("op:simplify")` list the argument and work limits.

See the [grooved collar workflow](WORKFLOWS.md#refine-a-grooved-collar-and-reduce-its-export-size) for executable JSON.
