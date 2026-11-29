import json
from pathlib import Path

import jsonschema
import pytest

from science import snapshots

REPO = Path(__file__).resolve().parents[2]
SNAPSHOT_SCHEMA = json.loads((REPO / "schemas" / "snapshot.schema.json").read_text(encoding="utf-8"))
SCENARIO_SCHEMA = json.loads((REPO / "schemas" / "scenario.schema.json").read_text(encoding="utf-8"))
UNAVAILABLE = "data_unavailable"


def load(name: str) -> dict:
    return snapshots.load_scenario(REPO / "scenarios" / f"{name}.yaml")


@pytest.mark.parametrize("name", ["aurica_v1", "amasia_v1"])
def test_scenario_file_follows_the_schema(name):
    jsonschema.validate(load(name), SCENARIO_SCHEMA)


def test_only_listed_milestones_have_data():
    points = [p["time_ma"] for p in snapshots.timeline(load("aurica_v1"))["points"]]
    assert points == [0, 250]


@pytest.mark.parametrize("time_ma", [1, 100, 199, 249])
def test_times_between_milestones_are_explicitly_unavailable(time_ma):
    snap = snapshots.snapshot(load("aurica_v1"), time_ma)
    assert set(snap["layer_status"].values()) == {UNAVAILABLE}
    assert snap["assets"] == {}
    assert snap["warnings"]  # 必须带着一句说明，不能是一个空白的快照
    jsonschema.validate(snap, SNAPSHOT_SCHEMA)


def test_amasia_endpoint_is_at_200_not_250():
    points = [p["time_ma"] for p in snapshots.timeline(load("amasia_v1"))["points"]]
    assert points == [0, 200]
    assert set(snapshots.snapshot(load("amasia_v1"), 250)["layer_status"].values()) == {UNAVAILABLE}


def test_present_day_has_terrain_only_and_is_marked_as_observed_baseline():
    for name in ("aurica_v1", "amasia_v1"):
        snap = snapshots.snapshot(load(name), 0)
        assert snap["layer_status"]["terrain"] == "observed_baseline"
        assert snap["layer_status"]["tsurf"] == UNAVAILABLE  # 现今的气候还没有导入，不能假装有
        assert snap["assets"] == {"terrain": "/modern/terrain.png"}


def test_every_available_layer_has_an_asset_and_nothing_else():
    for name, time_ma in (("aurica_v1", 250), ("amasia_v1", 200)):
        snap = snapshots.snapshot(load(name), time_ma)
        available = {layer for layer, status in snap["layer_status"].items() if status != UNAVAILABLE}
        assert available == set(snap["assets"]) == {"terrain", "tsurf", "prec", "snowice"}
        assert snap["layer_status"]["plate_boundaries"] == UNAVAILABLE


def test_scenarios_never_share_future_assets():
    aurica = snapshots.snapshot(load("aurica_v1"), 250)
    amasia = snapshots.snapshot(load("amasia_v1"), 200)
    assert all("aurica_v1" in asset for asset in aurica["assets"].values())
    assert all("amasia_v1" in asset for asset in amasia["assets"].values())
    assert aurica["scenario_id"] != amasia["scenario_id"]


def test_endpoint_snapshots_carry_the_assumptions_and_follow_the_schema():
    for name, time_ma in (("aurica_v1", 250), ("amasia_v1", 200)):
        snap = snapshots.snapshot(load(name), time_ma)
        jsonschema.validate(snap, SNAPSHOT_SCHEMA)
        assert len(snap["assumptions"]) >= 8
        assert snap["provenance_refs"]
