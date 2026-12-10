import subprocess
import sys

import pytest

from mini3d.core import Mesh, create_box, create_plane
from mini3d.limits import Guard
from mini3d.validate.edges import edge_issues


def test_actual_boundary_and_oversubscribed_edges() -> None:
    assert edge_issues(create_box()) == (0, 0)
    assert edge_issues(create_plane()) == (4, 0)
    fan = Mesh([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1], [0, -1, 0]],
               [[0, 1, 2], [1, 0, 3], [0, 1, 4]])
    assert edge_issues(fan) == (6, 1)


def test_retained_buffers_count_even_if_working_set_is_trimmed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr('mini3d.limits.memory_usage', lambda: (1000, 10000))
    guard = Guard(12000, 2)
    guard.retained_bytes = 8000
    assert guard.require(4000) == 4000
    with pytest.raises(MemoryError, match='budget exceeded'):
        guard.require(4001)


def test_native_worker_limit_rejects_allocation() -> None:
    code = '''
from mini3d.limits import limit_worker
limit_worker(100_000_000)
try:
    buffer = bytearray(101_000_000)
except MemoryError:
    print('allocation refused')
'''
    assert subprocess.check_output([sys.executable, '-c', code], text=True, timeout=20).strip() == 'allocation refused'
