# M9 SDF measurements

Measured on Windows 11 x64, Intel Core i5-8350U, CPython 3.13.15, NumPy 2.3.5, with no optional extras. Installed size was **55.96 MB** including NumPy. Idle RSS was **24.04 MB** on the creature run; median `Session` import and initialization was **207.48 ms** across five fresh interpreters. NumPy was unloaded at idle.

| Workload | Cell grid | Exportable triangles | Mesh time | Worker peak | Host + worker peak upper bound |
| --- | ---: | ---: | ---: | ---: | ---: |
| Creature, standard | 72 × 48 × 56 | 13,124 | 2.56 s | 37.13 MB | 70.89 MB |
| Creature, fine | 96 × 64 × 76 | 24,384 | 2.15 s | 40.80 MB | 75.48 MB |
| Sparse sphere | 512 × 512 × 512 | 38,460 | 4.94 s | 45.88 MB | 80.56 MB |

The standard and fine creature volumes were **99.91824** and **100.18375 mm³**, a 0.27% difference. Both meshes were watertight. The standard crossing search completed with no findings. The fine and sphere searches reached the work cap; zero findings in those runs describes the pairs examined. The sphere measured **14.12222 mm³** versus **14.13717 mm³** analytically (about 0.11% low). Its 512³ logical window used at most 33³ lattice samples in one brick, including its last lattice plane.

## Reproduce

Run `python benchmarks/m9.py --scenario creature` or `--scenario large` with the runtime-only installation's Python. The creature benchmark constructs the same published field once, then samples its standard and fine grids. The large case uses a logical 512³ cell window around a compact sphere. Finite field bounds skip bricks outside the surface domain; no dense full-window buffer is allocated.

Mesh wall time includes worker startup, brick sampling, stitching, topology validation, and publication. Peak upper bounds sum the separately measured host and meshing-worker high-water marks. MB are decimal.
