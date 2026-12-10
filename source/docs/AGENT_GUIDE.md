# Using mini3d

Connect to the `mini3d` MCP server and ask `help(topic="ops")` for modeling operations. Use `help(topic="op:create_box")` for an exact schema and example, or `help(topic="tool:render")` for tool arguments. `help(topic="recipes")` serves runnable JSON workflows. The [quick start](../README.md#quick-start) also works from a terminal.

## Build → render → inspect → fix → export

1. Decide units and orientation once. A box size `[20, 10, 6]` means full X/Y/Z lengths. Its bottom starts at Z = −3. A move `[0, 0, 3]` puts it on the ground.
2. Name parts by purpose, such as `body` and `handle`. Batch one recognizable feature. Check `ok` before using `changed`: if `ops[i]` failed, fix that entry and resubmit the entire batch. Use mesh primitives for hard dimensions and SDF blends for organic junctions.
3. Compare the bounding box, volume and area to estimates with `inspect(target="body")`. Use `level="full"` for walls and intersections. `volume: null` means the report cannot infer an enclosed volume. A plane is open by design. Check whether a spatial search was capped before trusting a zero count.
4. Render after major features. Start with one 512 px contact sheet. Use a single view and `focus` for local detail, normals for winding, or `section` for interior surfaces. Red marks point to sampled findings; `preview_lod` means the screenshot uses fewer triangles than the source. Keep 512 px unless finer detail changes a decision.
5. Repair the named part, inspect it again and compare the report. Edit the source operations to resolve crossing surfaces or thin walls. Undo if an automatic repair changes intended geometry. Export with a relative workspace path, e.g. `export(path="body.glb", target="body")`. Review export warnings even when `ok` is true.

For cutouts and joins, call the `boolean` operation on closed solid operands. The cutter stays in the scene until you delete it. Use a deliberate overlap for a join and inspect the result before chaining more cuts. `help(topic="booleans")` explains backends, empty results, and pattern placement.

Use a 2D `create_polygon_profile` sketch for exact hole outlines and turned sections. Convert it with `extrude_profile`, `revolve_profile`, `loft` or `sweep`. Inspect tight bends and aligned loft joints after meshing. Use `help(topic="profiles")` for placement and cap rules.

For a rounded silhouette, start with `subdivide` at one level. Each level quadruples triangles. Use `smooth` to relax an existing surface; choose `taubin` to reduce shrinkage. Use `simplify` when the **exported** mesh needs fewer faces. Compare the volume and bounds after each edit. `help(topic="modifiers")` explains the tradeoffs.

For organic shapes, create named SDFs and blend them before meshing. Keep the field recipe, use a modest grid for the first render, and increase resolution only when a detail needs it. Planes and repeated fields need explicit bounds. `help(topic="sdf")` explains the signs, warps, and budget refusals.

Use `import_mesh` to bring in a workspace triangle mesh. Check its bounds against the source units before editing it. Use `set_material` for linear base color and PBR factors, and GLB to retain those factors on export. `help(topic="interchange")` lists supported input layouts and selection options.

For MCP tools, the first text item is a compact JSON report. A render attaches one PNG; `help` attaches Markdown in a second text item. One session has one scene. Use `history(action="list")` to save the operation list when you need to reproduce a job later.

## System prompt snippet for a tool-enabled agent

> Use mini3d through structured JSON only. Start with `help(topic="workflow")`, choose units, and name each part. Batch one meaningful feature in `apply_ops`, then `render` its contact sheet. Read bbox, volume, face count, watertightness and preview status before changing geometry. Use `inspect(level="full")` on the suspect part when needed. Fix the specific cause; rerender after the repair. Export only after checking the final report. Ask `help(topic="op:<name>")` for a schema rather than guessing parameters.
