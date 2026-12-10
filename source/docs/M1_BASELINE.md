# M1 resource baseline

Measured on Windows 11 x64, Intel Core i5-8350U (4 cores / 8 logical processors), CPython 3.13.15, NumPy 2.3.5. Default install; no optional extras. These figures describe this machine and these workloads.

| Measurement | Result | Target |
| --- | ---: | ---: |
| Installed mini3d + NumPy | 54.7 MB (NumPy: 54.54 MB) | ≤60 MB |
| `import mini3d`, median of five fresh interpreters | 1.85 ms | — |
| Import package plus mesh and encoder APIs, cumulative median | 103.53 ms | — |
| Idle process after public API imports | 18.86 MB | ≤80 MB |
| Normal work, torus with 16,384 triangles | 29.12 MB resident, 32.53 MB peak | ≤300 MB |
| Largest primitive, torus with 262,144 triangles | 45.83 MB resident, 54.04 MB peak | ≤1,000 MB peak |

| Triangles | Load NumPy | Build torus | Transform | Volume + area | Encode GLB | GLB bytes |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 16,384 | 239.92 ms | 12.35 ms | 10.56 ms | 16.22 ms | 2.85 ms | 295,636 |
| 262,144 | 274.88 ms | 93.83 ms | 82.15 ms | 158.33 ms | 19.86 ms | 4,719,324 |

The larger torus measured 473.68156 cubic units; its analytic volume is `48π² ≈ 473.74101`. The smaller torus measured 472.79044, consistent with the coarser tessellation. The [fixed-angle gallery](images/m1-primitives.png) shows the mesh edges.

## Reproduce

Run `python benchmarks/m1.py` with the interpreter from a runtime-only install. Each worker runs with `-I` and reports the installed package location; the parent does not include its own RSS. `--probe normal` and `--probe max` reproduce the individual workloads.

- **Installed size:** sum the logical sizes of existing files in the mini3d and NumPy installation records, including metadata, compiled Python caches and bundled NumPy libraries. Excludes Python, pip, the checkout, and pytest. Units below are decimal MB.
- **Idle:** median of five fresh processes, after importing the public mesh and encoder APIs but before loading NumPy. Import times exclude interpreter startup. Filesystem caches are not flushed.
- **Work:** fresh process, Z-axis torus with radii 6 and 2, then rotate and translate, measure area and volume, and encode GLB. Keep the original mesh, transformed mesh and GLB resident. Time the NumPy import separately.
- **Memory:** actual process working set and lifetime high-water mark (`GetProcessMemoryInfo` on Windows; `VmRSS`/`VmHWM` on Linux), including native buffers. Where only peak RSS is available, the script omits current RSS.
- **Scope:** these are primitive/transform/export scenarios. The configurable scene budget, refusal of over-budget batches, and render benchmarks belong to later milestones.
