# M4 render baseline

Measured on Windows 11 x64, Intel Core i5-8350U, CPython 3.13.15, and NumPy 2.3.5. The runtime install was **55.14 MB** with NumPy. Median `Session` import and initialization was **39.35 ms**, and idle RSS was **23.24 MB**, across five fresh processes. NumPy was unloaded at idle.

| Source triangles | Mode | Rendered preview triangles before clipping | Elapsed | Worker peak | Host + worker peak upper bound |
| ---: | --- | ---: | ---: | ---: | ---: |
| 98,304 | Default | 98,304 | 1.59 s | 83.66 MB | 119.63 MB |
| 98,304 | Wireframe, highlights off | 98,304 | 1.38 s | 82.89 MB | 118.85 MB |
| 262,144 | Default | 148,932 | 3.49 s | 159.77 MB | 202.16 MB |
| 262,144 | Wireframe, highlights off | 148,932 | 3.01 s | 119.85 MB | 162.24 MB |

The 98,304-triangle default result met the M4 target of a 512 px contact sheet in a few seconds. Both default calls reported that their bounded intersection scans did not cover every pair. The 262,144-triangle source was preserved and only its rendered copy was simplified.

## Reproduce

Run `python benchmarks/m4.py --probe normal` or `--probe max` using a runtime-only install. The normal torus uses 384 × 128 samples (98,304 source triangles); the largest fixture uses 512 × 256 (262,144 triangles). Both use the 512 px contact sheet. Default settings include issue highlighting and its capped crossing scan.

The timing covers the full `Session.render()` call: worker startup, decoding source arrays, source measurements, diagnostics, preview simplification when used, four raster views, PNG and base64 output. Host and worker peaks were taken separately; their sum is an upper bound on concurrent peak RSS. MB are decimal.
