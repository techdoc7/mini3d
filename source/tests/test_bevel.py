import numpy as np
import pytest

from mini3d.core import bevel, create_box, create_cylinder, create_plane, create_polygon_profile, extrude_profile, transform
from mini3d.validate import inspect_mesh


@pytest.mark.parametrize('scale', [1e-10, 1., 1e10])
def test_box_bevel_is_convex_watertight_and_preserves_extrema(scale: float) -> None:
    cube = create_box((2 * scale,) * 3)
    result = bevel(cube, width=.25 * scale)
    report = inspect_mesh(result, 'full')
    assert report['watertight'] and not report['issues']
    assert report['volume'] == pytest.approx(7.34375 * scale**3, rel=2e-6, abs=0)
    assert result.bounds() == cube.bounds() and len(result.faces) > 12
    assert len(cube.faces) == 12 and result.faces.dtype == np.uint32


def test_transformed_box_and_faceted_cylinder_bevel() -> None:
    part = transform(create_box((2,3,4)), rotate=[19,26,42], move=[2,1,4])
    cut = bevel(part, width=.1)
    assert cut.volume() == pytest.approx(24 - 2*(2+3+4)*.1**2 + 6*.1**3, rel=1e-6)
    cylinder = create_cylinder(2, 4, 12)
    softened = bevel(cylinder, width=.09)
    assert softened.volume() < cylinder.volume() and inspect_mesh(softened)['watertight']


def test_bevel_rejects_collapsed_faces_open_or_concave_meshes() -> None:
    with pytest.raises(ValueError, match='[Ww]idth|[Cc]ollap'):
        bevel(create_box(), width=.51)
    with pytest.raises(ValueError, match='[Ww]atertight'):
        bevel(create_plane())
    concave = extrude_profile(create_polygon_profile([[0,0],[2,0],[2,2],[1,2],[1,1],[0,1]]))
    with pytest.raises(ValueError, match='[Cc]onvex'):
        bevel(concave)
