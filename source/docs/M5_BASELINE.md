# M5 installed CLI measurements

Measured on Windows 11 x64, Intel Core i5-8350U, CPython 3.13.15, and NumPy 2.3.5. The installed console launcher was included in the **55.37 MB** runtime footprint. CLI idle RSS was **22.98 MB** on the normal run. Median CLI/server import plus empty session initialization was **202.17 ms** across five fresh interpreters; NumPy was unloaded at idle.

| Source triangles | Preview triangles | Build | Render | Inspect | Host + worker peak upper bound |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 98,304 | 98,304 | 1.46 s | 1.84 s | 0.73 s | 121.10 MB |
| 262,144 | 148,932 | 1.01 s | 3.91 s | 1.38 s | 202.51 MB |

The installed MCP demo negotiated `2025-11-25`, discovered eight tools, and completed in **4.50 s**. Full inspection went from 13 triangles and 17 findings to 12 triangles and zero findings after repair. The export contained one named mesh, with a measured source volume of 24 mm³ and area of 52 mm². Its 876-byte GLB had the expected glTF 2.0 header and 36 index entries.

## Reproduce

Use `mini3d benchmark --scenario normal` on a runtime-only installation. It creates a 98,304-triangle torus, renders the 512 px contact sheet with default diagnostics, and inspects the source mesh. `--scenario max` uses 262,144 source triangles and the default render preview cap. Times include worker launch. Peak RAM is an upper bound formed by adding separately observed host and worker peaks.

`mini3d selftest` verifies the installed CLI can repair and export a small housing. To run the same kind of loop through the wire protocol and save its images and GLB, use `python -m benchmarks.m5_demo --workspace <existing-dir>` from the source checkout.
