import base64
import csv
import hashlib
import io
import tarfile
import tomllib
import zipfile
from email.parser import BytesParser
from pathlib import Path

import build_backend
from mini3d import __version__

ROOT = Path(__file__).resolve().parents[1]


def test_wheel_reproducible_and_self_contained(tmp_path: Path) -> None:
    wheel = tmp_path / build_backend.build_wheel(str(tmp_path))
    first = wheel.read_bytes()
    build_backend.build_wheel(str(tmp_path))
    assert first == wheel.read_bytes()
    with zipfile.ZipFile(wheel) as contents:
        info = next(n.rsplit('/', 1)[0] for n in contents.namelist() if n.endswith('.dist-info/METADATA'))
        metadata = BytesParser().parsebytes(contents.read(info + '/METADATA'))
        assert metadata['Version'] == __version__
        assert contents.read(info + '/entry_points.txt') == b'[console_scripts]\nmini3d = mini3d.cli:main\n'
        assert metadata['Requires-Python'] == '>=3.11'
        assert metadata.get_all('Requires-Dist') == ['numpy==2.3.5', 'manifold3d>=3,<4; extra == "fast"',
                                                    'pytest==9.0.2; extra == "dev"']
        for doc in [ROOT / 'README.md', ROOT / 'AGENTS.md', ROOT / 'CHANGELOG.md', *(ROOT / 'docs').rglob('*.md')]:
            assert contents.read('mini3d/_docs/' + doc.relative_to(ROOT).as_posix()) == doc.read_bytes()
        assert 'mini3d/core/mesh.py' in contents.namelist()
        assert not any(name.startswith(('tests/', 'benchmarks/')) for name in contents.namelist())
        rows = list(csv.reader(io.StringIO(contents.read(info + '/RECORD').decode())))
        assert {r[0] for r in rows} == set(contents.namelist())
        for name, digest, size in rows[:-1]:
            data = contents.read(name)
            assert len(data) == int(size)
            assert 'sha256=' + base64.urlsafe_b64encode(hashlib.sha256(data).digest()).decode().rstrip('=') == digest


def test_sdist_contains_build_and_test_inputs(tmp_path: Path) -> None:
    path = tmp_path / build_backend.build_sdist(str(tmp_path))
    original = path.read_bytes()
    build_backend.build_sdist(str(tmp_path))
    assert path.read_bytes() == original
    with tarfile.open(path, 'r:gz') as tar:
        prefix = f'{build_backend.STEM}/'
        names = {n.removeprefix(prefix) for n in tar.getnames()}
        assert {'build_backend.py', 'PKG-INFO', 'README.md', 'pyproject.toml', 'mini3d/core/mesh.py',
                'tests/test_geometry.py', 'docs/API_REFERENCE.md', 'docs/images/m1-primitives.png'} <= names
        assert not any(n.startswith(('.venv', '.git/')) for n in names)
        project = tomllib.loads(tar.extractfile(prefix + 'pyproject.toml').read().decode())
        assert project['build-system']['requires'] == []
