"""Brings edits made to params.yaml in an editor into the running local Studio.

The Studio keeps its working copy of the fabric in its own database. params.yaml only seeded it
on first launch, so saving the file in an editor used to do nothing. Now live sync checks the file
on every poll. Only parameters whose entry in the file changed since it was last read get applied,
so anything changed inside the Studio and not in the file is left alone.

The last version read is kept in .paramfabric/fabric-file.json, so edits made while the Studio
was closed are picked up on the next launch.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from paramfabric.core.graph import ParameterGraph
from paramfabric.core.schema import Fabric, load_fabric


class FabricFileWatcher:
    def __init__(self, path: Path, state_dir: Path) -> None:
        self.path = Path(path)
        self.record = Path(state_dir) / "fabric-file.json"
        self.stamp: tuple[int, int] | None = None
        self.reported_error: str | None = None
        try:
            self.seen: dict[str, Any] | None = json.loads(self.record.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.seen = None  # first launch: the file just seeded the fabric, so take it as read

    def _entries(self, fabric: Fabric) -> dict[str, Any]:
        return {item.name: item.model_dump(mode="json") for item in fabric.parameters}

    def _remember(self, entries: dict[str, Any]) -> None:
        self.seen = entries
        try:
            self.record.parent.mkdir(parents=True, exist_ok=True)
            self.record.write_text(json.dumps(entries, indent=1), encoding="utf-8")
        except OSError:
            pass  # still works for this session, it just won't catch edits made while closed

    def _line(self, name: str) -> int | None:
        try:
            for number, text in enumerate(self.path.read_text(encoding="utf-8-sig").splitlines(), 1):
                if f"name: {name}" in text or f'"name": "{name}"' in text:
                    return number
        except OSError:
            pass
        return None

    def check(self, fabric: Fabric) -> tuple[Fabric | None, list[dict[str, Any]], str | None]:
        """(updated fabric or None, what changed, an error to show once or None)"""
        try:
            stat = self.path.stat()
        except OSError:
            return None, [], None
        stamp = (stat.st_mtime_ns, stat.st_size)
        if stamp == self.stamp:
            return None, [], None
        self.stamp = stamp
        try:
            loaded = load_fabric(self.path)
        except Exception as exc:  # noqa: BLE001 - half-saved or invalid file: say so, retry on the next save
            return None, [], self._error(f"{self.path.name} couldn't be read: {exc}")
        entries = self._entries(loaded)
        if self.seen is None:
            self._remember(entries)
            return None, [], None
        changed = [name for name, entry in entries.items() if self.seen.get(name) != entry]
        if not changed:
            self._remember(entries)
            return None, [], None
        merged = {item.name: item for item in fabric.parameters}
        for name in changed:
            merged[name] = next(item for item in loaded.parameters if item.name == name)
        updated = fabric.model_copy(update={"parameters": list(merged.values())})
        try:
            ParameterGraph(updated).evaluate()
        except ValueError as exc:
            return None, [], self._error(f"{self.path.name} wasn't applied: {exc}")
        self._remember(entries)
        self.reported_error = None
        return updated, [
            {"parameter": name, "value": entries[name]["value"], "path": self.path.name, "line": self._line(name), "source": "file"}
            for name in changed
        ], None

    def _error(self, message: str) -> str | None:
        if message == self.reported_error:
            return None
        self.reported_error = message
        return message
