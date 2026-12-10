import io
import os
import subprocess
from pathlib import Path

import pytest

from mini3d.limits import Guard
from mini3d.workspace import Workspace


def _guard() -> Guard:
    return Guard(1_000_000_000, 10)


@pytest.mark.parametrize('name', ['../outside', 'nested/../../outside', '/tmp/x', r'C:foo', r'C:\x',
    r'\\host\share\file', 'inside:stream', 'COM1.png', 'nul', 'bad. ', 'a\0b', 'bad/'])
def test_workspace_rejects_nonlocal_and_special_paths(tmp_path: Path, name: str) -> None:
    root = Workspace(tmp_path)
    with pytest.raises((ValueError, OSError)):
        root.write(name, io.BytesIO(b'new'), 3, _guard())
    assert not list(tmp_path.iterdir())


def test_atomic_write_and_read_existing_nested_path(tmp_path: Path) -> None:
    p = tmp_path / 'nested'
    p.mkdir()
    dest = p / 'result.json'
    dest.write_bytes(b'old')
    ws = Workspace(tmp_path)
    with pytest.raises(ValueError, match='Incomplete'):
        ws.write('nested/result.json', io.BytesIO(b'x'), 2, _guard())
    assert dest.read_bytes() == b'old' and list(p.iterdir()) == [dest]
    ws.write(r'nested\result.json', io.BytesIO(b'[1]'), 3, _guard())
    assert ws.read_json('nested/result.json', _guard()) == [1]


def test_linked_paths_do_not_resolve_outside_workspace(tmp_path: Path) -> None:
    outside = tmp_path / 'outside'
    outside.mkdir()
    secret = outside / 'secret.json'
    secret.write_bytes(b'[42]')
    root = tmp_path / 'workspace'
    root.mkdir()
    names = ['escape/secret.json']
    if os.name == 'nt':
        made = subprocess.run(['cmd.exe', '/d', '/c', 'mklink', '/J', 'escape', str(outside)],
                              cwd=root, capture_output=True, timeout=10)
        assert made.returncode == 0, made.stderr
    else:
        (root / 'escape').symlink_to(outside, target_is_directory=True)
        (root / 'alias.json').symlink_to(secret)
        names.append('alias.json')
    ws = Workspace(root)
    for name in names:
        with pytest.raises((ValueError, OSError)):
            ws.read_json(name, _guard())
        with pytest.raises((ValueError, OSError)):
            ws.write(name, io.BytesIO(b'bad'), 3, _guard())
    assert secret.read_bytes() == b'[42]'


def test_hard_link_input_is_rejected(tmp_path: Path) -> None:
    root = tmp_path / 'w'
    root.mkdir()
    outside = tmp_path / 'data.json'
    outside.write_bytes(b'[]')
    os.link(outside, root / 'data.json')
    with pytest.raises(ValueError, match='link'):
        Workspace(root).read_json('data.json', _guard())
