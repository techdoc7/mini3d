# Import meshes and assign materials

Use `import_mesh` in `apply_ops` to load a workspace file under a new scene name. Use `set_material` to replace or clear the material on a mesh or on every member of a group. Both edits follow the same history as modeling operations.

```json
[
  {"op":"import_mesh","name":"housing","path":"parts/housing.stl","units":"cm"},
  {"op":"set_material","target":"housing","material":{"base_color":[0.12,0.38,0.72],"metallic":0.2,"roughness":0.45}}
]
```

`format` defaults to `auto` based on the file extension. The imported object uses scene units and Z-up coordinates. For unitless OBJ, STL, and PLY, omit `units` if their coordinates already use your scene units.

| Input | Supported geometry |
| --- | --- |
| OBJ | `v` and triangle `f` records, including relative indices and `v/vt/vn` syntax. Objects and groups in the file become one mesh. Texture, normal, and material records are ignored. |
| STL | Binary or ASCII triangles. The loader rebuilds shared indices at exactly equal positions after unit conversion and keeps facet winding. |
| PLY 1.0 | ASCII, binary little-endian, or binary big-endian. XYZ may appear in any order among scalar vertex properties. Faces need one `vertex_indices` or `vertex_index` list of three indices. |
| GLB 2.0 | One static triangle primitive from a mesh node in the active scene, with one embedded buffer. Float32 positions may be interleaved; indices may be unsigned 8-, 16-, or 32-bit, or omitted for consecutive triangles. Parent transforms and reflections are baked into the geometry. Y-up metres are converted to Z-up scene units. |

Triangulate polygons before import. GLB import requires an uncompressed mesh and does not evaluate animation, skins or morphs. It never fetches external resources. If a GLB contains several mesh nodes, specify `node` by name or by zero-based index. If the selected node has several mesh primitives, specify `primitive` by zero-based index as well. To import a GLB assembly, repeat `import_mesh` for each needed node or primitive and group the resulting names.

## Materials and output

`base_color` is linear RGB. Its three channels, `metallic`, and `roughness` are all in `[0,1]`. Omitted fields use white, `0`, and `0.5` respectively. Use `material: null` to clear the material and return to the preview palette. Solid previews display base color with diagnostic lighting. They use the same lighting regardless of metallic and roughness.

GLB stores the three factors as an opaque `pbrMetallicRoughness` material. GLB import reads those factors and ignores alpha, textures, and vertex colors. OBJ, STL, and PLY exports contain geometry only. `inspect` reports each object's material with its measurements.

A duplicate initially gets the source's material and shares its mesh. Recoloring either name is independent. Geometry edits keep the target's material, including Boolean results. See the [colored console workflow](WORKFLOWS.md#color-and-round-trip-a-control-console) for a multi-object GLB.

## Workspace and history

- Use a regular file under the workspace, with a relative path and no traversal or links. Each import accepts up to 24 MB of file bytes, up to 300,000 vertices or triangles, and 4.5 MB of combined packed mesh data. GLB JSON is limited to 1 MiB; the active node tree is limited to 4,096 nodes and 128 levels.
- File parsing and mesh validation run in guarded workers. The full call shares the session's memory and deadline limits. An invalid file, over-budget import, or later failed edit leaves the scene and redo tail intact.
- History replaces the path with packed float32 positions and uint32 indices, plus any imported material. Save the returned operation list with its scene units. Undo, redo, and replay use the captured bytes after the original has moved or changed. The encoded snapshot counts toward the 8 MB history budget.
