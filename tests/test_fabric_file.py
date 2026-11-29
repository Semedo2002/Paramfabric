import os

from paramfabric.core.schema import Fabric, Parameter
from paramfabric.server.fabric_file import FabricFileWatcher

FILE = """parameters:
  - name: wing_length
    value: {length}
    unit: mm
  - name: wing_span_mm
    value: 2 * wing_length
    unit: mm
"""


def write(path, length):
    path.write_text(FILE.format(length=length), encoding="utf-8")
    stat = path.stat()
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 10_000_000))  # make sure the stamp moves


def studio_fabric(length=600):
    return Fabric(parameters=[
        Parameter(name="wing_length", value=length, unit="mm"),
        Parameter(name="wing_span_mm", value="2 * wing_length", unit="mm"),
        Parameter(name="mesh_fineness_ratio", value=16),  # only in the Studio, never in the file
    ])


def test_saved_edit_is_applied(tmp_path):
    path = tmp_path / "params.yaml"
    write(path, 600)
    watcher = FabricFileWatcher(path, tmp_path / ".paramfabric")
    assert watcher.check(studio_fabric())[0] is None  # first look: the file seeded the fabric
    write(path, 800)
    updated, pulled, error = watcher.check(studio_fabric())
    assert error is None
    assert [item["parameter"] for item in pulled] == ["wing_length"]
    assert pulled[0]["line"] == 2
    values = {item.name: item.value for item in updated.parameters}
    assert values["wing_length"] == 800
    assert values["mesh_fineness_ratio"] == 16  # Studio-only parameters survive
    assert watcher.check(updated)[0] is None  # nothing new on the next poll


def test_studio_edits_are_not_reverted(tmp_path):
    path = tmp_path / "params.yaml"
    write(path, 600)
    watcher = FabricFileWatcher(path, tmp_path / ".paramfabric")
    watcher.check(studio_fabric())
    path.write_text(path.read_text(encoding="utf-8") + "\n", encoding="utf-8")  # saved, values unchanged
    assert watcher.check(studio_fabric(length=750))[0] is None


def test_edits_made_while_closed_are_picked_up(tmp_path):
    path = tmp_path / "params.yaml"
    write(path, 600)
    FabricFileWatcher(path, tmp_path / ".paramfabric").check(studio_fabric())
    write(path, 900)
    updated, pulled, _ = FabricFileWatcher(path, tmp_path / ".paramfabric").check(studio_fabric())
    assert {item.name: item.value for item in updated.parameters}["wing_length"] == 900


def test_broken_file_is_reported_once_and_not_applied(tmp_path):
    path = tmp_path / "params.yaml"
    write(path, 600)
    watcher = FabricFileWatcher(path, tmp_path / ".paramfabric")
    watcher.check(studio_fabric())
    path.write_text("parameters: [oops", encoding="utf-8")
    updated, _, error = watcher.check(studio_fabric())
    assert updated is None and "couldn't be read" in error
    os.utime(path, ns=(path.stat().st_atime_ns, path.stat().st_mtime_ns + 10_000_000))
    assert watcher.check(studio_fabric())[2] is None  # same problem, not repeated
    write(path, 650)
    assert {item.name: item.value for item in watcher.check(studio_fabric())[0].parameters}["wing_length"] == 650


def test_invalid_units_are_not_applied(tmp_path):
    path = tmp_path / "params.yaml"
    write(path, 600)
    watcher = FabricFileWatcher(path, tmp_path / ".paramfabric")
    watcher.check(studio_fabric())
    path.write_text(FILE.format(length=600).replace("value: 2 * wing_length\n    unit: mm", "value: 2 * wing_length\n    unit: kg"), encoding="utf-8")
    updated, _, error = watcher.check(studio_fabric())
    assert updated is None and "wasn't applied" in error
