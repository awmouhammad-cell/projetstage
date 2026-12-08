"""Historique annuler / rétablir par instantanés (indépendant de Qt)."""

from __future__ import annotations

import time
from typing import Any


class SnapshotHistory:
    def __init__(self, limit: int = 200, merge_window_s: float = 1.2):
        self.limit = limit
        self.merge_window_s = merge_window_s
        self._undo: list[tuple[str, Any]] = []
        self._redo: list[tuple[str, Any]] = []
        self._last_key: str | None = None
        self._last_time = 0.0

    def record(self, before: Any, label: str, merge_key: str | None = None) -> None:
        """Enregistre l'état AVANT une modification.

        Des modifications successives avec la même merge_key (ex. glisser une
        box à la souris) sont fusionnées en une seule étape d'annulation.
        """
        now = time.monotonic()
        if before is None:          # instantané omis car fusion prévue (will_merge)
            self._last_time = now
            self._redo.clear()
            return
        if (merge_key is not None and merge_key == self._last_key
                and now - self._last_time < self.merge_window_s and self._undo):
            self._last_time = now
            self._redo.clear()
            return
        self._undo.append((label, before))
        del self._undo[:-self.limit]
        self._redo.clear()
        self._last_key = merge_key
        self._last_time = now

    def will_merge(self, merge_key: str | None) -> bool:
        """Vrai si un record() avec cette clé serait fusionné (évite un instantané)."""
        return (merge_key is not None and merge_key == self._last_key and bool(self._undo)
                and time.monotonic() - self._last_time < self.merge_window_s)

    def break_merge(self) -> None:
        self._last_key = None

    def can_undo(self) -> bool:
        return bool(self._undo)

    def can_redo(self) -> bool:
        return bool(self._redo)

    def undo_label(self) -> str:
        return self._undo[-1][0] if self._undo else ""

    def redo_label(self) -> str:
        return self._redo[-1][0] if self._redo else ""

    def undo(self, current: Any) -> Any | None:
        if not self._undo:
            return None
        label, state = self._undo.pop()
        self._redo.append((label, current))
        self._last_key = None
        return state

    def redo(self, current: Any) -> Any | None:
        if not self._redo:
            return None
        label, state = self._redo.pop()
        self._undo.append((label, current))
        self._last_key = None
        return state

    def clear(self) -> None:
        self._undo.clear()
        self._redo.clear()
        self._last_key = None
