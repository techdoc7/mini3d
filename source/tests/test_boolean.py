import random
from pathlib import Path

import numpy as np
import pytest

from mini3d.core import Mesh, boolean, create_box, create_cylinder, create_plane, create_sphere, transform
from mini3d.validate import inspect_mesh


def _volume(mesh: Mesh) -> float:
    result = inspect_mesh(mesh)
    if not len(mesh.faces):
        assert not len(mesh.vertices)
        return 0.
    assert result['watertight'], result['issues']
    assert not any(i['code'] in ('inconsistent_winding', 'inward_shells') for i in result['issues'])
    assert result['signed_volume'] > 0
    return result['volume']


@pytest.mark.parametrize('move,expected', [([1, 0, 0], (12, 4, 4)), ([2, 0, 0], (16, 8, 0)),
    ([3, 0, 0], (16, 8, 0)), ([0, 0, 0], (8, 0, 8)), ([1, 1, 0], (14, 6, 2))])
def test_boxes_with_coplanar_touching_and_disjoint_faces(move: list, expected: tuple) -> None:
    a = create_box((2, 2, 2))
    b = transform(a, move=move)
    for mode, volume in zip(('union', 'subtract', 'intersect'), expected):
        result = boolean(a, b, mode=mode, backend='builtin')
        assert _volume(result) == pytest.approx(volume)


def test_cavity_is_preserved_when_reused_as_operand() -> None:
    outer, inner = create_box((4, 4, 4)), create_box((2, 2, 2))
    cavity = boolean(outer, inner, mode='subtract', backend='builtin')
    assert _volume(cavity) == pytest.approx(56)
    assert inspect_mesh(cavity)['components'] == 2
    filled = boolean(cavity, inner, backend='builtin')
    assert _volume(filled) == pytest.approx(64)
    assert inspect_mesh(filled)['components'] == 1


@pytest.mark.parametrize('scale', [1e-12, 1., 1e12])
def test_rotated_boxes_keep_volume_at_different_scales(scale: float) -> None:
    a = create_box((scale, scale, scale))
    b = transform(a, move=[scale * .35, scale * .25, scale * .2],
                  rotate=[13, 21, 42])
    union = _volume(boolean(a, b, backend='builtin'))
    overlap = _volume(boolean(a, b, mode='intersect', backend='builtin'))
    difference = _volume(boolean(a, b, mode='subtract', backend='builtin'))
    assert union == pytest.approx(a.volume() + b.volume() - overlap, rel=5e-6, abs=0)
    assert difference == pytest.approx(a.volume() - overlap, rel=5e-6, abs=0)


def test_polygon_split_hole_keeps_watertight_edges() -> None:
    block = create_box((6, 5, 2))
    cutter = transform(create_cylinder(1, 4, 16), move=[.32, .17, 0])
    a = boolean(block, cutter, mode='subtract', backend='builtin')
    b = boolean(block, cutter, mode='subtract', backend='builtin')
    assert a.bounds() == block.bounds()
    expected = 60 - create_cylinder(1, 2, 16).volume()
    assert _volume(a) == pytest.approx(expected, rel=1e-6)
    assert not any(i['code'] == 'self_intersections' for i in inspect_mesh(a, 'full')['issues'])
    assert a.vertices.tobytes() == b.vertices.tobytes() and a.faces.tobytes() == b.faces.tobytes()


def test_seeded_primitive_fuzz_matches_volume_identities() -> None:
    rng = random.Random(12)
    primitives = (lambda: create_box((1.6, 1.1, 2)), lambda: create_cylinder(.72, 1.8, 10),
                  lambda: create_sphere(.8, 9, 5))
    for _ in range(12):
        a = rng.choice(primitives)()
        b = transform(rng.choice(primitives)(), move=[rng.uniform(-.7, .7) for _ in range(3)],
                      rotate=[rng.uniform(0, 75) for _ in range(3)])
        union = _volume(boolean(a, b, backend='builtin'))
        intersection = _volume(boolean(a, b, mode='intersect', backend='builtin'))
        difference = _volume(boolean(a, b, mode='subtract', backend='builtin'))
        assert intersection > 0
        assert union == pytest.approx(a.volume() + b.volume() - intersection, rel=4e-6)
        assert difference == pytest.approx(a.volume() - intersection, rel=4e-6)


def test_retry_weld_conforms_nearly_coincident_seam(monkeypatch: pytest.MonkeyPatch) -> None:
    import importlib

    solver = importlib.import_module('mini3d.core.boolean')
    real = solver._clean_soup
    tolerances = []

    def record(polygons: list, limit: int, epsilon: float) -> tuple[np.ndarray, np.ndarray]:
        tolerances.append(epsilon)
        return real(polygons, limit, epsilon)

    monkeypatch.setattr(solver, '_clean_soup', record)
    a = create_box((1.6, 1.1, 2.))
    b = transform(create_cylinder(.72, 1.8, 10), move=[0.6039081689253802, -0.06829519619060542, 0.5771748453804546],
                  rotate=[43.4364343057291, 71.95455132454586, 44.10002090961002])
    result = boolean(a, b, backend='builtin')
    assert _volume(result) == pytest.approx(4.94956257, rel=1e-6)
    assert tolerances == sorted(tolerances) and len(tolerances) in (1, 2)


def test_open_inverted_and_edge_only_touch_report_actionable_errors() -> None:
    box = create_box()
    with pytest.raises(ValueError, match='watertight.*[Rr]epair'):
        boolean(box, create_plane(), backend='builtin')
    with pytest.raises(ValueError, match='winding.*[Rr]epair'):
        boolean(Mesh(box.vertices, box.faces[:, ::-1]), box, backend='builtin')
    with pytest.raises(ValueError, match='result.*watertight'):
        boolean(box, transform(box, move=[1, 1, 0]), backend='builtin')


def test_empty_operands_keep_set_identities() -> None:
    box, empty = create_box(), Mesh([], [])
    assert _volume(boolean(empty, box, backend='builtin')) == 1
    assert _volume(boolean(box, empty, mode='subtract', backend='builtin')) == 1
    assert not len(boolean(box, empty, mode='intersect', backend='builtin').faces)


def test_optional_backend_produces_valid_volume_when_installed() -> None:
    from mini3d.core.boolean import _accelerator_path

    if _accelerator_path() is None:
        pytest.skip('optional manifold3d extra is not installed')
    a = create_box((2, 2, 2))
    b = transform(a, move=[1, 0, 0])
    for mode, volume in [('union', 12), ('subtract', 4), ('intersect', 4)]:
        automatic = boolean(a, b, mode=mode)
        forced = boolean(a, b, mode=mode, backend='manifold3d')
        assert _volume(automatic) == pytest.approx(volume)
        assert np.array_equal(automatic.vertices, forced.vertices) and np.array_equal(automatic.faces, forced.faces)


def test_workspace_cannot_supply_an_accelerator(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from importlib.machinery import EXTENSION_SUFFIXES
    from mini3d.core.boolean import resolve_backend

    backend = resolve_backend('auto')
    (tmp_path / 'manifold3d.py').write_text('raise RuntimeError("unexpected import")', encoding='utf-8')
    wheel_record = tmp_path / 'manifold3d-3.5.5.dist-info'
    wheel_record.mkdir()
    native = 'manifold3d' + EXTENSION_SUFFIXES[0]
    (wheel_record / 'RECORD').write_text(f'{native},,\n', encoding='utf-8')
    (tmp_path / native).write_bytes(b'not an installed extension')
    monkeypatch.syspath_prepend(str(tmp_path))
    assert resolve_backend('auto') == backend
    if backend == 'builtin':
        with pytest.raises(ValueError, match='unavailable'):
            resolve_backend('manifold3d')
