# Figures directory

This directory intentionally contains **no tracked raster figure**.

Three figures in this directory (a demo contact sheet and two localisation
panels) rendered de-identified dermoscopic photographs. They were removed from
public Git tracking; that decision is recorded in
`deliverables/RELEASE_HYGIENE_RECORD.md`. Any figure that shows source
dermoscopic pixels belongs in a private, access-controlled location that the
ISIC license permits, not in a public repository.

Tracked figures in this repository are code-rendered SVG/PDF charts built by
`scripts/build_track_a_conference_figure.py` and
`scripts/build_track_a_conference_tables.py` from numeric summaries only. Those
renderers never open an image file, so they cannot embed source pixels.

Synthetic figures can be regenerated locally with
`python scripts/make_figures.py` (a synthetic-only smoke path) or
`python scripts/build_architecture.py`; neither output is tracked.
