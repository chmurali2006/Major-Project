"""Tests for the manuscript's anti-contradiction rule and the per-venue compiler.

Two things are locked here, both of which were live defects in this paper:

* the prose may not deny an outcome for a configuration that ``tables/bytes.tex``
  reports as measured -- that contradiction survived several revisions precisely
  because the old checker only verified that quoted numbers were *present*;
* the compiler's variant generator must actually rewrite the preamble and the author
  block, since a silently-stripped author block would compile but submit blind.
"""
from __future__ import annotations

import importlib.util
import re
from pathlib import Path

import pathlib

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str, relative: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


sources = _load("check_paper_sources", "scripts/check_paper_sources.py")
compiler = _load("compile_paper", "scripts/compile_paper.py")


class TestStripComments:
    """An escaped percent is content, not a comment delimiter."""

    def test_keeps_a_text_line_containing_an_escaped_percent(self):
        line = r"a 96.45\,\% reduction against \cfg{full4}."
        assert sources.strip_comments(line).strip() == line.strip()

    def test_strips_a_real_trailing_comment(self):
        assert sources.strip_comments(r"text % a note").strip() == "text"

    def test_drops_a_whole_line_comment(self):
        assert sources.strip_comments("% only a comment").strip() == ""

    def test_a_comment_after_an_escaped_percent_is_still_a_comment(self):
        # \\% is a literal percent; the second % opens the comment.
        assert sources.strip_comments(r"50\% done % real comment").strip() == r"50\% done"


class TestMeasuredAgreement:
    """The rule that must fail when prose contradicts the generated table."""

    def test_current_manuscript_passes(self):
        assert sources.check_measured_claims_agree_with_tables() == []

    def test_table_marks_five_measured_and_three_wire_only(self):
        measured, unmeasured = set(), set()
        for name, status in sources.MEASURED_ROW.findall(
                sources.read(sources.PAPER / "tables" / "bytes.tex")):
            (measured if status == "yes" else unmeasured).add(name)
        assert measured == {"full4", "full8", "full16", "full32", "bounded289"}
        assert unmeasured == {"bounded64", "bounded128", "bounded320"}

    @pytest.mark.parametrize("sentence", [
        r"\cfg{full16} and \cfg{full32} appear because their byte counts follow from"
        r" Equation~\eqref{eq:full}, not because a validation outcome exists for them.",
        r"\cfg{full32} is reported by closed-form accounting and has no runner executes them.",
    ])
    def test_a_denial_for_a_measured_config_is_caught(self, sentence, tmp_path, monkeypatch):
        """The regression this rule exists for, replayed on a synthetic module."""
        paper = tmp_path / "paper"
        (paper / "tables").mkdir(parents=True)
        (paper / "tables" / "bytes.tex").write_text(
            sources.read(sources.PAPER / "tables" / "bytes.tex"), encoding="utf-8")
        (paper / "01_introduction.tex").write_text(sentence + "\n", encoding="utf-8")
        monkeypatch.setattr(sources, "PAPER", paper)
        problems = sources.check_measured_claims_agree_with_tables()
        assert problems, "a denial attached to a measured configuration must fail"
        assert any("full16" in item or "full32" in item for item in problems)

    def test_correct_prose_naming_all_eight_is_not_flagged(self, tmp_path, monkeypatch):
        paper = tmp_path / "paper"
        (paper / "tables").mkdir(parents=True)
        (paper / "tables" / "bytes.tex").write_text(
            sources.read(sources.PAPER / "tables" / "bytes.tex"), encoding="utf-8")
        (paper / "04_results.tex").write_text(
            r"The five executed configurations -- \cfg{full4}, \cfg{full8}, "
            r"\cfg{full16}, \cfg{full32} and \cfg{bounded289} -- carry outcomes; "
            r"\cfg{bounded64}, \cfg{bounded128} and \cfg{bounded320} are sizes only, "
            r"because no runner executes them." + "\n", encoding="utf-8")
        monkeypatch.setattr(sources, "PAPER", paper)
        assert sources.check_measured_claims_agree_with_tables() == []


class TestVenueVariants:
    """The compiler must emit a portable preamble and keep the author block."""

    @pytest.mark.parametrize("venue", ["ieee", "acm", "lncs"])
    def test_variant_rewrites_class_style_and_author(self, venue, tmp_path):
        target = tmp_path / venue
        target.mkdir()
        text = compiler.build_variant(target, venue).read_text(encoding="utf-8")
        assert compiler.CLASSES[venue]["documentclass"] in text
        # The article class and the authblk-only author syntax must be gone.
        assert r"\documentclass[10pt]{article}" not in text
        assert r"\affil[1]" not in text
        assert "Author One" in text
        assert compiler.CLASSES[venue]["bibliographystyle"] in text
        # Everything the body needs must be present.
        assert r"\newcommand{\cfg}" in text
        assert r"\maketitle" in text
        # acmart inlines the abstract above \maketitle; the others \input it after.
        assert (r"\input{00_abstract}" in text) or (r"\begin{abstract}" in text), venue

    @pytest.mark.parametrize("venue", ["ieee", "acm", "lncs"])
    def test_variant_copies_every_module_and_figure(self, venue, tmp_path):
        target = tmp_path / venue
        target.mkdir()
        compiler.build_variant(target, venue)
        modules = {path.name for path in sources.PAPER.glob("*.tex")}
        assert modules <= {path.name for path in target.glob("*.tex")}
        assert (target / "references.bib").is_file()
        assert (target / "figures" / "bytes_vs_iou.pdf").is_file()
        assert (target / "tables" / "bytes.tex").is_file()

    def test_no_engine_is_reported_not_faked(self, monkeypatch, capsys):
        monkeypatch.setattr(compiler, "engine", lambda: None)
        monkeypatch.setattr(compiler.sys, "argv", ["compile_paper.py", "--class", "ieee"])
        assert compiler.main() == 127
        assert "no-engine" in capsys.readouterr().out


class TestParetoFigure:
    """Figure 2 is generated from the committed CSVs, so it cannot drift from them."""

    def test_panel_c_reads_all_five_measured_configurations(self):
        figure = _load("figure", "scripts/build_track_a_conference_figure.py")
        svg = figure.pareto_panel().read_text(encoding="utf-8")
        for name in ("full4", "full8", "full16", "full32", "bounded289"):
            assert name in svg, f"{name} missing from the Pareto figure"
        # The headline numbers must appear verbatim, not be re-derived by hand.
        assert "0.8373" in svg and "0.2641" in svg
        assert "18,620" in svg and "8,282" in svg

class TestUnitMacrosAreDefined:
    """A missing \\DeclareSIUnit is invisible until an engine tries to build the PDF.

    The manuscript used \\SI{..}{\\byte} thirty times with no declaration anywhere,
    and every venue failed to compile. These tests make that a fast, local failure
    instead of a slow CI one.
    """

    def test_checker_reports_missing_unit_declaration(self, tmp_path, monkeypatch):
        import scripts.check_paper_sources as cps

        paper = tmp_path / "paper"
        (paper / "tables").mkdir(parents=True)
        (paper / "main.tex").write_text(
            "\\documentclass{article}\n\\usepackage{siunitx}\n"
            "\\begin{document}\\SI{42}{\\byte}\\end{document}\n",
            encoding="utf-8")
        monkeypatch.setattr(cps, "PAPER", paper)
        problems = cps.check_unit_macros_defined()
        assert any("byte" in item for item in problems), problems

    def test_checker_accepts_a_declared_unit(self, tmp_path, monkeypatch):
        import scripts.check_paper_sources as cps

        paper = tmp_path / "paper"
        (paper / "tables").mkdir(parents=True)
        (paper / "main.tex").write_text(
            "\\documentclass{article}\n\\usepackage{siunitx}\n"
            "\\DeclareSIUnit\\byte{B}\n"
            "\\begin{document}\\SI{42}{\\byte}\\end{document}\n",
            encoding="utf-8")
        monkeypatch.setattr(cps, "PAPER", paper)
        assert cps.check_unit_macros_defined() == []

    def test_committed_manuscript_declares_every_unit_it_uses(self):
        import scripts.check_paper_sources as cps

        assert cps.check_unit_macros_defined() == []

    def test_generated_venue_preambles_declare_byte(self):
        """compile_paper.py writes its own preamble, so it must repeat the declaration."""
        import scripts.compile_paper as cp

        for name, spec in cp.CLASSES.items():
            built = cp.preamble(spec)
            assert "DeclareSIUnit\\byte" in built, f"{name} preamble omits \\byte"
            assert "SIunitx" in built or "siunitx" in built, f"{name} preamble omits siunitx"

class TestVenueVariantsBuild:
    """Structural preconditions for the per-venue trees.

    Neither of these can be caught by compiling here -- there is no engine -- and
    both were found only after CI failed on all three venues and then on acm alone.
    They are cheap source-level assertions, so they belong in the suite.
    """

    def _variant(self, tmp_path, venue):
        import scripts.compile_paper as cp
        target = tmp_path / venue
        cp.build_variant(target, venue)
        return (target / "main.tex").read_text(encoding="utf-8")

    def test_acm_title_has_no_line_break(self, tmp_path):
        """acmart errors on a line break in \\title; IEEEtran and llncs allow it."""
        text = self._variant(tmp_path, "acm")
        title = text[text.index("\\title{"):text.index("\\date")]
        assert "\\\\" not in title, title

    def test_ieee_title_keeps_its_line_break(self, tmp_path):
        text = self._variant(tmp_path, "ieee")
        title = text[text.index("\\title{"):text.index("\\date")]
        assert "\\\\" in title

    def test_acm_affiliations_carry_city_and_country(self, tmp_path):
        """acmart hard-errors without them, so an anonymised block must still supply them."""
        text = self._variant(tmp_path, "acm")
        affiliations = text.count("\\affiliation{")
        assert affiliations == 2, affiliations
        assert text.count("\\city{") == affiliations
        assert text.count("\\country{") == affiliations

    def test_acm_abstract_precedes_maketitle(self, tmp_path):
        """acmart errors on \\begin{abstract} after \\maketitle, which article allows."""
        text = self._variant(tmp_path, "acm")
        assert text.count(r"\begin{abstract}") == 1
        assert text.index(r"\begin{abstract}") < text.index(r"\maketitle")
        assert r"\input{00_abstract}" not in text

    def test_acm_front_matter_order(self, tmp_path):
        """acmart's own template order: abstract, CCS concepts, keywords, then \\maketitle."""
        text = self._variant(tmp_path, "acm")
        order = [r"\end{abstract}", r"\begin{CCSXML}", r"\ccsdesc", r"\keywords{", r"\maketitle"]
        positions = [text.index(token) for token in order]
        assert positions == sorted(positions), positions

    def test_acm_metadata_is_not_in_the_preamble(self, tmp_path):
        text = self._variant(tmp_path, "acm")
        assert "CCSXML" not in text[:text.index(r"\begin{document}")]

    def test_other_venues_keep_the_abstract_after_maketitle(self, tmp_path):
        for venue in ("ieee", "lncs"):
            text = self._variant(tmp_path, venue)
            assert r"\input{00_abstract}" in text, venue
            assert text.index(r"\maketitle") < text.index(r"\input{00_abstract}"), venue

    def test_every_venue_declares_byte(self, tmp_path):
        for venue in ("ieee", "acm", "lncs"):
            assert "DeclareSIUnit\\byte" in self._variant(tmp_path, venue), venue


class TestGeneratedTexEscapes:
    """Machine strings reach the tables, so they must be escaped before TeX sees them.

    The latency table's footnote embedded a platform name with an underscore, which
    is a math subscript in text mode. The build died on all three venues with
    "Missing $ inserted" and every gate here was green, because no test parsed the
    generated TeX.
    """

    def test_no_unescaped_specials_in_generated_tables(self):
        import scripts.check_paper_sources as cps

        assert cps.check_generated_tex_is_escapable() == []

    def test_tex_safe_escapes_the_characters_that_break_text_mode(self):
        import scripts.build_paper_tables as bpt

        assert bpt._tex_safe("Linux-6.1-x86_64") == r"Linux-6.1-x86\_64"
        assert bpt._tex_safe("100%") == r"100\%"
        assert bpt._tex_safe("a&b") == r"a\&b"
        assert bpt._tex_safe("C#") == r"C\#"
        assert bpt._tex_safe("plain") == "plain"

    def test_tex_safe_is_idempotent_only_if_input_is_already_clean(self):
        """Escaping must not double-escape its own output in the generator's path."""
        import scripts.build_paper_tables as bpt

        once = bpt._tex_safe("x86_64")
        assert once == r"x86\_64"
        assert bpt._tex_safe("x86") == "x86"


class TestTwoColumnTableSwitch:
    """A seven-column table cannot fit one column of a two-column venue.

    The float is wrapped in \\iftwocol, so the single-column builds (article, LNCS)
    keep an ordinary table and the two-column builds span both columns. The switch is
    defined in main.tex and redefined by every generated venue preamble, so neither
    side can be missing.
    """

    def test_main_tex_defines_the_switch_off(self):
        text = (pathlib.Path(__file__).resolve().parents[1] / "paper/main.tex").read_text()
        assert r"\newif\iftwocol" in text
        # \newif makes \twocolfalse; \iftwocolfalse would be one undefined control word.
        assert r"\twocolfalse" in text
        assert r"\iftwocolfalse" not in text

    def test_venue_preambles_set_it_by_column_count(self):
        import scripts.compile_paper as cp

        for venue, spec in cp.CLASSES.items():
            built = cp.preamble(spec)
            assert r"\newif\iftwocol" in built, venue
            # \newif defines \twocoltrue/\twocolfalse, not \iftwocoltrue: a control
            # word is the longest alphabetic run, so \iftwocoltrue is undefined.
            expected = r"\twocoltrue" if spec.get("two_column") else r"\twocolfalse"
            assert expected in built, (venue, expected)

    def test_wide_tables_are_wrapped(self):
        tables = pathlib.Path(__file__).resolve().parents[1] / "paper/tables"
        for name in ("bytes", "coverage", "latency", "merkle"):
            text = (tables / f"{name}.tex").read_text(encoding="utf-8")
            assert r"\iftwocol\begin{table*}[t]" in text, name
            assert r"\iftwocol\end{table*}" in text, name
