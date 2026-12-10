"""Small PEP 517 backend for this pure-Python package. No build requirements."""

from __future__ import annotations

import base64
import csv
import gzip
import hashlib
import io
import tarfile
import tomllib
import zipfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
PROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
STEM = f"{PROJECT['name']}-{PROJECT['version']}"
INFO = f"{STEM}.dist-info"


def _metadata() -> bytes:
    lines = ["Metadata-Version: 2.2", f"Name: {PROJECT['name']}", f"Version: {PROJECT['version']}",
             f"Summary: {PROJECT['description']}", f"Requires-Python: {PROJECT['requires-python']}"]
    lines.extend(f"Requires-Dist: {dep}" for dep in PROJECT["dependencies"])
    for extra, requirements in PROJECT["optional-dependencies"].items():
        lines.append(f"Provides-Extra: {extra}")
        lines.extend(f'Requires-Dist: {dep}; extra == "{extra}"' for dep in requirements)
    lines.extend(["Description-Content-Type: text/markdown", "", (ROOT / "README.md").read_text(encoding="utf-8")])
    return "\n".join(lines).encode("utf-8")


def _files(folder: str, pattern: str) -> list[Path]:
    return sorted(p for p in (ROOT / folder).rglob(pattern) if p.is_file() and "__pycache__" not in p.parts)


def _write_entry(archive: zipfile.ZipFile, name: str, data: bytes) -> None:
    entry = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
    entry.create_system = 3
    entry.external_attr = 0o100644 << 16
    archive.writestr(entry, data, compress_type=zipfile.ZIP_DEFLATED)


def build_wheel(wheel_directory: str, config_settings: dict[str, Any] | None = None,
                metadata_directory: str | None = None) -> str:
    """Build a portable wheel. E.g. ``build_wheel('dist')`` in an existing output directory."""
    filename = f"{STEM}-py3-none-any.whl"
    entries = {p.relative_to(ROOT).as_posix(): p.read_bytes() for p in _files("mini3d", "*.py")}
    for path in [ROOT / "README.md", ROOT / "AGENTS.md", ROOT / "CHANGELOG.md", *_files("docs", "*")]:
        relative = path.relative_to(ROOT).as_posix()
        entries[f"mini3d/_docs/{relative}"] = path.read_bytes()
    entries[f"{INFO}/METADATA"] = _metadata()
    entries[f"{INFO}/WHEEL"] = b"Wheel-Version: 1.0\nGenerator: mini3d\nRoot-Is-Purelib: true\nTag: py3-none-any\n"
    scripts = PROJECT.get('scripts', {})
    if scripts:
        lines = ['[console_scripts]', *(f'{name} = {target}' for name, target in sorted(scripts.items()))]
        entries[f'{INFO}/entry_points.txt'] = ('\n'.join(lines) + '\n').encode('utf-8')
    record = io.StringIO(newline="")
    rows = csv.writer(record, lineterminator="\n")
    with zipfile.ZipFile(Path(wheel_directory) / filename, "w") as wheel:
        for name, data in sorted(entries.items()):
            _write_entry(wheel, name, data)
            digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode("ascii")
            rows.writerow((name, f"sha256={digest}", len(data)))
        rows.writerow((f"{INFO}/RECORD", "", ""))
        _write_entry(wheel, f"{INFO}/RECORD", record.getvalue().encode("utf-8"))
    return filename


def build_sdist(sdist_directory: str, config_settings: dict[str, Any] | None = None) -> str:
    """Build a timestamp-independent source tarball. E.g. ``build_sdist('dist')``."""
    filename = f"{STEM}.tar.gz"
    files = [ROOT / name for name in ("pyproject.toml", "build_backend.py", "README.md", "AGENTS.md", "CHANGELOG.md")]
    for folder, pattern in (("mini3d", "*.py"), ("tests", "*.py"), ("benchmarks", "*.py"), ("docs", "*")):
        files.extend(_files(folder, pattern))
    entries = {p.relative_to(ROOT).as_posix(): p.read_bytes() for p in files}
    entries["PKG-INFO"] = _metadata()
    with (Path(sdist_directory) / filename).open("wb") as output:
        with gzip.GzipFile(fileobj=output, filename="", mode="wb", mtime=0) as compressed:
            with tarfile.open(mode="w", fileobj=compressed, format=tarfile.PAX_FORMAT) as tar:
                for name, data in sorted(entries.items()):
                    item = tarfile.TarInfo(f"{STEM}/{name}")
                    item.size = len(data)
                    tar.addfile(item, io.BytesIO(data))
    return filename
