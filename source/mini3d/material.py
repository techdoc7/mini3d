"""Opaque per-object appearance, independent of the indexed geometry."""

from __future__ import annotations

from dataclasses import dataclass

from .registry import MATERIAL_COLOR, MATERIAL_METALLIC, MATERIAL_ROUGHNESS, check_parameters


@dataclass(frozen=True, slots=True)
class Material:
    """Linear RGB and two PBR factors. E.g. ``Material((.1, .3, .6), roughness=.4)``."""

    base_color: tuple[float, float, float] = MATERIAL_COLOR
    metallic: float = MATERIAL_METALLIC
    roughness: float = MATERIAL_ROUGHNESS

    def __post_init__(self) -> None:
        check_parameters('set_material', material={'base_color': self.base_color,
                                                  'metallic': self.metallic, 'roughness': self.roughness})
        object.__setattr__(self, 'base_color', tuple(map(float, self.base_color)))
        object.__setattr__(self, 'metallic', float(self.metallic))
        object.__setattr__(self, 'roughness', float(self.roughness))

    def as_dict(self) -> dict:
        """Return JSON factors. E.g. ``Material().as_dict()['metallic'] == 0``."""
        return {'base_color': list(self.base_color), 'metallic': self.metallic, 'roughness': self.roughness}
