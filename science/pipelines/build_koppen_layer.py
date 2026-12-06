"""网页的"气候分区（柯本）"图层：本地模拟的逐月气温和降水 → 柯本 30 类 → 贴图和图例。

每个有本地气候数据的时间点一张：PALEOMAP 10 片，两条路线的中间帧 16 片。分类直接在模式的
网格上做（T21，一格约 600 公里），海面透明。颜色和主图（science/climate_downscaling/hero_map.py）
用的是同一套。主图那种按地形细化、抹圆边界的版本不在这里，只用在两张主图上。

气候分区和同一时刻的温度、降水出自同一次模拟（都在 run_notes.RUNS_DIR 下的同一个输出文件）。
读法也和收尾脚本一致：月份排成日历顺序（run_notes.read_months），海陆掩膜逐格核对
（run_notes.check_land_mask）。收尾的时候在气候层之后运行；各脚本各写各的图层，互不覆盖。

干旱界线用哪种写法（koppen.classify 的 aridity）跟着 classify 的默认值走：现在是 summer_high，
也就是 Peel et al. (2007) 原文的写法。2026-12-06 在今天的地球上和 Beck et al. (2018) 的图比过
三种写法（ADR-014），按原文定；以后要换，改默认值再运行一遍本脚本即可，旧的占比说明会被换掉。

用法（仓库根目录）：
    uv run python -m science.pipelines.build_koppen_layer
    uv run python -m science.pipelines.build_koppen_layer --only paleomap_v1:250
"""

from __future__ import annotations

import argparse
import inspect
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

from science.climate_downscaling import koppen
from science.climate_reconciliation.run_notes import (
    METHOD_NOTE,
    RUNS_DIR,
    balance_note,
    check_land_mask,
    read_months,
)

REPO = Path(__file__).resolve().parents[2]
WEB = REPO / "datasets/web"
LAYER = "koppen"
LABEL_ZH = "气候分区（柯本）"
JOB_FILES = [Path("E:/Temp/edt/bc/climate_bc/jobs.json"), Path("E:/Temp/edt/bc/route_climate_bc/jobs.json")]
ARIDITY_NOTE = (
    "气候分区是按柯本气候分类（Peel et al. 2007 的判定规则），把本地模拟的逐月气温和降水归成的 30 类。"
    "一格约 600 公里，格里的气候被当成一样的；海岸线和气候区边缘的细节看不到。"
    "类别名括号里说的是夏天：热夏是最热月 22 度以上，暖夏是最热月不到 22 度但至少 4 个月在 10 度以上，"
    "凉夏是 10 度以上的月不到 4 个；严冬是最冷月低于零下 38 度。"
)
LEGEND_NOTE = (
    "首位字母是大类：" + "、".join(f"{k} {v}" for k, v in koppen.GROUP_ZH.items()) + "。"
    "末尾字母是夏天的情况：a 热夏，b 暖夏，c 凉夏，d 严冬。海洋是透明的。"
)

# (情景 id, 时间, 模拟输出所在的作业名)
SLICES = (
    [("paleomap_v1", t, f"climate_{t}") for t in range(25, 251, 25)]
    + [("aurica_v1", t, f"route_aurica_{t}") for t in range(25, 250, 25)]
    + [("amasia_v1", t, f"route_amasia_{t}") for t in range(25, 200, 25)]
)


def log(message: str) -> None:
    print(message, flush=True)


def default_aridity() -> str:
    """干旱界线的写法，跟着 koppen.classify 的默认值走。"""
    return inspect.signature(koppen.classify).parameters["aridity"].default


def render(codes: np.ndarray, land: np.ndarray) -> np.ndarray:
    """类别编号（32×64）→ 网页贴图（160×320，RGBA）。

    每个格重复成 5×5 个像素，和温度、降水贴图一样（宽高比 1 比 2，和等距圆柱地图一致）；
    第 j 列画在 -180 度往东的第 j 条带上（直接按列数铺，不挪位置）。模式里的海格透明。
    """
    small = np.zeros(codes.shape + (4,), dtype=np.uint8)
    small[..., :3] = koppen.PALETTE[codes]
    small[..., 3] = np.where(land, 255, 0)
    return np.repeat(np.repeat(small, 5, axis=0), 5, axis=1)


def classify_slice(nc: Path, job: dict, aridity: str) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """读一片输出并分类。返回 (类别编号, 模式陆地掩膜, 纬度)。"""
    import netCDF4

    check_land_mask(nc, job)  # 输出的海陆掩膜和这片该用的地形文件逐格对不上就停
    with netCDF4.Dataset(nc) as ds:
        tas = read_months(ds, "tas") - 273.15  # 摄氏度，下标 0 是 1 月
        pr = read_months(ds, "pr") * 86400.0 * 1000.0 * 30.0  # 米/秒 → 毫米/月（模式的月 30 天）
        lat = np.asarray(ds.variables["lat"][:], dtype=float)
        lsm = read_months(ds, "lsm")
    if lsm.ndim == 3:
        lsm = lsm[0]
    codes, _names = koppen.classify(tas, pr, lat, aridity)
    return codes, lsm > 0.5, lat


def land_share(codes: np.ndarray, land: np.ndarray, lat: np.ndarray) -> list[tuple[str, int]]:
    """这一帧陆地上各类气候占陆地面积的百分比（四舍五入到整数），从大到小。"""
    weight = np.cos(np.deg2rad(lat))[:, None] * np.ones(codes.shape[1], dtype=float)
    total = float((weight * land).sum())
    out = []
    for code in np.unique(codes[land]):
        percent = int(round(100.0 * float((weight * ((codes == code) & land)).sum()) / total))
        if percent > 0:
            out.append((koppen.NAME_OF[int(code)], percent))
    return sorted(out, key=lambda item: -item[1])


def update_meta_snapshot_timeline(web_id: str, t: int, nc: Path, share: list[tuple[str, int]]) -> None:
    """把气候分区写进这一帧的 meta、snapshot 和情景的 timeline。其它图层原样保留。"""
    meta_path = WEB / f"scenarios/{web_id}/{t}/meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta["layers"][LAYER] = {
        "asset": f"/scenarios/{web_id}/climate/{t}/koppen.png",
        "label_zh": LABEL_ZH,
        "units": None,
        "status": "internal_simulation",
        "legend": koppen.legend_zh(),
        "legend_note": LEGEND_NOTE,
        "global_mean": None,
    }
    # 先清掉以前版本写进去的同类说明，再写当前的。占比那一行必须在这里清掉：
    # 只清"不在列表里就追加"的话，换了干旱界线的写法重出同一帧，新旧两行占比会并排留着（2026-12-06 踩到）。
    assumptions = [a for a in meta.get("assumptions", [])
                   if not a.startswith(("气候分区是按柯本", "这一帧陆地上出现的类别", "这一帧陆地上各类气候的占比",
                                        "气候是本地轻量模式", "平衡情况："))]
    for note in [
        ARIDITY_NOTE,
        "这一帧陆地上各类气候的占比：" + "、".join(f"{name} {percent}%" for name, percent in share) + "。",
        METHOD_NOTE,
        balance_note(nc),
    ]:
        if note and note not in assumptions:
            assumptions.append(note)
    meta["assumptions"] = assumptions
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    snap_path = WEB / f"snapshots/{web_id}/{t}.json"
    snap = json.loads(snap_path.read_text(encoding="utf-8"))
    snap["layer_status"][LAYER] = "internal_simulation"
    snap.setdefault("assets", {})[LAYER] = f"/scenarios/{web_id}/climate/{t}/koppen.png"
    snap_path.write_text(json.dumps(snap, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    tl_path = WEB / f"timeline/{web_id}.json"
    tl = json.loads(tl_path.read_text(encoding="utf-8"))
    for point in tl["points"]:
        if point["time_ma"] == t:
            if LAYER not in point["layers"]:
                point["layers"].append(LAYER)
            point.setdefault("layer_status", {})[LAYER] = "internal_simulation"
    tl_path.write_text(json.dumps(tl, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", action="append", default=[], help="只出这些片，写成 情景:时间，例如 paleomap_v1:250")
    args = parser.parse_args(argv)
    aridity = default_aridity()
    jobs: dict[str, dict] = {}
    for job_file in JOB_FILES:
        if job_file.exists():
            for job in json.loads(job_file.read_text(encoding="utf-8")):
                jobs[job["name"]] = job
    wanted = set(args.only)
    done = 0
    for web_id, t, job_name in SLICES:
        if wanted and f"{web_id}:{t}" not in wanted:
            continue
        nc = RUNS_DIR / job_name / "output" / f"recon_{job_name}.nc"
        meta_path = WEB / f"scenarios/{web_id}/{t}/meta.json"
        if not nc.exists() or job_name not in jobs or not meta_path.exists():
            log(f"[跳过] {web_id} {t} Ma：模拟输出或网页上这一帧的 meta.json 还没有")
            continue
        codes, land, lat = classify_slice(nc, jobs[job_name], aridity)
        out_dir = WEB / f"scenarios/{web_id}/climate/{t}"
        out_dir.mkdir(parents=True, exist_ok=True)
        Image.fromarray(render(codes, land), "RGBA").save(out_dir / "koppen.png", optimize=True)
        share = land_share(codes, land, lat)
        update_meta_snapshot_timeline(web_id, t, nc, share)
        done += 1
        log(f"{web_id} {t:>3} Ma：陆地 {int(land.sum())} 格，{len(share)} 种气候；" + "、".join(f"{n} {p}%" for n, p in share[:6]))
    log(f"气候分区图层：出了 {done} 片（干旱界线用 {aridity}）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
