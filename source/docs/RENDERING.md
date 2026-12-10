# Preview a scene

`session.render()` returns a 512 px **square** contact sheet. Top row: front, right. Bottom row: top, perspective. A single view uses the full image. All views auto-frame the source bounds; the three orthographic tiles share scale. Positive axes use orange X, green Y, and blue Z. `IN` points away from the camera; `OUT` points toward it.

| Argument | Example | What it does |
| --- | --- | --- |
| `views` | `views="top"` | Choose one view, or `contact_sheet` for all four. Front is from −Y, right from +X, top from +Z. |
| `mode` | `mode="normals"` | `solid` uses flat Lambert light; `normals` maps signed world X/Y/Z to RGB; `depth` maps near to white and far to dark gray. |
| `wireframe` | `wireframe=True` | Draw the visible triangle edges over the chosen mode. |
| `focus` | `focus="wheel"` | Isolate and frame a named object or group. A `{"min":[...],"max":[...]}` box clips the scene to a world-space region. |
| `section` | `section={"normal":[1,0,0],"offset":0}` | Keep the half with `dot(unit_normal, position) <= offset`. The cut rim is amber; there is no synthetic cap. |
| `size` | `size=768` | Square image side from 128 to 1024 px. |
| `highlight_issues` | `highlight_issues=False` | Turn off red markers and the render's capped intersection search. Basic source measurements still run. |

Decode `result["image"]["data"]` with `base64.b64decode` after checking `result["ok"]`. Its `mime_type` is `image/png`.

The text report gives source `bbox`, `volume`, `faces`, topological `watertight`, `issue_count`, and `preview_lod`. A named focus scopes those numbers to that selection; a region or section changes the picture only. `frame_bbox` identifies the bounds used by the camera. `preview_faces` counts retained triangles before clipping; `drawn_faces` counts triangles submitted after clipping. Coincident instances sharing an identical mesh are drawn once, while source measurements count each named object.

Red outlines or crosses mark sampled edges, faces, and locations from the source checks, including markers behind surfaces. They respect the active region and section. A capped search can miss crossings; see `intersection_search_complete` and use `inspect(level="full")` for deeper spatial and thickness checks. No scene geometry is changed by a render.

## Large models

The trusted host can set `Session(preview_face_cap=150_000)`. The engine builds a separate clustered preview when the selected geometry exceeds that cap. It may lower the cap to fit the memory budget, with a warning. For small details, focus on one part or a region. Use source inspection for geometry conclusions and export; preview simplification can lose very small features.

![Section of the wheel stand with the cut edges in amber](images/m4-section.png)

![Damaged housing with red source issue markers](images/m4-issues.png)
