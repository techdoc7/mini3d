"""Typed building blocks; importing this module does not import NumPy."""

from .mesh import Mesh
from .primitives import create_box, create_cone, create_cylinder, create_plane, create_sphere, create_torus
from .transforms import transform
from .patterns import array, mirror
from .boolean import boolean
from .profile import Profile, create_polygon_profile
from .profile_solids import extrude_profile, loft, revolve_profile, sweep
from .bevel import bevel
from .modifiers import subdivide, smooth
from .simplify import simplify

__all__ = ["Mesh", "create_box", "create_cone", "create_cylinder", "create_plane",
           "create_sphere", "create_torus", "transform", "array", "mirror", "boolean",
           "Profile", "create_polygon_profile", "extrude_profile", "revolve_profile", "loft", "sweep", "bevel",
           "subdivide", "smooth", "simplify"]
