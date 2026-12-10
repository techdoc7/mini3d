Copyright (c) 2026 TECHDOC7
Licensed under the PolyForm Noncommercial License 1.0.0.
See the LICENSE file for details.



# mini3d

mini3d is a headless 3D modeling engine for agents. **Connect over stdio MCP or run the CLI.** Build solids from JSON sketches, primitives, booleans and signed fields, render a labeled contact sheet, inspect and repair meshes, and import or export GLB, OBJ, STL, and PLY triangle meshes.

## Install (Python 3.11+)

```sh
python -m venv .venv
# Activate: Windows PowerShell: .\.venv\Scripts\Activate.ps1
#           Linux/macOS:       . .venv/bin/activate
python -m pip install .
```

Runtime: NumPy 2.3.5 only. `python -m pip install ".[dev]"` adds pytest 9.0.2 and pytest's own dependencies. No compiler, graphics stack, or build dependency is needed when a NumPy wheel is available. Booleans have a built-in solver; `python -m pip install ".[fast]"` adds the optional manifold3d accelerator.

## Quick start

Save this as `ops.json` in your working directory:

```json
[
  {"op":"create_box","name":"block","size":[20,10,6]},
  {"op":"transform","target":"block","move":[0,0,3]}
]
```

```sh
mini3d run ops.json
mini3d render ops.json -o block.png
mini3d inspect ops.json --target block --level full
mini3d export ops.json block.glb
mini3d selftest
```

The block should measure 12 triangles, 1,200 mm³, and bounds `[-10, -5, 0]` to `[10, 5, 6]`. The CLI replays the JSON file for each invocation. The MCP session holds its scene and history until the client disconnects.

![Labeled front, right, top and perspective views of the wheel stand](docs/images/m4-contact-sheet.png)

The [wheel stand workflow](docs/WORKFLOWS.md#render-a-wheel-stand) builds this assembly in two JSON batches. See [render options](docs/RENDERING.md) for wireframe, sections, depth, normals and focus.

The [mechanical bracket workflow](docs/WORKFLOWS.md#mechanical-bracket-with-two-through-holes) unions the stock, subtracts both mirrored holes, and checks the resulting solid. See [Boolean and pattern limits](docs/BOOLEANS.md).

The [hollow vase workflow](docs/WORKFLOWS.md#revolve-a-hollow-vase) uses a reusable 2D section. See the [profile guide](docs/PROFILES.md) for holes, lofts, sweeps and chamfers.

The [grooved collar workflow](docs/WORKFLOWS.md#refine-a-grooved-collar-and-reduce-its-export-size) rounds a coarse mesh with Loop subdivision, smooths it, then simplifies it for export. See [modifier options](docs/MODIFIERS.md) for face growth, border behavior and target counts.

The [organic creature workflow](docs/WORKFLOWS.md#blend-an-organic-creature-with-sdfs) blends signed fields and meshes them in bricks. See the [SDF guide](docs/SDF.md) for domain operations, bounds, and resolution.

The [control console workflow](docs/WORKFLOWS.md#color-and-round-trip-a-control-console) assigns materials and round-trips a named GLB assembly. See the [interchange guide](docs/INTERCHANGE.md) for supported input geometry, units and material factors.

The [final recipe gallery](docs/WORKFLOWS.md#build-the-final-gallery) brings together a hollow coffee mug, a tapered-leg chair, a twelve-tooth gear, and the SDF creature. Each is available as a runnable JSON recipe with a contact sheet and measured geometry.

For an example with defects, [inspect and repair the damaged housing](docs/WORKFLOWS.md#inspect-and-repair-a-damaged-housing). `inspect` reports locations and check coverage; `repair` reports every kind of change it made and can be undone.

## Connect an MCP client

For a client that uses `mcpServers`, replace the workspace path with an existing writable directory:

```json
{
  "mcpServers": {
    "mini3d": {"command":"mini3d", "args":["serve", "--workspace", "/absolute/path/to/workspace"]}
  }
}
```

If the client cannot find the executable, set `command` to the full path to the venv's `bin/mini3d` or `Scripts/mini3d.exe`. The client launches `mini3d serve` as a subprocess. Ask `help(topic="workflow")` to get started, or run `mini3d docs workflow` from a terminal.

## Format and modeling limits

- Geometry is right-handed and Z-up. Sizes are full lengths, positions are float32, indices are uint32. Translation follows scaling and fixed-axis X/Y/Z rotations in degrees.
- OBJ, binary/ASCII STL, and binary PLY exports keep scene coordinates. GLB 2.0 preserves object names and opaque material factors, and converts Z-up scene units to Y-up metres at the node. `import_mesh` accepts a workspace file and stores a replayable copy of the imported geometry in history.
- A plane is intentionally open. A signed-volume calculation is meaningful for consistently wound, closed shells. Tessellated curved primitives approximate their analytic solids.
- Default budget: 1 GB and 30 seconds per scene call. Geometry runs in a disposable, memory-limited worker. Use workspace-relative file paths with existing parents. [CLI and stdio details](docs/CLI.md).
- One history step is one operation. `history("list")` returns the JSON log; `history("goto", 0)` restores an empty scene with its redo tail. See [session and guard details](docs/SESSION.md).

See the [operation and tool reference](docs/API_REFERENCE.md), [agent guide](docs/AGENT_GUIDE.md), and [development commands](docs/DEVELOPMENT.md). Python callers can use `mini3d.scene.Session` directly.

Measurements: [M1 geometry](docs/M1_BASELINE.md) · [M2 transactions](docs/M2_BASELINE.md) · [M3 validation](docs/M3_BASELINE.md) · [M4 rendering](docs/M4_BASELINE.md) · [M5 installed CLI](docs/M5_BASELINE.md) · [M6 booleans](docs/M6_BASELINE.md) · [M7 profiles](docs/M7_BASELINE.md) · [M8 modifiers](docs/M8_BASELINE.md) · [M9 SDFs](docs/M9_BASELINE.md) · [M10 interchange](docs/M10_BASELINE.md) · [M11 final gallery](docs/M11_BASELINE.md).
