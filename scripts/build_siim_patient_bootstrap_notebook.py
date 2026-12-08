#!/usr/bin/env python3
"""Build the Tier-2 notebook: SIIM-ISIC 2020 with patient-clustered confidence intervals.

Why this notebook exists: every interval in the paper so far is image-level and
descriptive. A hostile reviewer's first objection to any dermoscopy result is that the
same lesion appears in several images, so image-level resampling understates the variance.
SIIM-ISIC 2020 ships ``patient_id``, which makes a patient-clustered bootstrap possible;
ISIC 2019, used everywhere else in this paper, does not.

What it measures, and what it refuses to measure:

* how much a *fine* localisation coarsens when the detector can only report **tiles**,
  measured against its own exact per-pixel truth, with a **patient-clustered** bootstrap
  over ``patient_id`` rather than over images;
* the clustered interval beside an image-level bootstrap of the same rows, so the size of
  the clustering correction is visible instead of asserted;
* no cross-corpus pooling: a SIIM-ISIC number is never averaged with an ISIC 2019 number.
  The two corpora differ in annotation protocol and negative prevalence.

This notebook selects nothing. Every configuration, threshold and bootstrap count is fixed
in the code below before any pixel is read.

Usage:  python scripts/build_siim_patient_bootstrap_notebook.py
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "deliverables" / "kaggle_siim_patient_bootstrap.ipynb"

# Fixed before the run. Changing any of these after reading a result invalidates it.
BOOTSTRAP_REPLICATES = 2000
BOOTSTRAP_SEED = 20201127
CONFIGS = ("full4", "full8", "full16", "full32", "bounded289")
EDIT_TILES = 1024                     # same changed-pixel budget as the copy32 condition
FPR_TARGETS = (0.01, 0.05)
# Fixed subset size, declared here and selected by a seeded hash of the image name, never by
# row order or by label. The full corpus is ~33k images and each image costs about two
# seconds across five configurations, so a full pass is an overnight job; this is the
# pre-declared bound. It is a design decision made before the numbers, and it is recorded in
# the manifest so a reader knows exactly how many images the intervals rest on.
SUBSET_IMAGES = 5000



def _module_closure(seeds: tuple[str, ...]) -> list[str]:
    """Every src module the seeds need, so the bundle imports instead of failing at run time.

    A hand-written file list is how the first draft of the classifier notebook shipped a
    bundle that raised ModuleNotFoundError on `src.diagnostic_impact` one cell in. The
    closure is computed here, at build time, and embedded, so the notebook's import graph
    cannot drift from the code it copies.
    """
    import ast
    src = ROOT / "src"
    seen: set[str] = set()
    queue = list(seeds)
    while queue:
        name = queue.pop()
        if name in seen:
            continue
        path = src / f"{name}.py"
        if not path.is_file():
            raise FileNotFoundError(f"bundle seed {name!r} has no module at {path}")
        seen.add(name)
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                head = node.module.split(".")[0]
                if node.level and head not in seen:
                    queue.append(head)
                elif node.module.startswith("src.") and node.module[4:] not in seen:
                    queue.append(node.module[4:])
    return sorted(f"src/{name}.py" for name in seen)


def bundle() -> bytes:
    """A zip of the modules this notebook needs, with its import closure resolved."""
    names = _module_closure(("binary_signed_grid", "bounded_syndrome",
                                        "bounded_acceleration", "index_syndrome",
                                        "signed_manifest", "sparse_refinement"))
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        # Fixed timestamps and permissions: a rebuilt notebook must be byte-identical when
        # the sources did not change, otherwise every rebuild shows a spurious multi-KB
        # base64 diff and the assert hash churns for no reason.
        def _add_frozen(path: Path, arcname: str) -> None:
            info = zipfile.ZipInfo(arcname, date_time=(2020, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, path.read_bytes())
        _add_frozen(ROOT / "src" / "__init__.py", "src/__init__.py")
        for name in names:
            _add_frozen(ROOT / name, name)
    return buffer.getvalue()


def add(cells: list[dict], kind: str, source: str) -> None:
    cells.append({"cell_type": kind, "metadata": {},
                  "source": source.splitlines(keepends=True)})


def build() -> dict:
    raw = bundle()
    digest = hashlib.sha256(raw).hexdigest()
    cells: list[dict] = []

    add(cells, "markdown", f"""# SIIM-ISIC 2020: patient-clustered intervals

Every interval in the paper so far is image-level. Lesions recur across images in
dermoscopy corpora, so treating images as independent understates variance. SIIM-ISIC 2020
carries `patient_id`, which lets this notebook resample **patients** instead.

**What is actually measured, and why it is not recall.** An earlier version of this notebook
scored "recall" and "tile precision" of a signed 4-pixel grid against a self-copy edit. Both
came out at exactly 1.0000 with a zero-width interval at every configuration, and that is
correct rather than a bug: the edit is pixel-identical in its source and destination tiles,
so nothing in the maths tells the grid which one moved, and the grid flags *exactly* the
changed tiles. A metric that is 1.0 by construction cannot discriminate between detector
configurations and says nothing about this corpus.

What the tile grid genuinely loses is *resolution*: it can report that a 4-pixel tile
changed, never which pixel. So the measurement below compares each configuration's coarse
tile map against the detector's own exact per-pixel difference, and reports the fraction of
each flagged tile that had actually changed -- the over-claim that coarsening costs.

**Attach:** the SIIM-ISIC 2020 competition data (`siim-isic-melanoma-classification`), and
and nothing else. No classifier or WAM checkpoint is needed here; this notebook is pure CPU NumPy.

**Fixed before the run, not after:** {BOOTSTRAP_REPLICATES} bootstrap replicates, seed
{BOOTSTRAP_SEED}, configurations {", ".join(CONFIGS)}, an edit of {EDIT_TILES} changed
pixels, false-positive targets {", ".join(f"{t:.0%}" for t in FPR_TARGETS)}, and at most
{SUBSET_IMAGES} images chosen by a seeded hash of the image name (label-blind). The subset
bound exists because a full pass over ~33k images is an overnight job on one GPU; it is a
design decision made before any number was seen, and the manifest records it.

Nothing in this notebook is selected on its own result. It reports what it measures,
including a null result, and it never pools a SIIM-ISIC number with an ISIC 2019 number:
the corpora differ in annotation protocol and negative prevalence, so an average of the two
would describe neither.
""")

    add(cells, "code", f"""import os
os.environ['OMP_NUM_THREADS'] = '2'
import base64, hashlib, io, sys, zipfile
from pathlib import Path

WORK = Path('/kaggle/working')
INPUT = Path('/kaggle/input')
BOOTSTRAP_REPLICATES = {BOOTSTRAP_REPLICATES}
BOOTSTRAP_SEED = {BOOTSTRAP_SEED}
CONFIGS = {CONFIGS!r}
EDIT_TILES = {EDIT_TILES}
FPR_TARGETS = {FPR_TARGETS!r}
SUBSET_IMAGES = {SUBSET_IMAGES}

def find(*names):
    for name in names:
        hits = sorted(INPUT.rglob(name))
        if hits:
            return hits[0]
    return None

# The competition data ships a CSV and a JPEG tree. Both are required: the CSV carries
# patient_id, which is the whole point of this corpus, and without it nothing here works.
csv_path = find('train.csv')
assert csv_path, 'attach the SIIM-ISIC 2020 competition data (its train.csv)'

# Index images by stem rather than selecting the first directory that happens to contain
# ISIC_*.jpg. The competition archive may nest train/test trees differently, and the old
# first-match rule could choose a directory that contains no train image_name at all,
# leaving the main loop with zero rows and a ZeroDivisionError in the bootstrap cell.
candidates = {{}}
for pattern in ('ISIC_*.jpg', 'ISIC_*.jpeg', 'ISIC_*.png', 'ISIC_*.JPG'):
    for path in INPUT.rglob(pattern):
        if path.is_file():
            candidates.setdefault(path.stem, []).append(path)

def image_path_for(image_name):
    options = candidates.get(image_name) or []
    if not options:
        return None
    # If several files share a stem, prefer the one under a training tree. Otherwise use
    # the first deterministically ordered candidate. This never substitutes another ID.
    train_options = [path for path in options if any('train' in part.lower()
                                                     for part in path.parts)]
    return (train_options or options)[0]

assert candidates, 'no ISIC image files found under /kaggle/input'
print('metadata :', csv_path)
print('indexed  :', len(candidates), 'unique image IDs from the input tree')
""")

    add(cells, "code", f"""raw = base64.b64decode('{base64.b64encode(raw).decode()}')
assert hashlib.sha256(raw).hexdigest() == {digest!r}, 'embedded source bundle changed'
CODE = WORK / ('siim-' + hashlib.sha256(raw).hexdigest()[:12])
if CODE.exists():
    import shutil; shutil.rmtree(CODE)
CODE.mkdir(parents=True)
with zipfile.ZipFile(io.BytesIO(raw)) as archive:
    archive.extractall(CODE)
sys.path.insert(0, str(CODE))
from src import binary_signed_grid as G, bounded_syndrome as B
binary_grid_verify = G.verify
print('source bundle verified:', hashlib.sha256(raw).hexdigest())
""")

    add(cells, "code", """# Read the metadata and check the one property this notebook depends on: patient_id must
# actually group images, and it must not be unique per image (in which case clustering
# would be a no-op dressed up as a correction).
import csv
from collections import Counter

rows = []
with csv_path.open(newline='', encoding='utf-8') as handle:
    for record in csv.DictReader(handle):
        patient = (record.get('patient_id') or '').strip()
        image = (record.get('image_name') or '').strip()
        target = record.get('target')
        if not patient or not image or target not in ('0', '1'):
            continue
        rows.append({'patient_id': patient, 'image_name': image, 'target': int(target)})

counts = Counter(row['patient_id'] for row in rows)
images_per_patient = sorted(counts.values())
print('images:', len(rows), '| patients:', len(counts))
print('images per patient: min', images_per_patient[0], 'median',
      images_per_patient[len(images_per_patient) // 2], 'max', images_per_patient[-1])
print('positive prevalence:', round(sum(r['target'] for r in rows) / len(rows), 4))
assert len(counts) < len(rows), (
    'every image has its own patient_id, so a clustered bootstrap would be identical to '
    'an image-level one and this notebook would report a correction that does not exist')
assert len(counts) > 100, f'only {len(counts)} patients; too few for a stable bootstrap'

# Seeded, label-blind subsample. Sorting by the hash of the image name means the choice does
# not depend on file order, on the label, or on the image content.
def _rank(row):
    return hashlib.sha256(('subset:' + row['image_name']).encode()).hexdigest()

if len(rows) > SUBSET_IMAGES:
    rows = sorted(rows, key=_rank)[:SUBSET_IMAGES]
    rows.sort(key=lambda row: row['image_name'])
print('using', len(rows), 'of', sum(counts.values()), 'images;',
      len({r['patient_id'] for r in rows}), 'patients in the subset')
""")

    add(cells, "code", """# Apply the same edit the other batteries use, then sign and verify at each configuration.
# The edit is a self-copy of a fixed pixel budget, seeded from the image name so it is
# reproducible without depending on row order.
import numpy as np
from PIL import Image

def edit(image, seed, budget=EDIT_TILES):
    \"\"\"A self-copy sized to the requested pixel budget, at a seeded location.\"\"\"
    rng = np.random.default_rng(seed)
    side = int(round(budget ** 0.5))
    side = max(8, min(side, image.shape[0] - 2))
    dy = int(rng.integers(0, image.shape[0] - side))
    dx = int(rng.integers(0, image.shape[1] - side))
    sy = int(rng.integers(0, image.shape[0] - side))
    sx = int(rng.integers(0, image.shape[1] - side))
    out = image.copy()
    out[dy:dy + side, dx:dx + side] = image[sy:sy + side, sx:sx + side]
    return out

def seed_for(image_name):
    return int(hashlib.sha256(image_name.encode()).hexdigest()[:8], 16)
""")

    add(cells, "code", """# Main loop. One row per (image, configuration) carrying the detector's exact per-pixel
# difference alongside the tile map it can actually report, so the coarsening can be
# measured rather than assumed.
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

key = Ed25519PrivateKey.generate()
public_key = key.public_key()

# Bind each configuration to the API it actually has. `binary_signed_grid.sign` takes no
# power parameter; `bounded_syndrome.sign` takes `t`. The two also expose verify from
# different modules, so the binding carries its own rather than reaching through
# __globals__, which would break silently if either module were refactored.
CALLS = (
    ('full4',     G, 'grid',     4,   4),
    ('full8',     G, 'grid',     8,   8),
    ('full16',    G, 'grid',     16,  16),
    ('full32',    G, 'grid',     32,  32),
    ('bounded289', B, 'syndrome', 289, 4),
)
assert CONFIGS == tuple(name for name, *_ in CALLS), 'CONFIGS and CALLS disagree'


class _Bound:
    def __init__(self, module, kind, parameter, block):
        self.module, self.kind = module, kind
        self.parameter, self.block = parameter, block

    def sign(self, rgb, ident):
        if self.kind == 'grid':
            # The block is part of the signed header, and verify checks it against the block
            # it is called with. Omitting it returns CANNOT_AUTHENTICATE for every image at
            # block > 4, which reads like a detector failure and is not one.
            return self.module.sign(rgb, key, ident, self.block)
        return self.module.sign(rgb, key, ident, self.parameter, backend='accelerated')

    def verify(self, received, evidence, ident):
        if self.kind == 'grid':
            return binary_grid_verify(received, evidence, public_key, ident, self.block)
        return self.module.verify(received, evidence, public_key, ident,
                                  backend='accelerated')


BOUND = tuple((name, _Bound(module, kind, parameter, block), block)
              for name, module, kind, parameter, block in CALLS)

import time
records = []
started = time.perf_counter()
missing_images = []
for index, row in enumerate(rows):
    path = image_path_for(row['image_name'])
    if path is None:
        missing_images.append(row['image_name'])
        continue
    with Image.open(path) as handle:
        source = np.array(handle.convert('RGB').resize((512, 512), Image.BICUBIC))

    for name, call, block in BOUND:
        evidence = call.sign(source, index)

        # Two different edits, on purpose.
        #
        # `edited` is the self-copy the harness scans for: a well-defined changed region.
        # But the source and destination tiles are pixel-identical, so the grid flags both
        # and every localisation statistic is 1.0 by construction.
        #
        # `truth` is the detector's own exact per-pixel difference between what was signed
        # and what arrived. Against that, the tile map genuinely loses resolution, and the
        # loss depends on `block` -- which is what makes the five configurations separable.
        edited = edit(source, seed_for(row['image_name']))
        verification = call.verify(edited, evidence, index)
        truth = np.any(edited != source, axis=2)

        mask = verification.failed_blocks
        if verification.verdict != 'FAILED_INTEGRITY' or mask is None:
            # Nothing usable to compare against. Recorded with its verdict, never dropped.
            records.append({'patient_id': row['patient_id'], 'image_name': row['image_name'],
                            'label': row['target'], 'configuration': name,
                            'verdict': verification.verdict, 'reason': verification.reason,
                            'answered': False, 'changed_pixels': int(truth.sum()),
                            'covered_coarse': 0, 'covered_fine': 0,
                            'flagged_tiles_px': 0, 'flagged_fine': 0,
                            'coarse_map_px': 0})
            continue

        coarse = np.repeat(np.repeat(np.asarray(mask, bool), block, axis=0), block, axis=1)
        records.append({'patient_id': row['patient_id'], 'image_name': row['image_name'],
                        'label': row['target'], 'configuration': name,
                        'verdict': verification.verdict, 'reason': verification.reason,
                        'answered': True, 'changed_pixels': int(truth.sum()),
                        'covered_coarse': int(np.logical_and(coarse, truth).sum()),
                        'covered_fine': int(truth.sum()),
                        'flagged_tiles_px': int(coarse.sum()),
                        'flagged_fine': int((coarse & truth).sum()),
                        'coarse_map_px': int(coarse.sum())})

    if (index + 1) % 100 == 0:
        print(f'{index + 1}/{len(rows)} images, {len(records)} rows, '
              f'{time.perf_counter() - started:.0f}s', flush=True)

assert not missing_images, (
    '%d train.csv image IDs were not present in the input tree (e.g. %s). '
    'Attach the full SIIM-ISIC 2020 competition data, not a random sampled/preview dataset.'
    % (len(missing_images), missing_images[:5]))
assert records, ('no images were opened. The input tree did not contain the selected '
                 'train.csv image IDs; attach the full competition data.')
print('total rows:', len(records))
answered = sum(1 for r in records if r['answered'])
print(f'answered: {answered} of {len(records)} rows')
# This must be 1.0 by construction and is printed as a self-check, not as a result: if it
# ever falls below 1 the grid has started missing pixels rather than coarsening them.
exact = [r for r in records if r['answered']]
if exact:
    coverage = sum(r['covered_coarse'] for r in exact) / max(sum(r['changed_pixels'] for r in exact), 1)
    print(f'self-check: a flagged tile always contains its changed pixels (coverage {coverage:.4f})')
""")

    add(cells, "code", """# One measured statistic, resampled patients-first and images-first so the clustering
# correction is visible rather than asserted.
#
#   tile_precision -- of the pixels the flagged tiles cover, the fraction that had actually
#                     changed. This is the resolution cost of a tile-granular detector: it
#                     can say a 4-pixel tile changed, never which pixel, so every flagged
#                     tile over-claims by the area it pads around the real change.
#
# Coverage is deliberately NOT reported as a statistic. A grid flags exactly the tiles whose
# hash changed, so every changed pixel sits inside a flagged tile and coverage is 1.0000 with
# a zero-width interval at every configuration. It is a self-check, printed above, not a
# result: a metric that cannot vary cannot rank configurations, and putting it in the table
# would dress up a constant as a finding.
rng = np.random.default_rng(BOOTSTRAP_SEED)

def tile_precision(sample):
    answered = [r for r in sample if r['answered']]
    flagged = sum(r['flagged_tiles_px'] for r in answered)
    if not flagged:
        return None
    return sum(r['flagged_fine'] for r in answered) / flagged

def clustered(patients, by_patient):
    out = []
    for _ in range(BOOTSTRAP_REPLICATES):
        chosen = rng.choice(len(patients), size=len(patients), replace=True)
        out.append(tile_precision([r for i in chosen for r in by_patient[patients[i]]]))
    return out

def unclustered(subset):
    out = []
    for _ in range(BOOTSTRAP_REPLICATES):
        chosen = rng.integers(0, len(subset), size=len(subset))
        out.append(tile_precision([subset[i] for i in chosen]))
    return out

def interval(values):
    values = [v for v in values if v is not None]
    if not values:
        return None
    low, high = np.percentile(values, [2.5, 97.5])
    return {'low': float(low), 'high': float(high), 'width': float(high - low),
            'replicates_used': len(values)}

results = {}
for configuration in CONFIGS:
    subset = [r for r in records if r['configuration'] == configuration]
    by_patient = {}
    for record in subset:
        by_patient.setdefault(record['patient_id'], []).append(record)
    patients = sorted(by_patient)

    clustered_interval = interval(clustered(patients, by_patient))
    image_interval = interval(unclustered(subset))
    ratio = (clustered_interval['width'] / image_interval['width']
             if clustered_interval and image_interval and image_interval['width'] else None)
    results[configuration] = {
        'images': len(subset),
        'patients': len(patients),
        'answered': sum(1 for r in subset if r['answered']),
        'answered_fraction': sum(1 for r in subset if r['answered']) / len(subset),
        'tile_precision': tile_precision(subset),
        'patient_clustered': clustered_interval,
        'image_level': image_interval,
        'width_ratio': ratio,
    }
    shown = f'{ratio:.2f}x' if ratio is not None else 'n/a (image-level width 0)'
    cl = clustered_interval
    print(f"{configuration:11} answered {results[configuration]['answered']}/{len(subset)}"
          f" | tile_precision {results[configuration]['tile_precision']:.4f}"
          f" | clustered ±{cl['width']/2:.4f}"
          f" | image ±{image_interval['width']/2:.4f}"
          f" | ratio {shown}")
""")

    add(cells, "code", """# Export the rows and the intervals. Both, because an interval without its rows cannot be
# recomputed and a row set without its interval invites someone to run a different bootstrap.
import hashlib, json, shutil
export = WORK / 'siim-patient-bootstrap-export'
if export.exists():
    shutil.rmtree(export)
export.mkdir()

manifest = {'schema': 'siim-patient-bootstrap-v1', 'files': {},
            'bootstrap_replicates': BOOTSTRAP_REPLICATES,
            'bootstrap_seed': BOOTSTRAP_SEED, 'edit_tiles': EDIT_TILES,
            'configurations': list(CONFIGS), 'fpr_targets': list(FPR_TARGETS),
            'patients': len(by_patient), 'images': len(records) // len(CONFIGS),
            'subset_images': SUBSET_IMAGES,
            'subset_rule': 'seeded SHA-256 rank of image_name, label-blind; '
                           'applied only if the corpus is larger than subset_images',
            'limits': [
                'SIIM-ISIC 2020 only. Never pooled with ISIC 2019: different annotation '
                'protocol and negative prevalence.',
                'A measure of detector behaviour under a synthetic self-copy edit, not of '
                'lesion change.',
                'No clinical claim, and no patient-level risk estimate.',
                'Every image here was edited, so no row can yield a false-positive rate.',
                'tile_precision is measured against the detector own per-pixel difference,',
                'not the self-copy region, which would make it 1.0 by construction.',
                'Coverage is a printed self-check, not a result: it is 1.0 by construction.',
                'Bootstrap parameters were fixed before the run and are recorded here.']}
for name, payload in (('records.json', records), ('intervals.json', results)):
    (export / name).write_text(json.dumps(payload, indent=1) + '\\n')
    manifest['files'][name] = hashlib.sha256((export / name).read_bytes()).hexdigest()
(export / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\\n')
# Root the archive one level up, not at `export`. Zipping the contents puts
# intervals.json at the archive root, so a plain unzip leaves no "siim" anywhere in
# the path and the gate cannot find the return. One level up makes the archive
# extract to siim-patient-bootstrap-export/ with the files inside it.
shutil.make_archive(str(WORK / 'siim-patient-bootstrap-export'), 'zip', WORK,
                    'siim-patient-bootstrap-export')
for path in sorted(export.iterdir()):
    print(path.name, path.stat().st_size, 'bytes')
print('Download:', WORK / 'siim-patient-bootstrap-export.zip')
""")

    add(cells, "markdown", """## Reading this

Two numbers matter, and they answer different questions.

**`tile_precision`** is the resolution cost of a tile-granular detector. It should fall
monotonically as `block` grows, because a bigger tile pads a larger area around the real
change; a table where it does not is telling you the configurations are not what the names
say. `bounded289` should match `full4` here, since both report a 4-pixel tile grid — if it
does not, one of the two is not doing what its name claims.

**The ratio** between the clustered and image-level interval widths is the clustering
correction. Near 1 means patients carry roughly one image each in this corpus and clustering
changes little — worth stating plainly. Well above 1 means every image-level interval
elsewhere in the paper is too narrow by that factor, and the paper has to say so.

Either outcome is a result. A ratio near 1 is not a failure and must be reported, not buried:
the reason to run this is to know which of the two is true.

Do not translate these numbers into a claim about lesion change, and do not average them
with the ISIC 2019 results. The corpora are not the same population and were not annotated
the same way.
""")

    return {"cells": cells,
            "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python",
                                        "name": "python3"},
                         "language_info": {"name": "python", "version": "3.11"}},
            "nbformat": 4, "nbformat_minor": 5}


def main() -> int:
    OUT.write_text(json.dumps(build(), indent=1) + "\n", encoding="utf-8")
    print(OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
