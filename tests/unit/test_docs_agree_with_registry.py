"""文档里手抄的数字要和登记表对得上。改了一边忘了另一边时，这里会报错。"""

import re
from pathlib import Path

from science.ingestion.sources import WAY_EXPERIMENTS

DOCS = Path(__file__).resolve().parents[2] / "docs"


def test_experiment_table_in_the_audit_report_matches_the_registry():
    text = (DOCS / "data-audit-report.md").read_text(encoding="utf-8")
    rows = {int(m.group(1)): m.group(0) for m in re.finditer(r"^\| (\d\d) \| F_.*$", text, re.MULTILINE)}
    assert sorted(rows) == list(range(1, 10))
    for entry in WAY_EXPERIMENTS:
        row = rows[entry["n"]]
        assert entry["archive_name"] in row
        assert f"| {entry['insolation_wm2']} |" in row
        assert f"| {entry['paper_tc_c']:.1f} | {entry['recomputed_tc_c']:.2f} |" in row


def test_every_decision_record_that_is_cited_exists():
    text = (DOCS / "data-audit-report.md").read_text(encoding="utf-8")
    for number in range(1, 7):
        assert f"ADR-00{number}" in text
        assert list((DOCS / "decisions").glob(f"ADR-00{number}-*.md")), f"缺少 ADR-00{number}"
