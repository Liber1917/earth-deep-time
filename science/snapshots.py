"""情景文件 → 时间轴和快照。这是以后 /timeline 和 /snapshot 两个接口背后的逻辑。

规则：
- 只有情景文件里列出的时间点才有数据。别的时间一律返回 data_unavailable，不悄悄换成最近的时间。
- 每一层单独标状态。某一层没有数据，不影响别的层。
"""

from __future__ import annotations

from pathlib import Path

import yaml

MAX_TIME_MA = 250
ALL_LAYERS = ("terrain", "tsurf", "prec", "snowice", "plate_boundaries")
UNAVAILABLE = "data_unavailable"


def load_scenario(path) -> dict:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def _layer_of(asset_ref: str) -> str:
    return Path(asset_ref).stem


def _milestone_layers(milestone: dict) -> dict[str, str]:
    """这个时间点上每一层的状态。没有列出来的层就是没有数据。"""
    status = milestone["status"]
    layers = {_layer_of(ref): status for key in ("terrain_asset_refs", "climate_asset_refs") for ref in milestone.get(key, [])}
    layers.setdefault("plate_boundaries", UNAVAILABLE)  # 现阶段没有任何板块边界数据
    return layers


def timeline(scenario: dict) -> dict:
    points = []
    for milestone in sorted(scenario.get("milestones", []), key=lambda m: m["time_ma"]):
        layers = _milestone_layers(milestone)
        points.append({
            "time_ma": milestone["time_ma"],
            "status": milestone["status"],
            "layers": [name for name in ALL_LAYERS if layers.get(name, UNAVAILABLE) != UNAVAILABLE],
        })
    return {
        "scenario_id": scenario["scenario_id"],
        "scenario_version": scenario["version"],
        "time_unit": scenario["time_unit"],
        "max_time_ma": MAX_TIME_MA,
        "points": points,
    }


def snapshot(scenario: dict, time_ma: float) -> dict:
    """某个情景在某个时间的快照，字段符合 schemas/snapshot.schema.json。"""
    scenario_id = scenario["scenario_id"]
    base = {
        "snapshot_id": f"{scenario_id}@{time_ma:g}",
        "scenario_id": scenario_id,
        "scenario_version": scenario["version"],
        "time_ma": time_ma,
        "provenance_refs": list(scenario.get("source_refs", [])),
    }
    milestone = next((m for m in scenario.get("milestones", []) if m["time_ma"] == time_ma), None)
    if milestone is None:
        return {
            **base,
            "layer_status": {name: UNAVAILABLE for name in ALL_LAYERS},
            "assets": {},
            "assumptions": list(scenario.get("assumptions", [])),
            "warnings": [f"{time_ma:g} Ma 没有数据。这个情景只在有来源的时间点上才有内容。"],
        }
    layers = _milestone_layers(milestone)
    return {
        **base,
        "layer_status": {name: layers.get(name, UNAVAILABLE) for name in ALL_LAYERS},
        "assets": {_layer_of(ref): "/" + ref for key in ("terrain_asset_refs", "climate_asset_refs") for ref in milestone.get(key, [])},
        "assumptions": list(scenario.get("assumptions", [])) + [milestone["notes"]],
        "warnings": [],
    }
