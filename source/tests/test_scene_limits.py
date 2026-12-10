import subprocess
from pathlib import Path

import pytest

from mini3d.limits import Guard, memory_usage
from mini3d.scene import Session, runner


def test_budget_refuses_before_spawn_and_preserves_history(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    rss, peak = memory_usage()
    s = Session(workspace=tmp_path, memory_budget_bytes=(rss or peak) + 100_000_000)
    assert s.apply_ops([{'op': 'create_box', 'name': 'body'}])['ok']
    before = s.scene

    def forbidden(*args: object, **kwargs: object) -> None:
        pytest.fail('A refused operation spawned a geometry worker')

    monkeypatch.setattr(subprocess, 'Popen', forbidden)
    result = s.apply_ops([{'op': 'create_torus', 'name': 'large', 'segments': 512, 'sides': 256}])
    assert not result['ok'] and 'budget' in result['errors'][0] and 'segments' in result['errors'][0]
    assert not result['changed'] and s.scene is before and s.history()['step'] == 1
    assert not list(tmp_path.iterdir())


def test_real_worker_killed_and_reaped_on_deadline(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    workers = []
    wait = runner._wait

    def record(process: subprocess.Popen, guard: Guard) -> None:
        workers.append(process)
        wait(process, guard)

    monkeypatch.setattr(runner, '_wait', record)
    session = Session(workspace=tmp_path, timeout_seconds=.35)
    ops = [{'op': 'create_torus', 'name': 't', 'segments': 512, 'sides': 256}]
    ops.extend({'op': 'transform', 'target': 't', 'move': [0, 0, 1]} for _ in range(30))
    result = session.apply_ops(ops)
    assert not result['ok'] and 'timed out' in result['errors'][0]
    assert len(workers) == 1 and workers[0].poll() is not None
    assert session.history()['total'] == 0 and not list(tmp_path.iterdir())


def test_lru_respects_recency_byte_capacity_and_rebuild() -> None:
    s = Session(cache_entries=2, cache_bytes=480)
    a = {'op': 'create_box', 'name': 'a'}
    b = dict(a, name='b', size=[2, 2, 2])
    c = dict(a, name='c', size=[3, 3, 3])
    for op in [a, b]:
        assert s.apply_ops([op])['worker_peak_bytes'] > 0
    # Reuse A; inserting C should evict B. Remove all live references before checking the LRU.
    assert s.apply_ops([dict(a, name='a2')])['worker_peak_bytes'] == 0
    assert s.apply_ops([c])['ok']
    assert s.apply_ops([{'op': 'delete', 'target': n} for n in ('a', 'b', 'c', 'a2')])['ok']
    assert s.history()['cache'] == {'entries': 2, 'bytes': 480}
    assert s.apply_ops([a])['worker_peak_bytes'] == 0
    assert s.apply_ops([b])['worker_peak_bytes'] > 0
    assert s.rebuild()['worker_peak_bytes'] > 0
    assert s.new_scene()['ok'] and s.history()['cache'] == {'entries': 0, 'bytes': 0}
    small = Session(cache_bytes=239)
    assert small.apply_ops([a])['ok'] and small.history()['cache']['entries'] == 0


def test_cached_replay_skips_dead_intermediates() -> None:
    session = Session(cache_entries=1)
    assert session.apply_ops([{'op': 'create_box', 'name': 'b'}, {'op': 'transform', 'target': 'b', 'move': [1, 0, 0]}])['ok']
    assert session.history('goto', 0)['ok']
    assert session.history('goto', 2)['worker_peak_bytes'] == 0


def test_log_and_batch_limits_without_partial_commit() -> None:
    s = Session()
    assert not s.apply_ops([{}] * 257)['ok'] and not s.replay([{}] * 4097)['ok']
    assert s.history()['step'] == 0


@pytest.mark.parametrize('config', [{'memory_budget_bytes': 0}, {'timeout_seconds': float('nan')},
    {'cache_entries': -1}, {'cache_bytes': True}])
def test_invalid_host_settings(config: dict) -> None:
    with pytest.raises(ValueError):
        Session(**config)
