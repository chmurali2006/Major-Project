"""The M1 size sweep only exists if the six labelled conditions are six edits.

The first real M1 run produced, for every image, six groups of rows carrying six
different ``case`` labels and six identical sets of numbers. The cause was a single
omitted argument: ``E.operator`` picks the condition from the seed when the name is
``None``, and the runner's seed is a function of the image index alone, so all six
labels resolved to the same operator. Nothing in the run flagged it; the sweep that the
notebook exists to measure had not happened, and it took 2.1 hours to report nothing.

These tests replay that bug rather than describe it. The runner is executed end to end on
a two-image synthetic preparation, once as shipped and once with ``E.operator`` wrapped so
that it ignores the condition name -- which is precisely what omitting the argument did.
The first run must show six distinct edits and zero violations; the second must show
violations. A guard that cannot fail on the bug it was written for is not a guard.
"""
import hashlib
import importlib.util
import json

import numpy as np
import pytest
from PIL import Image

from src import multiscale_edits as E

ROOT_SPEC = importlib.util.spec_from_file_location(
    "m1_experiment", "scripts/experiment_multiscale_edits_v3.py")
M1 = importlib.util.module_from_spec(ROOT_SPEC)
ROOT_SPEC.loader.exec_module(M1)


def _build_preparation(tmp_path, images=2):
    """Write a preparation + cohort pair that satisfies every frozen-manifest guard.

    The guards are checked against module-level constants, so the constants are
    re-pinned to the tiny synthetic cohort *after* the files are written. That keeps the
    real guards in force (they are the thing under test) while letting them accept a
    cohort small enough to run in a test.
    """
    preparation = tmp_path / "prep"
    (preparation / "prepared").mkdir(parents=True)
    rng = np.random.default_rng(0)
    rows = []
    for index in range(images):
        image_id = f"ISIC_{index:07d}"
        rgb = rng.integers(0, 255, (512, 512, 3), dtype=np.uint8)
        Image.fromarray(rgb).save(preparation / "prepared" / f"{image_id}.png")
        rows.append({
            "image_id": image_id,
            "split": "validation",
            "prepared_rgb_sha256": hashlib.sha256(rgb.tobytes()).hexdigest(),
        })
    cohort = tmp_path / "cohort.json"
    cohort.write_text(json.dumps({"selected": rows}))
    digest = hashlib.sha256(cohort.read_bytes()).hexdigest()
    (preparation / "preparation.json").write_text(json.dumps({
        "cohort_sha256": digest,
        "ready_for_validation": True,
        "authorization_attestations": {
            "source_image_license_reviewed": True,
            "validation_preparation_authorized": True,
        },
        "selected": rows,
    }))
    return preparation, cohort, digest


def _run(tmp_path, monkeypatch, images=2):
    preparation, cohort, digest = _build_preparation(tmp_path, images)
    monkeypatch.setattr(M1, "FIXED_COHORT_SHA256", digest)
    monkeypatch.setattr(M1, "FIXED_SPLIT_COUNTS", {"train": 0, "validation": images,
                                                   "test": 0})
    monkeypatch.setattr(M1, "FIXED_IMAGES", images)
    out = tmp_path / "out"
    summary = M1.run(preparation, cohort, out, authorization={
        "source_image_license_reviewed": True,
        "validation_run_authorized": True,
    })
    return summary, json.loads((out / "rows.json").read_text())


def _tiles_by_case(rows, image_index=0, method="full4"):
    """The tile count each condition produced on one image, under one config."""
    return {row["case"]: row["changed_tiles_4px"] for row in rows
            if row["index"] == image_index and row["method"] == method}


class TestShippedRunner:
    def test_emits_one_row_per_image_case_and_config(self, tmp_path, monkeypatch):
        summary, rows = _run(tmp_path, monkeypatch)
        assert len(rows) == 2 * len(M1.CASES) * len(M1.CONFIGS)
        assert summary["invariant_violations"] == 0, summary["violation_details"]

    def test_six_conditions_change_six_different_amounts(self, tmp_path, monkeypatch):
        """The measured result of the fix: copy16 and copy80 cannot agree."""
        _, rows = _run(tmp_path, monkeypatch)
        tiles = _tiles_by_case(rows)
        assert len(tiles) == len(M1.CASES)
        assert len(set(tiles.values())) == len(tiles), tiles
        # The ordering is the scientific claim (bigger edit, more tiles), so pin it.
        assert tiles["copy16"] < tiles["copy32"] < tiles["copy64"] < tiles["copy80"]

    def test_row_schema_is_what_the_notebook_reads(self, tmp_path, monkeypatch):
        """The 2.1-hour crash was a summary cell reading keys the runner never wrote."""
        _, rows = _run(tmp_path, monkeypatch)
        assert set(rows[0]) == {
            "image_id", "index", "case", "method", "operator_seed", "abstained",
            "operator_parameters", "changed_tiles_4px", "evidence_bytes", "verdict",
            "fine_map", "pixel_iou", "missed_pixels", "extra_pixels",
        }


class TestReintroducedCollapseIsCaught:
    def test_invariant_fires_when_the_condition_name_stops_reaching_the_operator(
            self, tmp_path, monkeypatch):
        """Replay the shipped bug: dispatch from the seed, ignore the label.

        Both invariants exist for this exact failure. The pixel-identity check should
        fire; if it silently passed, the run would again report six conditions that are
        one condition, which is the worst outcome available here.
        """
        real = E.operator

        def collapsed(rgb, seed, name=None):
            return real(rgb, seed)          # the omitted argument, replayed

        monkeypatch.setattr(E, "operator", collapsed)
        summary, rows = _run(tmp_path, monkeypatch)
        assert summary["invariant_violations"] > 0
        reasons = " ".join(entry["reason"] for entry in summary["violation_details"])
        assert "identical pixels" in reasons
        # And the numbers are indistinguishable, which is what made it invisible.
        tiles = _tiles_by_case(rows)
        assert len(set(tiles.values())) == 1, tiles

    def test_identical_tile_counts_across_conditions_are_flagged(self, tmp_path,
                                                                monkeypatch):
        """The weaker signal: labels differ, every condition reports the same count.

        A fixed-size square legitimately repeats a tile count *across images*; a 16x16
        copy is 20 tiles on every 512-pixel image. What must never repeat is the count
        *across conditions*, so this check is scoped to the cross-condition case.
        """
        collapsed = {case: {20} for case in M1.CASES}
        found = M1.dispatch_violations(collapsed, {})
        assert len(found) == 1
        assert "identical set of tile counts" in found[0]["reason"]

        # The same count repeated *across images* is legitimate and must stay silent:
        # a 16x16 copy is 20 tiles on every image, so {20, 20} is two images, not a bug.
        honest = {"copy16": {20}, "copy32": {72}, "copy64": {289}}
        honest_windows = {"copy16": {20, 20}, "copy32": {72, 72}, "copy64": {289, 289}}
        assert M1.dispatch_violations(honest, {}) == []
        assert M1.dispatch_violations(honest_windows, {}) == []


class TestAbstainedIsBudgetScoped:
    """Only ``bounded289`` has a tile budget, so only there can an empty map be a refusal.

    The runner originally wrote ``"abstained": not fine`` for every configuration. On
    ``full4``..``full32`` there is no budget at all, so an empty fine map means the
    decoder localised nothing over the whole image -- a miss. Reporting it as an
    abstention would let a decoder that never localises anything be published as a
    well-calibrated one that knows when to decline.
    """

    def test_budgetless_configs_never_report_an_abstention(self, tmp_path, monkeypatch):
        _, rows = _run(tmp_path, monkeypatch)
        budgetless = [r for r in rows if r["method"] != "bounded289"]
        assert budgetless
        assert not any(r["abstained"] for r in budgetless)
        # Every row without a fine map on those configs is a miss, and is counted as one.
        assert all(r["fine_map"] for r in budgetless)

    def test_bounded289_may_abstain_and_does_so_above_the_budget(self, tmp_path,
                                                               monkeypatch):
        _, rows = _run(tmp_path, monkeypatch)
        bounded = [r for r in rows if r["method"] == "bounded289"]
        assert bounded
        for row in bounded:
            if row["changed_tiles_4px"] > 289 and row["case"] != "ellipse_inpaint":
                assert row["abstained"], row
            if row["abstained"]:
                assert not row["fine_map"]


class _NeverLocalises:
    """A config whose verifier reports no failed tile on any image.

    Needed because a real run on a small cohort answers everywhere, so the two tests
    above cannot tell a budget-scoped ``abstained`` from an unscoped one -- they passed
    against the injected bug, which makes them decorative. This stub forces the case they
    exist to pin: a decoder that returns nothing on a configuration that has no budget.
    """
    class _Verdict:
        verdict = "no_localisation"
        failed_blocks = None

    @staticmethod
    def sign(rgb, key, index, block, *args, **kwargs):
        return b"evidence"

    @classmethod
    def verify(cls, received, evidence, public_key, index, block, *args, **kwargs):
        return cls._Verdict()


class TestBudgetlessMissIsNotAnAbstention:
    def test_a_never_localising_config_is_recorded_as_a_miss(self, tmp_path, monkeypatch):
        """The defect, made reachable: no budget, no map, and it must not say 'abstained'."""
        monkeypatch.setattr(M1, "CONFIGS", (("full4", _NeverLocalises, 4, 4, None),))
        _, rows = _run(tmp_path, monkeypatch)
        assert rows
        for row in rows:
            assert row["fine_map"] is False
            assert row["abstained"] is False, (
                "full4 has no tile budget, so an empty map is a miss; calling it an "
                "abstention flatters the decoder")
            assert row["pixel_iou"] is None and row["missed_pixels"] is None
