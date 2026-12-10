# Architecture

## M1 data path

`registry constraints → primitive → Mesh → transform / measurement → encoder → bytes`

| Module | Responsibility |
| --- | --- |
| `mini3d/core/mesh.py` | Owned, immutable little-endian float32 vertices and uint32 triangles, both shaped `(N, 3)`. Empty buffers are valid. Out-of-range indices and nonfinite coordinates are rejected at construction. |
| `mini3d/core/primitives.py` | Sample centered primitives directly as indexed triangles. Rings wrap by index; there are no duplicate seam or pole vertices. Caps share their rim with the side wall. |
| `mini3d/core/transforms.py` | Apply scale, fixed-axis X/Y/Z rotations, then translation in float64. Reverse winding for an odd number of negative scale factors. |
| `mini3d/registry.py` | JSON parameter shapes, limits, defaults, examples and error hints. Python geometry calls the same field checks. |
| `mini3d/export/` | Encode one mesh to bytes or stream selected scene meshes to a supplied file object. GLB uses a column-major node matrix for Y-up metres. |
| `mini3d/render/png.py` | Pack 8-bit rows, zero PNG filter, zlib stream and CRCs. |
| `mini3d/reference.py` | Generate the API and troubleshooting references and look up bundled help topics. |

## Precision and memory

The storage cost is `12 * (vertex_count + face_count)` bytes before array headers. Measurements gather at most 32,768 triangles at once. Signed volume uses a local reference vertex, float64 differences and triple products, avoiding cancellation on small objects far from the origin. Open meshes do not have a well-defined enclosed volume. Do not infer topology from volume.

No welding epsilon is needed to generate primitive seams. Float32 precision depends on the magnitude of coordinates; keep fine geometry near the origin. Primitive construction and transforms reject newly collapsed triangles after storage conversion. Translation also checks for loss of an entire coordinate span: even a flat tetrahedron can have four nonzero-area faces. Raw `Mesh` accepts damaged triangles so later inspection and repair can examine them.

Higher tessellation improves analytic accuracy at the cost of memory. Tessellation bounds are checked before allocating grids. The package, registry and encoder imports defer NumPy until geometry is used.

## M2 scene transaction

1. `scene/session.py` serializes changes under a per-session lock. `registry.prepare_operation` validates JSON fields and supplies defaults. The session stages name tables, group membership and canonical JSON log entries separately from the published state.
2. `scene/plan.py` identifies mesh results by SHA-256 of the kernel name, normalized parameters and source recipe key. It knows exact primitive buffer dimensions. Instances share a mesh; transforms produce new geometry. Group transforms use the member meshes in scene coordinates.
3. `scene/runner.py` preflights live inputs, scratch and result buffers. One isolated Python worker executes the batch's uncached kernels. It releases intermediates after their last consumer. A fixed interpreter/script, JSON header and typed binary arrays cross the boundary; no pickle, user-supplied paths, commands or code. `limits.py` sets the worker memory ceiling. The host enforces the wall-clock deadline.
4. Packed edge keys and face checks supply cheap counts for each new mesh. Instances reuse the counts. After basic validation the session publishes the immutable scene, operation cursor, log and LRU together. On failure the staging data is discarded.
5. `history/log.py` stores operation bytes and a cursor. The LRU holds only selected materialized meshes. Seeking replays name/dependency changes and builds missing live geometry; already validated, unreachable intermediates can be skipped. An explicit rebuild executes the active prefix afresh.

## M3 validation and repair

- `validate/topology.py` groups faces by edge connectivity and checks incident face fans for pinched vertices. Volume uses float64 triple products relative to a vertex on each shell. Report findings include up to four representative positions in scene coordinates.
- `validate/spatial.py` bins triangle AABBs in a uniform grid. Candidate pairs have a deterministic owning cell so each is tested once. Separating axes or the shared-feature intersection test distinguish actual crossings from normal vertex/edge contacts. Short inward rays sample nearby opposing walls. Capped checks disclose coverage.
- `repair/mesh.py` welds with a neighbor-cell search, removes invalid faces, propagates winding parity, and orients isolated inward shells. `repair/holes.py` ear-clips eligible planar loops on existing vertices. Bbox overlap blocks destructive assumptions about enclosed shells.
- Inspection streams one unique mesh at a time through the existing worker. Repair is a replayable kernel with upper bounds on vertices and faces; the host validates the actual dimensions before publishing. Inline indexed data is a bounded JSON operation, not a mesh snapshot per step.

## M4 rendering

- `render/frame.py` builds a square PNG from the selected immutable source meshes in the guarded worker. It reuses inspection metrics, adds a smaller capped crossing pass for highlights, and transfers PNG bytes back for base64 encoding.
- `render/geometry.py` allocates a global preview budget across meshes. Vertex clustering averages nearby geometry and drops collapsed or duplicate triangles. Source bounds still frame the camera. ROI and section half-spaces clip convex polygons before projection.
- `render/camera.py` defines the Z-up orthographic views and perspective camera. `render/raster.py` enumerates samples inside screen-space bounding boxes in fixed batches. One packed 64-bit z-buffer uses float32 depth and a stable triangle tie-break. Perspective depth is reciprocal eye distance until composition. Small viewports, including the default contact sheet, use a 2 × 2 subpixel grid.
- `render/overlay.py` draws labels, the positive-axis triad and red problem samples. Wireframe and amber cut lines use only visible triangle edge distances. The rasterizer uses neither windowing nor graphics libraries.

## M5 entry points

- `server.py` reads one bounded UTF-8 JSON-RPC frame per line, negotiates an MCP version, and dispatches only the eight names in `TOOL_REGISTRY`. Scene reports are text content; PNGs are MCP image content. `cli.py` uses the same `Session` for offline operations and for stdio.
- `workspace.py` restricts file operations to validated relative paths. POSIX reads use directory descriptors and no-follow opens; Windows opens and verifies directory handles and rejects reparse points. Output is staged in the destination directory and atomically replaced only when complete.
- Exports are validated and streamed by the worker; the host copies bounded chunks rather than loading the encoded mesh into RAM. GLB instances share an encoded mesh when they share its immutable buffer. OBJ and PLY rebase indices across parts.

## M6 solid editing

- `core/bsp.py` builds and traverses deterministic binary space partitions without Python recursion. Coplanar polygons are kept or clipped by their orientation; splits have a bounding-box-relative plane tolerance and work caps.
- `core/boolean.py` checks oriented closed inputs, welds built-in fragments, and inserts hanging vertices along shared edges before triangulation. It checks the topology and signed volume after conversion to float32. `manifold3d`, when installed, is discovered from Python package metadata and loaded by the worker on demand.
- `scene/plan.py` now tracks either one or two source recipes for a job. Known counts and conservative output bounds feed the memory estimate; the worker verifies realized dimensions before publishing. Concrete Boolean backends are part of the saved recipe.
- `core/patterns.py` shares the existing double-precision affine transform path. Copies preserve float32/uint32 storage and stay separate indexed shells.

## M7 profiles and chamfers

- `core/profile.py` validates normalized loop boundaries and clearances, fixes winding, and triangulates caps by bridging inner loops and clipping ears. Area and edge incidence checks catch caps that would leave a seam or fill a hole.
- `core/profile_solids.py` generates indexed wall strips and end caps from stations. Revolves share the seam and axis vertices; sweeps parallel-transport frames and distribute any closed-loop frame mismatch.
- `core/bevel.py` merges coplanar faces of convex input, clips them with edge-bisector planes, and reuses the Boolean seam and mesh validation path. Width is tested against every original supporting plane.
- The scene keeps immutable named profiles beside its meshes and groups. Mesh jobs capture resolved sketch data, use capped station counts for memory preflight, and retain their source recipe in the history log.

## M8 mesh modifiers

- `core/modifiers.py` uses the edge incidences and vertex-fan checks from inspection. Loop updates old vertices with valence-dependent weights and adds one new vertex per edge. Its rim stencil uses only boundary neighbors. Smoothing computes simultaneous neighbor displacements; Taubin pairs the positive pass with `mu = -strength / (1 - 0.1 * strength)`.
- `core/simplify.py` accumulates area-weighted plane quadrics in normalized per-shell coordinates. It ranks edges by quadric error, length, then index. A nearby, well-conditioned optimum is used for interior edges; otherwise it minimizes along the edge. Independent contractions are checked in batches for the link condition, duplicate faces, collapse, and orientation after float32 rounding.
- The planner reserves subdivision growth before execution. Simplifier estimates depend on input size even for a tiny requested output. Edits use the existing atomic worker, cache and replay path.

## M9 signed fields

- `sdf/field.py` stores immutable signed-field nodes. Smooth min/max and inverse coordinate warps evaluate with NumPy; hash-based noise has no mutable generator state. Node, depth, and expanded sampling-work caps bound evaluation.
- `sdf/meshing.py` samples independent float64 lattice bricks. An active cell gets a dual vertex at the mean of its edge crossings. `sdf/cells.py` uses local contour loops and a shared-face bilinear decider to split checkerboard cases. Integer IDs join the brick rims and order the result deterministically before converting to float32 vertices and uint32 triangles.
- The planner captures source expressions by content key and reserves brick scratch and output buffers before spawning the worker. The mesher checks finite coordinates and manifold topology; an explicitly clipped result may have boundary edges.

See [session contracts](SESSION.md), the [SDF guide](SDF.md), and the [M9 baseline](M9_BASELINE.md).

## M10 materials and interchange

- `material.py` stores immutable factors per object name. The planner keeps them separate from shape keys, so appearance edits reuse the same geometry buffers. Preview shading uses base color. GLB shares position and index accessors across material variants of the same mesh.
- `workspace.py` captures one bounded regular file through a verified handle. The import worker receives only those bytes and the selected format, unit conversion, and optional GLB node or primitive. `importers/` bounds format records before building immutable arrays and bakes GLB hierarchy, axis conversion, and reflected winding.
- A successful import enters the log as a portable packed snapshot. The normal edit worker validates its mesh, and publication commits it along with any later operations in the batch. Rebuild and replay can skip the file decoder and run without the input path.
