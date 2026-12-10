"""Undo records are JSON bytes. Only the bounded, disposable LRU references meshes."""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Iterable
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from mini3d.scene.model import SceneObject


@dataclass(frozen=True, slots=True)
class OperationLog:
    """Cursor denotes the number of applied operations. E.g. ``OperationLog().step == 0``."""

    entries: tuple[bytes, ...] = ()
    step: int = 0

    def append(self, entries: list[bytes]) -> OperationLog:
        """Branch at the cursor. E.g. ``OperationLog().append([b'{}']).step == 1``."""
        result = self.entries[:self.step] + tuple(entries)
        return OperationLog(result, len(result))


class MeshCache:
    """Entry- and byte-bounded LRU. E.g. ``MeshCache(8, 32_000_000)``."""

    def __init__(self, capacity: int, byte_limit: int) -> None:
        """Start with no retained geometry. E.g. ``MeshCache(0, 0)`` disables caching."""
        self.capacity = capacity
        self.byte_limit = byte_limit
        self.items: OrderedDict[str, SceneObject] = OrderedDict()
        self.nbytes = 0

    def updated(self, recent: Iterable[SceneObject]) -> MeshCache:
        """Stage recency updates without modifying the committed cache. E.g. ``cache.updated([obj])``."""
        new = MeshCache(self.capacity, self.byte_limit)
        if not self.capacity or not self.byte_limit:
            return new
        new.items = self.items.copy()
        new.nbytes = self.nbytes
        for obj in recent:
            key, size = obj.shape.key, obj.shape.nbytes
            if size > new.byte_limit:
                continue
            if key in new.items:
                new.items[key] = obj
                new.items.move_to_end(key)
                continue
            new.items[key] = obj
            new.nbytes += size
            while len(new.items) > new.capacity or new.nbytes > new.byte_limit:
                _, oldest = new.items.popitem(last=False)
                new.nbytes -= oldest.shape.nbytes
        return new
