# CLI and MCP

Install `python -m pip install .`, then use `mini3d` or `python -m mini3d`. Commands use the current directory as the workspace unless you pass `--workspace DIR` after the subcommand.

| Command | Example | Output |
| --- | --- | --- |
| `serve` | `mini3d serve --workspace ./models` | A persistent scene over stdio MCP. Launch it from a client. |
| `run` | `mini3d run ops.json` | Apply a UTF-8 JSON operation array and print its result. |
| `render` | `mini3d render ops.json -o front.png --views front --wireframe` | Workspace PNG plus JSON report. Default output: `preview.png`. |
| `inspect` | `mini3d inspect ops.json --target body --level full` | Source measurements and findings as JSON. |
| `export` | `mini3d export ops.json part.stl --format stl --target body` | Validate and publish the selected geometry. |
| `docs` | `mini3d docs op:create_box` | Markdown from the same source as MCP help. |
| `benchmark` | `mini3d benchmark --scenario normal` | Installed bytes, resident memory, and measured build/render/inspect times. |
| `selftest` | `mini3d selftest` | Build, render, inspect, repair, render again, and parse the resulting GLB header. |

Offline commands replay `ops.json` each time. Append a registered `repair` operation to keep a cleanup in the recipe, or use the `repair` tool interactively over MCP. Pass `--units cm` if the numbers are in centimetres. `mini3d render --help` lists options, including `--focus NAME`, a JSON `--region` box, and a JSON `--section` plane. Modeling commands return exit status 1 with a JSON error report on failure.

Exports: `glb` (default), `obj`, `stl` (binary), `stl_ascii`, `ply`. Specify `--format` explicitly for formats other than GLB. A named object or group restricts the selection; otherwise all meshes with triangles are included. GLB writes named nodes and material factors in Y-up metres. Other formats keep scene coordinates. Open or inconsistent geometry is reported; export validation is a topology check, so use full inspection for spatial checks.

To load a mesh, include an `import_mesh` operation in `ops.json`, with a `path` relative to the workspace. `mini3d docs interchange` describes source units, supported geometry and GLB node selection.

## Workspace and limits

Use relative input and output paths with existing parent directories. Traversal, absolute paths, links, device names and special files are rejected. Successful writes replace a regular destination atomically. The workspace root is selected by the host and should be an existing directory under its control.

Host flags: `--memory-budget-bytes` (default `1000000000`), `--timeout-seconds` (default `30`), and `--preview-face-cap` (default `150000`). Geometry runs in a bounded worker. Local reads and writes check the deadline between stages or chunks. JSON document size is limited to 8 MiB and may be refused earlier by the memory guard.

## Stdio

Use the [README configuration](../README.md#connect-an-mcp-client) to launch the server. On the wire, send UTF-8 JSON-RPC 2.0, one message per line. Send `initialize` with `protocolVersion`, `capabilities` and `clientInfo`, read the reply, send `notifications/initialized`, then call `tools/list` or `tools/call`. The server also answers `ping`. Close stdin to end the session. There is no HTTP transport.

The server negotiates revisions `2025-11-25`, `2025-06-18`, `2025-03-26`, and `2024-11-05`. Only the older revisions accept legacy JSON-RPC batch arrays. Modeling batches belong inside `apply_ops`, which commits its operation list atomically.

Each `tools/call` result starts with a `text` content item containing the JSON report. A render attaches an `image` item with `mimeType: "image/png"`; help attaches Markdown as a text item. Tool failures set `isError` and preserve the report shape. Protocol errors use JSON-RPC's `error` response. Stdout is reserved for protocol messages.
