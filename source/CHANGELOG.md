# Changelog

## 0.11.0 — M11: final workflow gallery

- Added runnable coffee mug, tapered-leg chair, and twelve-tooth gear recipes. The gallery benchmark saves these three models and the SDF creature as JSON operation files, rendered contact sheets, and GLB meshes.
- Verified the finished gallery with full inspection, numeric and visual regression checks, and an independent GLB reader. Recorded installation size, idle memory, and standard and maximum workload measurements.

## 0.10.0 — M10: materials and mesh interchange

- Added reversible per-object base color, metallic, and roughness edits. Solid previews show base color; GLB preserves all three opaque material factors while sharing geometry buffers across material variants.
- Added guarded triangle imports for OBJ, binary and ASCII STL, ASCII and binary PLY, and static GLB. GLB imports bake the selected node hierarchy and convert Y-up metres to scene units.
- Captured imports in the operation log for undo, rebuild, and replay after the source file changes. Added the colored console workflow and installed import measurements.

## 0.9.0 — M9: signed fields and brick meshing

- Added reusable SDF primitives, smooth union/subtraction/intersection, axis twist and bend, periodic repeat, and deterministic noise displacement.
- Added chunked surface nets, checkerboard face resolution, exact integer-ID stitching, and preflight work and memory estimates. Closed meshing rejects boundary clips; explicitly open meshes are supported.
- Added the organic creature recipe, two-resolution and large-grid measurements, and scene, history, rendering, and export coverage. No dependency changes.

## 0.8.0 — M8: mesh modifiers

- Added shared-edge Loop subdivision with its boundary stencil, a four-level cap, growth warnings, and preflight reservations.
- Added Laplacian and Taubin smoothing and quadric-error edge-collapse simplification for oriented manifold triangle meshes. Open rims are pinned by default. An unsafe or unreachable reduction leaves the scene and history intact.
- Added a rendered grooved collar workflow, analytic stencil and topology tests, and installed-runtime modifier measurements. No dependency changes.

## 0.7.0 — M7: profile modeling

- Named immutable polygon profiles with holes; area and bounds inspection, namespace edits, and replay through the existing session.
- Added hole-preserving extrude, full or partial revolve, correspondence-based loft, and open or periodic parallel-transport sweep. Geometry is budgeted before worker execution.
- Added straight convex-shell bevels with checked width and coplanar face handling. Added vase and mount recipes, rendered fixtures, and analytic geometry checks.

## 0.6.0 — M6: booleans, reflection, and arrays

- Added union, subtraction, and intersection with a bounded BSP solver, coplanar clipping, conforming seam repair, and watertight result checks. Optional manifold3d is used automatically when installed, and history records the resolved solver.
- Added offset-plane reflection with corrected winding and linear, polar, or grid arrays of object or group members. Both use the existing guarded transaction and history.
- Added analytic and seeded CSG tests, installed-backend comparisons, and rendered bracket and polar-pattern workflows.

## 0.5.0 — M5: MCP, CLI and built-in help

- Installed `mini3d` and `python -m mini3d` entry points. The dependency-free stdio MCP server exposes eight registry-backed tools, including image content for renders and bundled documentation through help.
- CLI replays JSON operation files for run, render, inspect and export; also includes docs, benchmark and an installed end-to-end self-test.
- Guarded, atomic workspace publication. Export validates the selected meshes and streams named GLB scenes, OBJ, binary/ASCII STL or binary PLY. Added [CLI and protocol tests](docs/CLI.md) and a reproducible MCP build → render → inspect → repair → export demo.

## 0.4.0 — M4: software renderer

- Guarded `Session.render` returns a single PNG and source-mesh measurements. The default contact sheet has labeled front, right, top and perspective views with positive XYZ axes.
- NumPy z-buffer with flat Lambert shading, visible wire overlay, clip-plane sections, named and regional focus, world normals, depth, and red issue markers. PNG encoding and labels need no image or font libraries.
- Deterministic preview simplification with a configurable face cap. Reports disclose the preview, clipped triangle count and capped diagnostic coverage. Added visual regression fixtures and [render measurements](docs/M4_BASELINE.md).

## 0.3.0 — M3: inspection and repair

- `Session.inspect` measures selected objects or groups and locates surface defects. Full inspection adds bounded triangle-intersection searches and sampled wall thickness.
- `Session.repair` welds referenced vertices, cleans duplicate and degenerate triangles, corrects winding, closes small planar holes and removes tiny detached parts. The report itemizes changes; each successful edit is reversible.
- Added a small inline indexed mesh operation for JSON fixtures, richer post-batch checks, and an executable [housing inspection and repair workflow](docs/WORKFLOWS.md#inspect-and-repair-a-damaged-housing). Both new scene calls reuse the existing worker deadline and memory guard.

## 0.2.0 — M2: transactional scenes and history

- Registry-validated JSON batches for geometry, groups, rename, duplicate and delete; immutable scene snapshots and a common success/error report. Each published batch reports measured basic edge issues.
- Operation-only undo, redo, goto, replay and fresh rebuild. Bounded mesh LRU; duplicates share buffers until transformed. Failed edits preserve the redo branch.
- Memory preflight, native allocation limits and a killable worker deadline. Windows sessions supervise the actual interpreter to clean up worker resources on timeout.
- [Session guide](docs/SESSION.md), executable assembly workflow, [resource measurements](docs/M2_BASELINE.md), and unchanged dependencies.

## 0.1.0 — M1: mesh and file formats

- Immutable indexed triangles, area, signed volume, and bounds; six centered mesh primitives and scale/rotate/translate with reflection-safe winding.
- Deterministic single-mesh OBJ, binary/ASCII STL, binary PLY, glTF 2.0 GLB, and grayscale/RGB/RGBA PNG encoders.
- Registry-backed parameter constraints, generated reference and troubleshooting entries, executable contract examples, diagnostic geometry image, and reproducible baseline benchmark.
- Dependency-free wheel/sdist backend. One runtime dependency; optional extras are isolated in package metadata.
- [Measured baseline](docs/M1_BASELINE.md): 54.7 MB installed with NumPy on Windows x64; 54.04 MB peak for the 262,144-triangle workload.
