# M2 scene resource baseline

Measured on Windows 11 x64, Intel Core i5-8350U (4 cores / 8 logical processors), CPython 3.13.15, NumPy 2.3.5. The runtime venv contained mini3d, NumPy and pip. These measurements exercise the installed session API.

| Measurement | Result | Target |
| --- | ---: | ---: |
| Installed mini3d plus NumPy | 54.82 MB | ≤60 MB |
| Import `Session` and initialize, median | 178.57 ms | — |
| Idle host, before NumPy is loaded | 20.80 MB | ≤80 MB |
| Normal workload, host + worker peak upper bound | 67.85 MB | ≤300 MB |
| Larger workload, host + worker peak upper bound | 108.70 MB | ≤1,000 MB |

| Scene triangles | Apply | Cached undo + redo | Fresh rebuild | Host peak | Worker peak |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 32,768 | 903.12 ms | 0.60 ms | 502.72 ms | 33.68 MB | 34.18 MB |
| 524,288 | 1,078.93 ms | 0.68 ms | 826.16 ms | 56.16 MB | 52.54 MB |

After rebuild, host RSS was 33.02 MB and 41.98 MB respectively. Both cached navigation calls reported zero worker bytes. The test suite also exercises pre-allocation refusal, an actual denied native allocation, and termination of a running geometry worker with no published changes or remaining scratch files.

## Reproduce

Run the runtime-only venv's Python on `benchmarks/m2.py`. The driver measures the installed distributions and launches isolated host processes. Each host supervises its own disposable geometry workers. Units are decimal MB (1,000,000 bytes).

- **Idle:** median of five fresh hosts importing `Session` and constructing an empty scene. The idle host has not loaded NumPy. Import time excludes interpreter startup.
- **Work:** one batch creates a radius-6, tube-radius-2 torus, duplicates it, moves the duplicate 18 units, and groups both. Then undo the group, redo it, and rebuild the entire active log without cache hits. The normal torus uses 128 × 64 samples; the larger uses 512 × 256.
- **Memory:** record the host's current and peak working set and the largest reported worker peak. Their **sum of peaks** is a conservative upper bound: the two peaks need not occur simultaneously. Only one worker runs per session at a time.
- **Timing:** apply and rebuild include process launch, NumPy loading, geometry, basic edge checks, array transfer and commit. Cached undo/redo needs no geometry process. Filesystem caches are not flushed; cold-start times can vary.
- **Installed size:** logical bytes in mini3d and NumPy's installation records, including caches, metadata, bundled libraries and docs. Python, pip, development tools and the source checkout are excluded.
