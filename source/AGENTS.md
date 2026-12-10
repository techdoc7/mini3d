# Working on mini3d

- Work one approved milestone at a time. Keep a green `python -m pytest -q`; use focused tests while developing. Record measured results, including any missed targets.
- Python 3.11+; the only required package is NumPy. Import it at point of use. Encode file formats with the standard library. Do not introduce a dependency without approval.
- Keep `Mesh` buffers immutable, `(N, 3)`, float32/uint32. Use float64 intermediates for geometry where needed, then store float32. Coordinates are Z-up; outward triangles are counterclockwise viewed from outside.
- Add geometry contracts to `mini3d/registry.py`, executable examples to tests, and run `python -m mini3d.reference --write`. Keep API docs generated. Do not advertise a future operation as implemented.
- Verify closed solids numerically and visually. Exercise exported bytes with an independent reader. Update relevant docs and `CHANGELOG.md` with the change.
- Keep the installed library headless. Only structured operations may cross the future agent boundary; never execute user instructions as Python or shell code.
- Exercise `Session.apply_ops` and history for scene edits; a failing batch must never publish partial geometry or truncate redo. Keep worker dispatch registry-bound and budget new kernels before calling them.
- Keep the MCP surface at eight tools, with schemas generated from the registry and JSON-RPC only on stdout. Verify `mini3d selftest` and an installed stdio connection for entry-point changes.
