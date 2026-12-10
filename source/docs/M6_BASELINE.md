# M6 Boolean baseline

Measured on Windows 11 x64, Intel Core i5-8350U, CPython 3.13.15, NumPy 2.3.5. The second venv had `manifold3d` 3.5.5; the first had no optional extra. Neither NumPy nor manifold3d was loaded during empty-session initialization.

| Measurement | Built-in | Optional manifold3d |
| --- | ---: | ---: |
| Installed footprint | 55.49 MB | 58.40 MB |
| Session import and initialization, median of five | 153.19 ms | 198.76 ms |
| Idle RSS | 21.16 MB | 21.06 MB |
| Bracket batch: one union and two cuts | 2.29 s | 0.81 s |
| Build worker peak RSS | 36.17 MB | 33.59 MB |
| Full inspect | 1.06 s | 0.71 s |
| 512 px render | 1.60 s | 1.61 s |
| Host + worker peak upper bound for the workflow | 82.84 MB | 81.47 MB |
| Exportable source triangles | 2,084 | 228 |

Both runs returned the exact expected bounds, a watertight shell and zero inspection findings. Their volumes were 14,352.57052853 and 14,352.57052402 mm³, respectively, compared with the polygon-prism estimate of 14,352.57051755 mm³. The built-in solver also passed 216 Boolean operations on 72 additional seeded primitive pairs; the largest absolute residual in the union and subtraction volume identities was `8.70e-8` cubic units.

## Reproduce

Run `python benchmarks/m6.py --backend builtin` with a runtime-only interpreter, or `--backend auto` in a separate installation with the optional `fast` extra. The driver executes the same [two-hole bracket](WORKFLOWS.md#mechanical-bracket-with-two-through-holes) through the public session, then runs full inspection and renders a 512 px contact sheet.

Build time includes three booleans, a mirror, transforms, and worker startup. Installed size sums logical distribution sizes; idle and peak RSS are OS measurements. The sum of host and worker peaks is an upper bound because they need not occur at the same time.
