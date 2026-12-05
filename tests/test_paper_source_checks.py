"""Tests for the manuscript checks that stand in for a TeX build.

Each test plants a defect in a temporary copy of ``paper/`` and asserts that the
corresponding check fires. A check that never fails is worse than no check, so the
mutations matter more than the happy path.
"""
from __future__ import annotations

import importlib.util
import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load_checker():
    spec = importlib.util.spec_from_file_location("cps", ROOT / "scripts/check_paper_sources.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture()
def sandbox(tmp_path, monkeypatch):
    """A throwaway copy of paper/ that the checker will read instead of the real one."""
    copy = tmp_path / "paper"
    shutil.copytree(ROOT / "paper", copy)
    checker = load_checker()
    monkeypatch.setattr(checker, "PAPER", copy)
    checker.check_bibliography_verified.__globals__["PAPER"] = copy
    return checker, copy


class TestBibliographyGate:
    def test_placeholder_author_list_is_rejected(self, sandbox):
        checker, paper = sandbox
        bib = paper / "references.bib"
        bib.write_text(bib.read_text().replace(
            "author  = {Ouda, Osama},",
            "author  = {{Author list requires verification}},"))
        problems = checker.check_bibliography_verified()
        assert any("requires verification" in p for p in problems)

    def test_entry_without_year_is_rejected(self, sandbox):
        checker, paper = sandbox
        bib = paper / "references.bib"
        bib.write_text(bib.read_text().replace(
            "  pages   = {7},\n  year    = {2026},\n", "  pages   = {7},\n", 1))
        assert any("year" in p for p in checker.check_bibliography_verified())

    def test_real_bibliography_passes(self):
        checker = load_checker()
        assert checker.check_bibliography_verified() == []

    def test_et_al_shortcut_is_rejected(self, sandbox):
        checker, paper = sandbox
        bib = paper / "references.bib"
        bib.write_text(bib.read_text().replace(
            "author    = {Yeung, Minerva M. and Mintzer, Frederick C.},",
            "author    = {Yeung, Minerva M. and others},", 1))
        assert any("author list" in p for p in checker.check_bibliography_verified())


class TestAnonymityGate:
    def test_real_modules_are_anonymous(self):
        checker = load_checker()
        assert checker.check_anonymity() == []

    def test_institution_leak_is_rejected(self, sandbox):
        checker, paper = sandbox
        target = paper / "04_results.tex"
        target.write_text(target.read_text() + "\nWe thank Example University for access.\n")
        problems = checker.check_anonymity()
        assert any("institution" in p for p in problems)

    def test_repository_url_leak_is_rejected(self, sandbox):
        checker, paper = sandbox
        target = paper / "01_introduction.tex"
        target.write_text(target.read_text() + "\nCode: github.com/someone/repo\n")
        assert any("repository URL" in p for p in checker.check_anonymity())

    def test_acknowledgement_section_is_rejected(self, sandbox):
        checker, paper = sandbox
        target = paper / "06_conclusion.tex"
        target.write_text(target.read_text() + "\n\\section*{Acknowledgments}\nThanks.\n")
        assert any("acknowledgement" in p for p in checker.check_anonymity())

    def test_commented_out_leak_is_allowed(self, sandbox):
        """A LaTeX comment does not reach the PDF, so it is not a leak."""
        checker, paper = sandbox
        target = paper / "04_results.tex"
        target.write_text("% see github.com/example and Example University\n" + target.read_text())
        assert checker.check_anonymity() == []

    def test_doi_urls_are_not_flagged(self, sandbox):
        checker, paper = sandbox
        target = paper / "02_related_work.tex"
        target.write_text(target.read_text() + "\nSee https://doi.org/10.1109/CVPR52733.2024.01137.\n")
        assert checker.check_anonymity() == []


class TestEndToEnd:
    def test_committed_paper_passes_every_check(self):
        checker = load_checker()
        assert checker.check_modules() == []
        problems, _ = checker.check_references()
        assert problems == []
        assert checker.check_bibliography_verified() == []
        assert checker.check_anonymity() == []

    def test_checker_script_exits_zero_on_real_tree(self):
        import subprocess
        import sys
        result = subprocess.run([sys.executable, "scripts/check_paper_sources.py"],
                                cwd=ROOT, capture_output=True, text=True)
        assert result.returncode == 0, result.stdout
        assert '"status": "pass"' in result.stdout
