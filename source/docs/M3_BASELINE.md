# M3 inspection and repair measurements

Measured with the runtime-only install on Windows 11 x64, Intel Core i5-8350U, CPython 3.13.15 and NumPy 2.3.5. Installed size with NumPy was **54.99 MB**. Across five fresh sessions, idle RSS was **23.16 MB** and median `Session` import plus initialization time was **57.46 ms**. NumPy was unloaded at idle.

| Faces | Operation | Elapsed | Worker peak | Host + worker peak upper bound |
| ---: | --- | ---: | ---: | ---: |
| 16,384 | Summary inspection | 513.53 ms | 35.83 MB | 68.87 MB |
| 16,384 | Full inspection | 1,735.48 ms | 39.66 MB | 72.71 MB |
| 16,384 | Repair pass | 680.30 ms | 41.63 MB | 74.99 MB |
| 262,144 | Summary inspection | 1,715.37 ms | 121.48 MB | 163.94 MB |
| 262,144 | Full inspection | 2,778.24 ms | 160.12 MB | 202.58 MB |
| 262,144 | Repair pass | 3,181.12 ms | 145.77 MB | 192.98 MB |

The 16,384-face intersection search completed after 661,033 candidate visits and 105,936 triangle tests. The larger search hit its 800,000-visit cap after 63,060 triangle tests and reported incomplete coverage. Both sampled 128 thickness rays and reported zero findings within the work examined.

## Reproduce

Run `python benchmarks/m3.py --probe idle`, `--probe normal`, or `--probe max` with the runtime install's Python. The script uses the installed session API; it measures host and worker RSS, including the cost of worker launch, reading arrays, and decoding the reports.

The modeled input is a torus with radii 6 and 2 in scene units. The normal torus uses 128 × 64 samples; the larger uses 512 × 256. Both are healthy, so the repair benchmark measures the complete check-and-clean pass without publishing an edit. The separate [housing workflow](WORKFLOWS.md#inspect-and-repair-a-damaged-housing) exercises a repair that changes the mesh.

All MB are decimal. A sum of peaks is an upper bound formed by adding separately measured host and worker peaks; those peaks need not occur simultaneously. Full-check work caps and the OS memory limit apply in addition to the host deadline.
