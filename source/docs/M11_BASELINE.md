# M11 installed workflow measurements

Measured with a runtime-only mini3d 0.11.0 install on Windows 11 x64, Intel Core i5-8350U, CPython 3.13.15, and NumPy 2.3.5. Median session import and initialization was **143.52 ms** across five fresh interpreters. NumPy was unloaded at idle.

| Resource | Result | Target |
| --- | ---: | ---: |
| Installed mini3d and NumPy | 56.1 MB | ≤60 MB |
| Idle session RSS | 24.22 MB | ≤80 MB |
| Normal CLI workload, host + worker peak upper bound | 122.49 MB | ≤300 MB |
| Maximum CLI workload, host + worker peak upper bound | 204.20 MB | ≤1,000 MB |

| Recipe | Meshes | Triangles | Build | Inspect | Render | Export | Peak upper bound |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Coffee mug | 1 | 7,018 | 2.21 s | 1.18 s | 1.52 s | 0.40 s | 87.69 MB |
| Chair | 9 | 252 | 0.45 s | 0.50 s | 0.68 s | 0.38 s | 83.03 MB |
| Twelve-tooth gear | 1 | 264 | 0.38 s | 0.46 s | 0.82 s | 0.38 s | 83.08 MB |
| SDF creature | 1 | 13,124 | 0.73 s | 1.22 s | 1.03 s | 0.41 s | 90.44 MB |

Each exported mesh had one closed shell. Full inspection reported zero findings and completed its within-mesh intersection search in all four recipes. The GLBs were 127,116, 9,500, 5,592, and 237,000 bytes, respectively. An independent reader checked their world-space bounds, winding, and volume. The chair volume is the sum of its nine parts; it includes overlap at joints.

The normal benchmark rendered all **98,304** source triangles in **1.73 s**. The maximum workload rendered **148,932** preview triangles in **3.11 s**; its stored geometry had **262,144** triangles. Both runs use summary inspection, and their preview intersection searches reached the work cap.

## Reproduce

Run `<installed-python> -I <checkout>/benchmarks/m11.py --output <gallery-directory>` from outside the checkout. The script reads the operation arrays from bundled help, builds each model in a fresh session, runs full inspection, renders the four-view contact sheet, and exports a named GLB. Each gallery entry includes its JSON operation file.

Measure the standard and maximum end-to-end workloads with `mini3d benchmark --scenario normal` and `mini3d benchmark --scenario max`. Times include worker launch. Peak upper bounds add the host high-water mark to the highest worker high-water mark. MB are decimal.
