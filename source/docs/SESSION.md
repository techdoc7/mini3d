# Scene sessions

Create one `mini3d.scene.Session` per modeling job. Its initial scene is empty, in mm. `new_scene(units)` clears the log, groups and cache. Units may be `mm`, `cm`, `m` or `in`; geometry stays in those units throughout the session.

| Call | Result |
| --- | --- |
| `apply_ops(ops)` | Apply 1–256 decoded JSON operations in order. The entire batch succeeds or none of it does. |
| `render(...)` | Return one labeled PNG and a compact report of source geometry. See [render options](RENDERING.md). |
| `inspect(target=None, level="summary")` | Read measurements and located findings for an object, group or the whole scene. `full` adds capped spatial tests. |
| `repair(target, strategy="auto")` | Repair a named object or group in one undoable operation. Unchanged geometry leaves history untouched. |
| `export(path="part.glb", format="glb", target=None)` | Validate selected objects and atomically publish a file inside the workspace. |
| `help(topic=None)` | Read the bundled guides and generated operation or tool schemas. |
| `history("list")` | `units`, current `step`, `total`, JSON `ops` including the redo tail, and cache size. Returned data is independent of the log. |
| `history("undo")` / `history("redo")` | Move one operation, even inside a previously submitted batch. |
| `history("goto", n)` | Restore the prefix of length `n` (0 through `total`). Only a successful new edit drops the redo tail. |
| `replay(ops, units="mm")` | Atomically replace the session by executing a saved operation list from an empty scene. |
| `rebuild()` | Regenerate the active prefix without cache hits, preserving cursor and redo tail. |

To reproduce a saved session, call `other.replay(log["ops"], units=log["units"])`, check `ok`, then `other.history("goto", log["step"])`. One session retains at most 4,096 operations and 8 MB of canonical JSON.

`import_mesh` captures the imported geometry and its material in the log. The saved list uses those bytes instead of reopening the original mesh file. Captured data is stored in the session's coordinate system; replay with the saved units.

## Reading a result

Every call returns `ok`, `changed`, `warnings`, `errors`, `summary` and `next_hint`. `changed` is the sorted list of names whose final geometry, material, name or membership changed. No changes are published on an error. `ops[2]` means the **third** operation. Warnings do not roll back a batch. A construction or history navigation report also includes the cursor and `worker_peak_bytes` (zero if no worker runs).

The basic check reports boundary and over-subscribed edges, same-direction edges, indexed duplicate faces, degenerate faces and empty meshes, with up to eight named warnings. An intentionally open plane has four boundary edges. Use [inspection](VALIDATION.md) for measurements, shell connectivity, winding and spatial checks.

## Names and groups

Object and group names share one namespace. A group is an ordered list of 1–256 distinct existing object names. Calling `group` again replaces its membership. Objects may belong to several groups. A transform on a group uses the scene origin as pivot for every member. `duplicate` creates an ungrouped mesh object sharing immutable geometry until edited. Renaming updates references. Deleting a group keeps its objects; deleting its last member removes an empty group.

Named 2D profiles use the same namespace. They support inspection, duplication, renaming and deletion. A profile is not a group member; create a mesh from it when you need transforms, a render, or an export. Both profiles and meshes follow history.

Named signed fields use the same namespace and history. `inspect` reports their finite bounds if known, node count and depth. Convert them with `sdf_to_mesh` before rendering or exporting. The field and the resulting mesh have independent names.

`session.scene` is an immutable snapshot. `scene.objects["body"].mesh` returns a mesh; `scene.groups["assembly"]` is a tuple of names, and `scene.profiles["outline"]` is the sketch. Long-lived snapshots held by the host keep their buffers alive.

## Budgets and workspace

Set trusted host options on `Session(workspace=".", memory_budget_bytes=1_000_000_000, timeout_seconds=30, cache_entries=8, cache_bytes=32_000_000)`. The workspace must be an existing writable directory. Operation files, mesh imports, PNGs, and exports use relative paths inside it. JSON modeling operations cannot override host limits. Workers exchange bounded binary arrays and JSON records through private temporary files beneath the workspace.

- The deadline includes lock wait, planning, cold worker startup, geometry and publication. A timed-out geometry worker is killed and reaped. Calls to a session are serialized; readers can retain its last complete snapshot.
- The byte estimate includes host RSS, retained buffers, live dependencies and temporary arrays. The worker gets the remaining budget after host headroom: a Windows Job Object process-commit limit or a POSIX `RLIMIT_AS` address-space limit. These limits can reject work conservatively. The host Python interpreter is shared, so unrelated allocations by host code are outside the session's control.
- The LRU is limited by **both** entry count and raw mesh bytes (at most one eighth of the configured budget). Zero disables it. Eviction changes the cost of restoring a step, not its contents.
- Batch related geometry edits to share worker startup. File imports run a guarded decoder for each input and share the batch's deadline. On refusal, lower `segments`, `rings` or `sides`, split the feature, or have the host increase its limit. Rendering can lower its preview face budget and reports when it does; stored geometry is unchanged.
