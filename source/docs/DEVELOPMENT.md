# Development

From the checkout root in an activated Python 3.11+ venv:

```sh
python -m pip install ".[dev]"
python -m pytest -q
python -m mini3d.reference --write
mini3d selftest
mini3d benchmark
python -m benchmarks.m1_gallery
python -m benchmarks.m1
python -m benchmarks.m2_gallery
python -m benchmarks.m2
python -m benchmarks.m3_gallery
python -m benchmarks.m3 --probe normal
python -m benchmarks.m4_gallery
python -m benchmarks.m4 --probe normal
python -m benchmarks.m6 --gallery
python -m benchmarks.m7 --gallery
python -m benchmarks.m8 --gallery
python -m benchmarks.m9 --gallery
python -m benchmarks.m10 --gallery
python -m benchmarks.m11 --gallery
```

Run pytest again after generating docs or reference images. `m2_gallery` executes the two-post stand from `WORKFLOWS.md`. For release numbers, run the runtime-only venv's Python on `benchmarks/m2.py` outside the checkout; it measures host and geometry worker separately. See [M1](M1_BASELINE.md) and [M2](M2_BASELINE.md) baselines.

`m3_gallery` executes the documented housing inspection and repair. See the [M3 measurement protocol](M3_BASELINE.md) for both inspection levels, work cap coverage, and the repair pass.

`m4_gallery` renders the documented wheel stand, its section, and the damaged housing. Visual regressions compare decoded pixels to the fixtures. The [M4 benchmark](M4_BASELINE.md) includes worker startup, source diagnostics, rasterization and image encoding.

`mini3d selftest` performs a small full modeling loop from the installed CLI. `python -m benchmarks.m5_demo --workspace <existing-dir>` drives the installed MCP server and writes its before/after images and GLB. See [M5 measurements](M5_BASELINE.md) for the installed command benchmark.

Run `python -m benchmarks.m6 --gallery` to regenerate the bracket and array render fixtures. Run the Boolean suite in a second venv with `.[dev,fast]` to exercise the compiled backend separately. See [M6 measurements](M6_BASELINE.md).

Run `python -m benchmarks.m7 --gallery` to replay the vase and mount recipes and regenerate their PNGs. The [M7 baseline](M7_BASELINE.md) compares measured solid volumes against independent profile calculations.

`python -m benchmarks.m8 --gallery` measures each modifier in the collar recipe and regenerates its reference image. Use `--scenario large` for a 262,144-face intermediate mesh. See the [M8 baseline](M8_BASELINE.md).

`python -m benchmarks.m9 --gallery` compares two samplings of the creature field and updates the render fixture. Use `--scenario large` for the sparse 512³ logical-grid probe. See the [M9 baseline](M9_BASELINE.md).

`python -m benchmarks.m10 --gallery` round-trips the control console through GLB and updates its render fixture. Use `--scenario large` for a 98,304-triangle file import. See the [M10 baseline](M10_BASELINE.md).

`python -m benchmarks.m11 --gallery` regenerates the mug, chair, and gear fixtures. Add `--output artifacts/m11/gallery` to keep the final gallery's JSON, PNG, and GLB files. See the [M11 baseline](M11_BASELINE.md).

To build a distributable wheel: `python -m pip wheel --no-deps . -w dist`. The `build_backend.py` hooks write a pure-Python wheel and source tarball using the standard library; no build tools are downloaded. Wheels include the same docs as the checkout. Pin and test NumPy deliberately rather than pulling in convenience geometry libraries.

## Add an operation

1. Define the schema, defaults, bounds, example and error hints in `mini3d/registry.py`.
2. Write a failing geometry test. Include a numerical invariant (for example, a reflected solid keeps positive signed volume), limits and an invalid input.
3. Implement the kernel or scene edit and exercise `Session.apply_ops`. For new geometry, add dimension and peak-scratch estimates before enabling the worker kernel. Test that a failure after an earlier successful operation leaves scene and cursor untouched.
4. Regenerate docs, run every registered example and workflow with pytest, and update the changelog. For geometry changes inspect the reference image as well as the numbers.
