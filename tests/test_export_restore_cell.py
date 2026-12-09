"""The post-restart restore cell must verify an export, not merely unpack it.

A Kaggle session takes ``/kaggle/working`` with it when it ends, so the downloaded zip is
the only surviving copy of a two-hour run. The cell that reloads it is therefore load
bearing: if it silently accepts a truncated download, a tampered row file, or a renamed
field, every number derived afterwards is wrong and looks fine.

These tests execute the shipped cell (``deliverables/KAGGLE_EXPORT_RESTORE_CELL.py``) as a
script against synthetic archives built to each failure mode. The cell is a deliverable,
not a library, so it is run the way the owner runs it rather than imported.
"""
import hashlib
import json
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CELL = ROOT / "deliverables" / "KAGGLE_EXPORT_RESTORE_CELL.py"

# The WAM export is one record per IMAGE (not per case) with a nested cases dict. These
# fixtures mirror the real 2026-12-07 archive; an earlier version of this file guessed at
# a flat per-case row and rejected a perfectly good export.
def _wam_case(name, family):
    return {"case": name, "family": family, "detected": True, "changed_pixels": 1024,
            "auc": 0.5, "average_precision": 0.4, "detect_seconds": 0.05,
            "bit_accuracy": 1.0, "truth_outside_watermark_fraction": 0.0,
            "erased_recall": None}


WAM_CASES = {
    "copy32": _wam_case("copy32", "classic_tamper"),
    "local_blur32_surrogate": _wam_case("local_blur32_surrogate", "classic_surrogate"),
    "jpeg70": _wam_case("jpeg70", "paper_benign"),
    "copy16": _wam_case("copy16", "multiscale_localised"),
    "multiscale_localised::copy32": _wam_case("copy32", "multiscale_localised"),
}
WAM_ROW = {"index": 0, "cases": WAM_CASES, "mse": 5e-5, "psnr": 43.3, "ssim": 0.978,
           "embed_seconds": 0.04, "detect_seconds": 0.07, "intact_bit_accuracy": 1.0}
M1_ROW = {"image_id": "ISIC_0000001", "index": 0, "case": "copy16", "method": "full4",
          "fine_map": True, "abstained": False, "changed_tiles_4px": 20,
          "verdict": "localised"}
SUMMARY = {"checkpoint": {}, "fidelity": {}, "protocol": {}, "detection": {},
           "operating_points": {}, "cases": WAM_CASES,
           "cohort_sha256": "abc", "invariant_violations": 0}
M1_SUMMARY = {"images": 500, "methods": 5, "cases": ["copy16"],
              "invariant_violations": 0, "cohort_sha256": "abc"}


def digest(obj):
    return hashlib.sha256(json.dumps(obj).encode()).hexdigest()


def build(path, rows, summary, files=None, schema="wam-mit-validation-export-v1",
          extra=None):
    """Write an export archive. ``files`` overrides the recorded manifest digests."""
    files = files or {"rows.json": digest(rows), "summary.json": digest(summary)}
    manifest = {"schema": schema, "files": files, "cohort_sha256": "abc"}
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("manifest.json", json.dumps(manifest))
        archive.writestr("rows.json", json.dumps(rows))
        archive.writestr("summary.json", json.dumps(summary))
        for name, body in (extra or {}).items():
            archive.writestr(name, body)
    return path


def run_cell(tmp_path, archive, monkeypatch=None):
    """Run the shipped cell with SOURCE and RESTORE pointed at the test's own paths."""
    source = CELL.read_text()
    for old, new in (
        ("pathlib.Path('/kaggle/input/wam-mit-export.zip')", f"pathlib.Path({str(archive)!r})"),
        ("pathlib.Path('/kaggle/working/restored')", f"pathlib.Path({str(tmp_path / 'restored')!r})"),
        ("pathlib.Path('/kaggle/input').rglob", f"pathlib.Path({str(tmp_path)!r}).rglob"),
    ):
        assert source.count(old) == 1, f"anchor changed in the cell: {old}"
        source = source.replace(old, new)
    script = tmp_path / "restore.py"
    script.write_text(source)
    return subprocess.run([sys.executable, str(script)], capture_output=True, text=True)


class TestHappyPath:
    def test_restores_a_verified_wam_export(self, tmp_path):
        result = run_cell(tmp_path, build(tmp_path / "a.zip", [WAM_ROW], SUMMARY))
        assert result.returncode == 0, result.stderr
        restored = tmp_path / "restored"
        assert json.loads((restored / "rows.json").read_text()) == [WAM_ROW]
        assert json.loads((restored / "summary.json").read_text()) == SUMMARY
        assert "verified rows.json" in result.stdout

    def test_restores_a_verified_multiscale_export(self, tmp_path):
        result = run_cell(tmp_path, build(
            tmp_path / "m.zip", [M1_ROW], M1_SUMMARY,
            schema="multiscale-edits-v3-export-v1"))
        assert result.returncode == 0, result.stderr
        assert json.loads((tmp_path / "restored" / "rows.json").read_text()) == [M1_ROW]


class TestRefusesToTrustTheArchive:
    """Each of these is a run that must stop rather than produce a plausible number."""

    def test_digest_mismatch_is_fatal(self, tmp_path):
        files = {"rows.json": "0" * 64, "summary.json": digest(SUMMARY)}
        result = run_cell(tmp_path, build(tmp_path / "b.zip", [WAM_ROW], SUMMARY, files))
        assert result.returncode != 0
        assert "sha256" in result.stderr and "Do not analyse it" in result.stderr

    def test_missing_manifest_is_fatal(self, tmp_path):
        archive = tmp_path / "c.zip"
        with zipfile.ZipFile(archive, "w") as handle:
            handle.writestr("rows.json", json.dumps([WAM_ROW]))
        result = run_cell(tmp_path, archive)
        assert result.returncode != 0
        assert "manifest.json is missing" in result.stderr

    def test_manifest_naming_an_absent_member_is_fatal(self, tmp_path):
        files = {"rows.json": digest([WAM_ROW]), "summary.json": digest(SUMMARY),
                 "absent.json": "e" * 64}
        result = run_cell(tmp_path, build(tmp_path / "d.zip", [WAM_ROW], SUMMARY, files))
        assert result.returncode != 0
        assert "does not contain it" in result.stderr

    def test_path_traversal_writes_nothing_outside_the_target(self, tmp_path):
        """A zip is untrusted input, so only plain filenames may be written."""
        files = {"../../evil.json": hashlib.sha256(b"x").hexdigest()}
        archive = build(tmp_path / "e.zip", [WAM_ROW], SUMMARY, files,
                        extra={"../../evil.json": "x"})
        result = run_cell(tmp_path, archive)
        assert result.returncode != 0
        assert "not a plain filename" in result.stderr
        assert not (tmp_path.parent / "evil.json").exists()
        assert not Path("/tmp/evil.json").exists()

    def test_renamed_row_field_is_fatal(self, tmp_path):
        """The M1 crash in miniature: the reader must name the fields it needs."""
        renamed = {k: v for k, v in WAM_ROW.items() if k != "intact_bit_accuracy"}
        result = run_cell(tmp_path, build(tmp_path / "f.zip", [renamed], SUMMARY))
        assert result.returncode != 0
        assert "missing" in result.stderr and "intact_bit_accuracy" in result.stderr

    def test_renamed_case_field_is_fatal(self, tmp_path):
        """A nested case that lost a key must stop the load, not average over None."""
        broken = json.loads(json.dumps(WAM_CASES))
        del broken["jpeg70"]["auc"]
        row = dict(WAM_ROW, cases=broken)
        result = run_cell(tmp_path, build(tmp_path / "f2.zip", [row], SUMMARY))
        assert result.returncode != 0
        assert "jpeg70" in result.stderr and "auc" in result.stderr

    def test_a_collapsed_case_battery_is_fatal(self, tmp_path):
        """Reproduces the real defect: copy32 in two families, one key survives."""
        collapsed = {k: v for k, v in WAM_CASES.items()
                     if k != "copy32"}          # classic_tamper gone
        row = dict(WAM_ROW, cases=collapsed)
        result = run_cell(tmp_path, build(tmp_path / "f3.zip", [row], SUMMARY))
        assert result.returncode != 0
        assert "classic_tamper" in result.stderr and "overwritten" in result.stderr

    def test_recorded_violations_are_fatal(self, tmp_path):
        violated = dict(SUMMARY, invariant_violations=3)
        result = run_cell(tmp_path, build(tmp_path / "g.zip", [WAM_ROW], violated))
        assert result.returncode != 0
        assert "invariant violation" in result.stderr

    def test_empty_rows_are_fatal(self, tmp_path):
        result = run_cell(tmp_path, build(tmp_path / "h.zip", [], SUMMARY))
        assert result.returncode != 0
        assert "non-empty list" in result.stderr

    def test_unknown_schema_is_fatal(self, tmp_path):
        result = run_cell(tmp_path, build(tmp_path / "i.zip", [WAM_ROW], SUMMARY,
                                          schema="something-else-v9"))
        assert result.returncode != 0
        assert "unrecognised export schema" in result.stderr


def test_cell_still_targets_the_documented_paths():
    """The substitutions in these tests must keep matching the shipped anchors."""
    source = CELL.read_text()
    assert "pathlib.Path('/kaggle/input/wam-mit-export.zip')" in source
    assert "pathlib.Path('/kaggle/working/restored')" in source
    assert "files.upload()" in source, "the direct-upload fallback must stay documented"


class TestReturnedExportsArePinned:
    """The digest generator must reproduce from the committed returns, and detect loss.

    These files are evidence, so they are checked rather than trusted: a regenerated
    digest that differs from the committed one means a returned file changed under us.
    """

    def test_digest_regenerates_from_the_committed_returns(self, tmp_path):
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "summarise_returns", ROOT / "scripts" / "summarise_returned_exports.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        fresh = module.build()
        committed = json.loads(
            (ROOT / "deliverables" / "verification-evidence" / "kaggle-returns-2026-12-07"
             / "digest.json").read_text())
        assert fresh == committed, "regenerate with scripts/summarise_returned_exports.py"

    def test_the_m1_sweep_is_six_distinct_ascending_conditions(self):
        digest = json.loads(
            (ROOT / "deliverables" / "verification-evidence" / "kaggle-returns-2026-12-07"
             / "digest.json").read_text())
        conditions = digest["multiscale_edits_v3"]["conditions"]
        assert len(conditions) == 6
        tiles = {name: body["tile_counts"] for name, body in conditions.items()}
        assert len({tuple(v) for v in tiles.values()}) == 6, "conditions collapsed"
        assert max(tiles["copy16"]) < min(tiles["copy32"]) < max(tiles["copy32"]) < min(
            tiles["copy64"]) < max(tiles["copy64"]) < min(tiles["copy80"])

    def test_the_abstention_rule_has_no_breaks_in_the_returned_rows(self):
        digest = json.loads(
            (ROOT / "deliverables" / "verification-evidence" / "kaggle-returns-2026-12-07"
             / "digest.json").read_text())
        m1 = digest["multiscale_edits_v3"]
        assert m1["abstention_rule_audited_rows"] == 2500
        assert m1["abstention_rule_breaks"] == 0

    def test_the_returned_wam_export_is_recorded_as_missing_classic_tamper(self):
        """The pre-fix export lost a family. The digest must keep saying so.

        If this test starts failing because the family reappeared, that means a fixed
        export replaced the old one: re-pin ARCHIVES and regenerate, do not delete the
        check.
        """
        digest = json.loads(
            (ROOT / "deliverables" / "verification-evidence" / "kaggle-returns-2026-12-07"
             / "digest.json").read_text())
        families = digest["wam_mit_validation"]["families"]
        assert "classic_tamper" not in families
        assert digest["wam_mit_validation"]["case_entries_per_image"] == [14]

    def test_the_2026_12_09_digest_regenerates_with_the_fixed_battery(self):
        """The re-run after fix dfc6f98 must digest with all four families present.

        If this test starts failing, the committed digest no longer matches the
        committed rows: regenerate with
        `python scripts/summarise_returned_exports.py --returns \
        deliverables/verification-evidence/kaggle-returns-2026-12-09 --archives ...`
        and do not delete the check.
        """
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "summarise_returns", ROOT / "scripts" / "summarise_returned_exports.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        fresh = module.build(ROOT / "deliverables" / "verification-evidence" /
                             "kaggle-returns-2026-12-09",
                             {"m1": "615ab666f61a310bee31744a2dbf0732905b3b9d876917f3b9ae4849c12886ff",
                              "wam": "8ee4cb4c6a9f8d38cb0f4601302b87675db1ccdd5433cde7ef998b5b739e2079"})
        committed = json.loads(
            (ROOT / "deliverables" / "verification-evidence" / "kaggle-returns-2026-12-09"
             / "digest.json").read_text())
        assert fresh == committed, "regenerate the 2026-12-09 digest"
        assert fresh["wam_mit_validation"]["case_entries_per_image"] == [15]
        assert "classic_tamper" in fresh["wam_mit_validation"]["families"]
        assert fresh["multiscale_edits_v3"]["abstention_rule_breaks"] == 0


def test_generated_tables_have_matching_column_counts():
    """A cell/column mismatch is fatal to pdfLaTeX and invisible to every estimator.

    The first version of tables/multiscale.tex had eight cells in a seven-column
    tabular. `check_page_budget.py` happily counted it (it estimates area from row and
    column counts) and `check_paper_sources.py` passed; only a real compile died, with
    'Extra alignment tab has been changed to \\cr' and no PDF. This test is the cheap
    stand-in so a compile is never the first thing to notice.
    """
    import re
    for name in ("multiscale", "wam"):
        table = (ROOT / "paper" / "tables" / f"{name}.tex").read_text()
        spec = re.search(r"\\begin\{tabular\}\{([^}]*)\}", table)
        assert spec, f"{name}: no tabular"
        ncols = len(re.findall(r"[lcr]", spec.group(1).replace("|", "")))
        for number, line in enumerate(table.splitlines(), 1):
            if "&" not in line or line.strip().startswith("\\cmidrule"):
                continue
            spans = sum(int(m) - 1 for m in re.findall(r"\\multicolumn\{(\d+)\}", line))
            cells = line.count("&") + 1 + spans
            assert cells == ncols, (f"{name}.tex line {number}: {cells} cells in a "
                                    f"{ncols}-column tabular: {line[:70]}")


def test_the_tables_come_from_the_digest_not_from_typing():
    """Regenerating must reproduce the committed tables exactly."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "multiscale_wam_tables", ROOT / "scripts" / "build_multiscale_wam_tables.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    for name, body in module.build().items():
        committed = (ROOT / "paper" / "tables" / name).read_text()
        assert committed == body, f"{name} is stale; rerun build_multiscale_wam_tables.py"
