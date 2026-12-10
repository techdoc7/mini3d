# M8 modifier measurements

Measured on Windows 11 x64, Intel Core i5-8350U, CPython 3.13.15, NumPy 2.3.5, with no optional extras. Installed footprint was **55.77 MB** including NumPy. Idle RSS was **23.83 MB** on the collar run; median `Session` import and initialization was **198.73 ms** across five fresh interpreters. NumPy was unloaded at idle.

| Mesh | Modifier | Input → output triangles | Elapsed | Worker peak | Host + worker peak upper bound |
| --- | --- | ---: | ---: | ---: | ---: |
| Collar | Loop, 2 levels | 960 → 15,360 | 0.62 s | 36.20 MB | 70.15 MB |
| Collar | Taubin, 2 iterations | 15,360 → 15,360 | 0.71 s | 39.86 MB | 77.26 MB |
| Collar | Simplify | 15,360 → 1,600 | 1.19 s | 46.93 MB | 84.58 MB |
| Large torus | Loop, 2 levels | 16,384 → 262,144 | 1.50 s | 76.44 MB | 119.30 MB |
| Large torus | Taubin, 2 iterations | 262,144 → 262,144 | 2.98 s | 120.18 MB | 167.78 MB |
| Large torus | Simplify | 262,144 → 65,536 | 12.21 s | 174.49 MB | 224.71 MB |

The collar's volume was 3,161.93 mm³ initially, 3,070.56 after subdivision, 3,071.38 after smoothing, and **3,052.98 mm³** after simplification. The last edit removed 89.58% of triangles with a 0.60% volume decrease. Full inspection reported watertight topology and zero findings with a complete intersection search. The larger torus also remained watertight; its intersection search reached the work cap, so its zero findings cover only the examined pairs.

An additional 24 seeded pipelines used tessellated spheres and tori with nonuniform scales and rotations. All final meshes were watertight with zero findings and complete intersection searches. The largest relative volume change from simplification at a 30% face budget was 3.19%; this is a measured result, not an error bound for arbitrary inputs.

## Reproduce

Run `python benchmarks/m8.py --scenario collar` or `--scenario large` with the runtime-only installation's Python. Each modifier is a separate `Session.apply_ops` call. Times include planning, worker startup, geometry, basic validation, transfer, and publication. The final full inspection and 512 px render check the stored result.

The collar uses the published [profile and modifier recipe](WORKFLOWS.md#refine-a-grooved-collar-and-reduce-its-export-size). The larger input is a torus with major radius 6, tube radius 2 and 128 × 64 tessellation. Two Loop levels are followed by two Taubin iterations and a reduction to 65,536 faces. MB are decimal. Each peak upper bound adds the separate high-water marks of host and worker.
