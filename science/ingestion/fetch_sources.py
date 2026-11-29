"""下载已登记的数据源，核对后写 manifest。只依赖标准库，所以任何 Python 都能跑。

用法（在仓库根目录）：
    python science/ingestion/fetch_sources.py              # 下载全部并校验
    python science/ingestion/fetch_sources.py --only etopo_2022_60s_surface
    python science/ingestion/fetch_sources.py --verify-only   # 不下载，只重新校验

规则：
- 原始文件下载到 datasets/raw/<dataset_id>/，校验通过后设为只读，之后不再改动。
- 提供方给了校验值（sha256 / md5）就必须对上；大小必须对上。任何一项对不上都算失败。
- manifest 写到 datasets/manifests/<dataset_id>.yaml，字段跟随 templates/dataset-manifest.yaml。
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import stat
import sys
import time
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from science.ingestion.sources import SOURCES

DATASETS_DIR = REPO_ROOT / "datasets"
MANIFESTS_DIR = DATASETS_DIR / "manifests"
UA = {"User-Agent": "earth-deep-time/0.1 (scientific data audit)"}
CHUNK = 1 << 20
PROGRESS_EVERY = 32 << 20
MAX_RETRIES = 6


def log(message: str) -> None:
    print(message, flush=True)


def digest(path: Path, algo: str) -> str:
    h = hashlib.new(algo)
    with open(path, "rb") as f:
        while chunk := f.read(CHUNK):
            h.update(chunk)
    return h.hexdigest()


def download(url: str, dest: Path, expected_size: int) -> None:
    """断点续传下载。服务器不支持续传时从头重下。"""
    have = dest.stat().st_size if dest.exists() else 0
    if expected_size and have == expected_size:
        log(f"  已存在且大小一致，跳过下载：{dest.name}")
        return
    if have > expected_size:
        dest.unlink()
        have = 0
    attempt, last_report = 0, have
    log(f"  下载 {url}")
    while expected_size and have < expected_size:
        try:
            headers = dict(UA)
            if have:
                headers["Range"] = f"bytes={have}-"
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=120) as resp:
                resumed = have > 0 and resp.status == 206
                if not resumed:
                    have = 0
                with open(dest, "ab" if resumed else "wb") as f:
                    while True:
                        chunk = resp.read(CHUNK)
                        if not chunk:
                            break
                        f.write(chunk)
                        have += len(chunk)
                        if have - last_report >= PROGRESS_EVERY:
                            log(f"    {have / expected_size:6.1%}  {have:,} / {expected_size:,} 字节")
                            last_report = have
        except Exception as exc:  # 网络中断、代理超时等：从磁盘上的实际进度接着下
            attempt += 1
            have = dest.stat().st_size if dest.exists() else 0
            if attempt > MAX_RETRIES:
                raise
            log(f"    中断（{type(exc).__name__}: {exc}），第 {attempt} 次重试，已有 {have:,} 字节")
            time.sleep(min(2 * attempt, 15))


def verify(path: Path, expect: dict) -> list[str]:
    """返回不符合的地方；空列表表示通过。"""
    problems = []
    size = path.stat().st_size
    if expect.get("size_bytes") is not None and size != expect["size_bytes"]:
        problems.append(f"size {size:,} != expected {expect['size_bytes']:,}")
    for algo in ("sha256", "md5"):
        if expect.get(algo) is not None:
            actual = digest(path, algo)
            if actual != expect[algo]:
                problems.append(f"{algo} {actual} != provider {expect[algo]}")
    return problems


def _scalar(value) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, dict):
        return "{}"
    if isinstance(value, list):
        return "[]"
    if isinstance(value, (int, float)):
        return str(value)
    return json.dumps(value, ensure_ascii=False)  # 字符串一律加双引号，避免冒号和引号引出的歧义


def to_yaml(value, indent: int = 0) -> str:
    """很小的 YAML 输出器，够写 manifest 用。"""
    pad = " " * indent
    if isinstance(value, dict) and value:
        return "".join(
            f"{pad}{k}:\n{to_yaml(v, indent + 2)}" if isinstance(v, (dict, list)) and v else f"{pad}{k}: {_scalar(v)}\n"
            for k, v in value.items()
        )
    if isinstance(value, list) and value:
        lines = []
        for item in value:
            if isinstance(item, dict) and item:
                for i, (k, v) in enumerate(item.items()):
                    head = f"{pad}- " if i == 0 else f"{pad}  "
                    lines.append(f"{head}{k}:\n{to_yaml(v, indent + 2)}" if isinstance(v, (dict, list)) and v else f"{head}{k}: {_scalar(v)}\n")
            else:
                lines.append(f"{pad}- {_scalar(item)}\n")
        return "".join(lines)
    return pad + _scalar(value) + "\n"


def build_manifest(source: dict, files: list[dict], downloaded_at: dt.datetime) -> dict:
    return {
        "dataset_id": source["dataset_id"],
        "title": source["title"],
        "provider": source["provider"],
        "landing_page": source["landing_page"],
        "doi": source["doi"],
        "version": source["version"],
        "citation": source["citation"],
        "downloaded_at_utc": downloaded_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "license": source["license"],
        "files": files,
        "data": source["data"],
        "processing": {"status": "not_processed", "script_version": None, "parameters": {}, "output_files": []},
        "notes": source.get("notes", []),
    }


def process(source: dict, verify_only: bool) -> bool:
    ds_id = source["dataset_id"]
    target_dir = DATASETS_DIR / "raw" / ds_id
    log(f"[{ds_id}]")
    files_out, ok = [], True
    for expect in source["files"]:
        dest = target_dir / expect["filename"]
        if not dest.exists():
            if verify_only:
                log(f"  缺少文件：{dest}")
                ok = False
                continue
            target_dir.mkdir(parents=True, exist_ok=True)
            download(expect["url"], dest, expect["size_bytes"])
        problems = verify(dest, expect)
        if problems:
            for p in problems:
                log(f"  校验失败：{p}")
            ok = False
            continue
        log(f"  校验通过：{dest.name}（{dest.stat().st_size:,} 字节）")
        files_out.append({
            "path": f"raw/{ds_id}/{expect['filename']}",
            "size_bytes": dest.stat().st_size,
            "sha256": digest(dest, "sha256"),
        })
        os.chmod(dest, stat.S_IREAD)
    if not ok:
        log("  未通过校验，不写 manifest")
        return False
    # manifest 跟着登记表走：登记表改了，重新校验一次就会同步。下载时间取文件的时间戳，所以重跑结果不变。
    MANIFESTS_DIR.mkdir(parents=True, exist_ok=True)
    manifest_path = MANIFESTS_DIR / f"{ds_id}.yaml"
    mtime = dt.datetime.fromtimestamp((target_dir / source["files"][0]["filename"]).stat().st_mtime, dt.UTC)
    manifest_path.write_text(to_yaml(build_manifest(source, files_out, mtime)), encoding="utf-8")
    log(f"  已写 manifest：{manifest_path.relative_to(REPO_ROOT)}")
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="下载已登记的数据源，核对后写 manifest")
    parser.add_argument("--only", action="append", default=[], help="只处理这些 dataset_id")
    parser.add_argument("--verify-only", action="store_true", help="不下载，只校验已有文件")
    args = parser.parse_args(argv)
    selected = [s for s in SOURCES if not args.only or s["dataset_id"] in args.only]
    results = [process(s, args.verify_only) for s in selected]
    log("全部通过" if all(results) else "有数据源未通过校验")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
