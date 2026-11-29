import datetime as dt
import hashlib

import pytest
import yaml

from science.ingestion import fetch_sources as fetch
from science.ingestion.sources import SOURCES


def test_every_source_declares_a_licence_and_its_files():
    for source in SOURCES:
        assert source["license"]["name"]
        assert source["files"]
        for entry in source["files"]:
            assert entry["url"].startswith("https://")
            assert entry["size_bytes"] > 0


@pytest.mark.parametrize("source", SOURCES, ids=[s["dataset_id"] for s in SOURCES])
def test_manifest_survives_a_yaml_round_trip(source):
    files = [{"path": "raw/a/b.zip", "size_bytes": 5, "sha256": "abc"}]
    manifest = fetch.build_manifest(source, files, dt.datetime(2026, 11, 28, tzinfo=dt.UTC))
    assert yaml.safe_load(fetch.to_yaml(manifest)) == manifest


def test_verify_accepts_a_matching_file(tmp_path):
    path = tmp_path / "f.bin"
    path.write_bytes(b"hello")
    expect = {
        "size_bytes": 5,
        "sha256": hashlib.sha256(b"hello").hexdigest(),
        "md5": hashlib.md5(b"hello").hexdigest(),
    }
    assert fetch.verify(path, expect) == []


@pytest.mark.parametrize("mismatch", [{"size_bytes": 4}, {"sha256": "00" * 32}, {"md5": "00" * 16}])
def test_verify_reports_each_kind_of_mismatch(tmp_path, mismatch):
    path = tmp_path / "f.bin"
    path.write_bytes(b"hello")
    expect = {"size_bytes": 5, **mismatch}
    assert len(fetch.verify(path, expect)) == 1
