# M7 profile measurements

Measured on Windows 11 x64, Intel Core i5-8350U, CPython 3.13.15, and NumPy 2.3.5, with no optional extra. Installed footprint was **55.65 MB** including NumPy. Idle RSS was **21.18 MB**; median `Session` import and initialization was **358.28 ms** across five fresh interpreters. NumPy was unloaded at idle.

| Workflow | Triangles | Build | Full inspect | 512 px render | Host + worker peak upper bound |
| --- | ---: | ---: | ---: | ---: | ---: |
| Revolved vase | 2,880 | 2.55 s | 1.32 s | 2.09 s | 83.24 MB |
| Plate, lofted post and swept arm | 140 | 0.63 s | 0.81 s | 1.46 s | 82.08 MB |

The vase was first and included a cold NumPy load; the mount followed in the same host process. Both full inspections completed their crossing search and reported no findings on the individual meshes. The vase measured **4,246.49436049 mm³** against **4,246.49437465 mm³** analytically. The extruded plate measured exactly **1,704 mm³**. A separate seeded check extruded 48 profiles with up to 13 holes and recovered watertight topology and the expected area-times-height volume for each.

## Reproduce

Run `python benchmarks/m7.py` in a runtime-only install. The probe runs the published revolved vase and mounting plate workflows through `Session`, inspects each mesh in full mode and renders a 512 px view. Build time includes scene planning, worker setup and all geometry in the batch.

The vase reference integrates the radial first moment of the input polygon, then multiplies by `segments * sin(2π/segments)` for the polygonal angular wedges. The plate reference subtracts the area of both holes before multiplying by the extrusion depth. Memory sums host and worker peaks as an upper bound.
