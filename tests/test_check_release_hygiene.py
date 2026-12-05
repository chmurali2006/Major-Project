"""Gate A: the release hygiene checker must fail on planted violations.

The real-repository assertion is the gate itself: if a medical pixel, a weight
file, a key, an archive or a photo-bearing figure is ever tracked again, this test
goes red before the next release does.
"""
import importlib.util
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "check_release_hygiene", ROOT / "scripts" / "check_release_hygiene.py"
)
CHECK = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CHECK)


def git_repo(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "t"], cwd=tmp_path, check=True)
    return tmp_path


def commit_all(repo):
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-qm", "fixture"], cwd=repo, check=True)


def write_compliance(repo):
    (repo / "LICENSE").write_text("MIT\n")
    (repo / "deliverables").mkdir(exist_ok=True)
    (repo / "deliverables/LICENSE_COMPLIANCE.md").write_text("attribution\n")


def test_real_repository_passes_every_gate():
    report = CHECK.audit(ROOT)
    assert report["findings"] == [], report["findings"]
    assert set(report["gates"].values()) == {"pass"}


def test_planted_medical_pixel_weights_and_archive_are_caught(tmp_path):
    repo = git_repo(tmp_path)
    write_compliance(repo)
    (repo / "image.jpg").write_bytes(b"\xff\xd8\xff\xe0not-a-real-jpeg")
    (repo / "model.pth").write_bytes(b"weights")
    import zipfile

    with zipfile.ZipFile(repo / "bundle.zip", "w") as archive:
        archive.writestr("seed/weights.pt", b"x")
    (repo / "key.pem").write_text("dummy")
    commit_all(repo)
    report = CHECK.audit(repo)
    gates = {finding["gate"] for finding in report["findings"]}
    paths = {finding["path"] for finding in report["findings"]}
    assert "forbidden_suffix" in gates
    assert {"image.jpg", "model.pth", "bundle.zip", "key.pem"} <= paths
    assert "archive_member" in gates


def test_photo_palette_figure_is_caught_and_chart_is_not(tmp_path):
    repo = git_repo(tmp_path)
    write_compliance(repo)
    import numpy as np
    from PIL import Image

    # 256x256 of uniform noise exceeds the 20,000-colour photographic threshold.
    photo = np.random.default_rng(1).integers(0, 256, (256, 256, 3), dtype=np.uint8)
    Image.fromarray(photo).save(repo / "photo.png")
    chart = np.zeros((128, 128, 3), dtype=np.uint8)
    chart[:, :64] = (31, 90, 148)
    chart[:, 64:] = (255, 255, 255)
    Image.fromarray(chart).save(repo / "chart.png")
    commit_all(repo)
    findings = {f["path"]: f["gate"] for f in CHECK.audit(repo)["findings"]}
    assert findings.get("photo.png") == "raster_probable_photograph"
    assert "chart.png" not in findings


def test_missing_compliance_file_and_retired_draft_are_caught(tmp_path):
    repo = git_repo(tmp_path)
    (repo / "deliverables").mkdir()
    (repo / "deliverables/ISBI2027_ABSTRACT_DRAFT_AND_VENUE_FIT.md").write_text("retired\n")
    commit_all(repo)
    gates = {f["gate"] for f in CHECK.audit(repo)["findings"]}
    assert "missing_compliance_file" in gates
    assert "retired_venue_draft" in gates


def test_private_key_block_is_caught(tmp_path):
    repo = git_repo(tmp_path)
    write_compliance(repo)
    marker = "-" * 5
    (repo / "leak.txt").write_text(marker + "BEGIN RSA " + "PRIVATE" + " KEY" + marker + "\n")
    commit_all(repo)
    gates = {f["gate"] for f in CHECK.audit(repo)["findings"]}
    assert "private_key_material" in gates


def test_paper_sources_and_release_artifacts_are_consistent():
    """The manuscript must stay in sync with generated tables and figures."""
    import json

    check = subprocess.run(
        [pytest.importorskip("sys").executable, str(ROOT / "scripts/check_paper_sources.py")],
        capture_output=True, text=True)
    assert check.returncode == 0, check.stdout + check.stderr
    report = json.loads(check.stdout)
    assert report["status"] == "pass"
    assert (ROOT / "paper/figures/capacity_latency.pdf").is_file()
    assert (ROOT / "deliverables/track_a_capacity_latency_figure.svg").is_file()
