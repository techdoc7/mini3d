# M10 interchange measurements

Measured on Windows 11 x64, Intel Core i5-8350U, CPython 3.13.15, and NumPy 2.3.5, with no optional extras. Installed size including NumPy was **56.1 MB**. Console run idle RSS was **24.73 MB**; median session import and initialization across five fresh interpreters was **138.37 ms**. NumPy was not loaded at idle.

| Workload | Triangles | Wall time | Worker peak | Host + worker peak upper bound |
| --- | ---: | ---: | ---: | ---: |
| Console GLB export | 440 | 0.36 s | 31.55 MB | 65.72 MB |
| Console GLB import, five node selections | 440 | 2.14 s | 31.19 MB | 65.55 MB |
| Rebuild the imported console with the source removed | 440 | 0.36 s | 31.31 MB | 65.71 MB |
| Torus GLB import | 98,304 | 0.92 s | 53.18 MB | 99.22 MB |

The console file was 11,136 bytes and retained all five names and material assignments. Total volume remained **11,481.90118 mm³**, with no findings in full object inspection and identical contact sheets before export and after rebuild. The 1,770,128-byte torus file retained its 49,152 vertices, watertight topology, and **9.86685 mm³** volume. The torus benchmark uses summary inspection, which does not check intersections.

## Reproduce

Run `<installed-python> -I <checkout>/benchmarks/m10.py --scenario console` or `--scenario large` from outside the checkout. The console case exports the five named objects, reimports their materials and geometry, removes the source GLB, then rebuilds and compares the rendered image. The large case imports a 98,304-triangle torus.

Import wall time includes file capture, decoder startup, unit conversion, snapshot creation, and validated publication. Peak upper bounds sum independently measured host and highest worker high-water marks. MB are decimal.
