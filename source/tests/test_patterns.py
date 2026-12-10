import numpy as np
import pytest

from mini3d.core import array, create_box, mirror, transform
from mini3d.validate import inspect_mesh


def _centers(mesh, copies: int) -> np.ndarray:
    return mesh.vertices.reshape(copies, -1, 3).mean(axis=1)


def test_mirror_preserves_winding_across_offset_plane() -> None:
    source = transform(create_box((2, 3, 4)), move=[2, 0, 0])
    reflected = mirror(source, normal=[2, 0, 0], offset=5)
    assert reflected.bounds() == ((7, -1.5, -2), (9, 1.5, 2))
    assert reflected.signed_volume() == 24 and inspect_mesh(reflected)['watertight']
    assert np.array_equal(mirror(reflected, offset=5).vertices, source.vertices)


def test_mirror_accepts_an_oblique_plane() -> None:
    box = transform(create_box(), move=[2, 0, 0])
    result = mirror(box, normal=[1, 1, 0])
    assert np.array_equal(_centers(result, 1), [[0., -2., 0.]])
    assert result.signed_volume() == 1


def test_linear_grid_and_polar_arrays_are_stable() -> None:
    box = create_box()
    linear = array(box, count=3, step=[2, 0, 0])
    assert _centers(linear, 3).tolist() == [[0, 0, 0], [2, 0, 0], [4, 0, 0]]
    grid = array(box, pattern='grid', count=[2, 2, 1], step=[2, 3, 0])
    assert set(map(tuple, _centers(grid, 4))) == {(0, 0, 0), (2, 0, 0), (0, 3, 0), (2, 3, 0)}
    polar = array(transform(box, move=[3, 0, 0]), pattern='polar', count=4)
    assert _centers(polar, 4).tolist() == [[3, 0, 0], [0, 3, 0], [-3, 0, 0], [0, -3, 0]]
    for mesh, copies in [(linear, 3), (grid, 4), (polar, 4)]:
        result = inspect_mesh(mesh)
        assert result['watertight'] and result['components'] == copies and result['volume'] == copies
        assert len(mesh.faces) == copies * 12


def test_partial_clockwise_polar_array_about_nonzero_pivot() -> None:
    box = transform(create_box(), move=[3, 1, 1])
    mesh = array(box, pattern='polar', count=3, center=[1, 1, 1], axis=[0, 0, 5], angle=-180)
    assert _centers(mesh, 3).tolist() == [[3, 1, 1], [1, -1, 1], [-1, 1, 1]]


@pytest.mark.parametrize('args', [{'count': True}, {'pattern': 'grid', 'count': [9, 9, 9]},
    {'pattern': 'polar', 'axis': [0, 0, 0]}, {'pattern': 'grid', 'count': [2, 1, 1], 'step': [0, 1, 1]},
    {'pattern': 'linear', 'step': [0, 0, 0]}, {'pattern': 'polar', 'angle': 0}])
def test_invalid_patterns_are_rejected(args: dict) -> None:
    with pytest.raises(ValueError):
        array(create_box(), **args)
