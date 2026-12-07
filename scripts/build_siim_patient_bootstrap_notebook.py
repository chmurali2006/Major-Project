#!/usr/bin/env python3
"""Build the Tier-2 notebook: SIIM-ISIC 2020 with patient-clustered confidence intervals.

Why this notebook exists: every interval in the paper so far is image-level and
descriptive. A hostile reviewer's first objection to any dermoscopy result is that the
same lesion appears in several images, so image-level resampling understates the variance.
SIIM-ISIC 2020 ships ``patient_id``, which makes a patient-clustered bootstrap possible;
ISIC 2019, used everywhere else in this paper, does not.

What it measures, and what it refuses to measure:

* the same detector configurations on this corpus, reported with a **patient-clustered**
  bootstrap over ``patient_id``, not over images;
* the clustered interval is compared against an image-level bootstrap of the same rows, so
  the size of the correction is visible rather than asserted;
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
        archive.write(ROOT / "src" / "__init__.py", "src/__init__.py")
        for name in names:
            archive.write(ROOT / name, name)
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

**Attach:** the SIIM-ISIC 2020 competition data (`siim-isic-melanoma-classification`), and
the trained classifier checkpoints you already have. No WAM checkpoint is needed here.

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
import base64, hashlib, io, json, sys, zipfile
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
image_dir = None
for candidate in sorted(INPUT.rglob('*')):
    if candidate.is_dir() and any(candidate.glob('ISIC_*.jpg')):
        image_dir = candidate
        break
assert csv_path, 'attach the SIIM-ISIC 2020 competition data (its train.csv)'
assert image_dir, 'no ISIC_*.jpg tree found under /kaggle/input'
print('metadata :', csv_path)
print('images   :', image_dir)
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

    add(cells, "code", """# Main loop. One row per (image, configuration). Signing and verification use the same API
# the other batteries use, so a number here is comparable to the same configuration there.
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization

key = Ed25519PrivateKey.generate()
public_key = key.public_key()

# Bind each configuration to the API it actually has. `binary_signed_grid.sign` takes no
# power parameter; `bounded_syndrome.sign` takes `t`. The two also expose verify from
# different modules, so the binding carries its own rather than reaching through
# __globals__, which would break silently if either module were refactored.
# (name, module, kind, parameter, tile block). For a grid the block is the parameter and
# the same value is used as the tile size; for the bounded mode the syndrome takes
# parameter=289 over 4x4 tiles.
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
            # The block is part of the signed header, and verify checks it against the
            # block it is called with. Omitting it here returns CANNOT_AUTHENTICATE
            # (geometry_or_grid_mismatch) for every image at block > 4, which reads like a
            # detector failure and is not one.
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
for index, row in enumerate(rows):
    path = image_dir / (row['image_name'] + '.jpg')
    if not path.is_file():
        continue
    with Image.open(path) as handle:
        rgb = np.array(handle.convert('RGB').resize((512, 512), Image.BICUBIC))
    received = edit(rgb, seed_for(row['image_name']))
    truth = np.any(rgb != received, axis=2)
    for name, call, block in BOUND:
        evidence = call.sign(rgb, index)
        verification = call.verify(received, evidence, index)
        # Only a fine map is usable here. A coarse FAILED_INTEGRITY says the image was
        # edited but not where; inventing a location would be a fabricated localisation,
        # so those records are kept and counted as unanswered.
        mask = verification.failed_blocks
        if verification.verdict != 'FAILED_INTEGRITY' or mask is None:
            records.append({'patient_id': row['patient_id'], 'image_name': row['image_name'],
                            'label': row['target'], 'configuration': name,
                            'verdict': verification.verdict, 'reason': verification.reason,
                            'answered': False, 'changed_pixels': int(truth.sum()),
                            'hit_pixels': 0, 'changed_in_hit': 0, 'tile_pixels': 0})
            continue
        expanded = np.repeat(np.repeat(np.asarray(mask, bool), block, axis=0), block, axis=1)
        records.append({'patient_id': row['patient_id'], 'image_name': row['image_name'],
                        'label': row['target'], 'configuration': name,
                        'verdict': verification.verdict, 'reason': verification.reason,
                        'answered': True, 'changed_pixels': int(truth.sum()),
                        'hit_pixels': int(np.logical_and(expanded, truth).sum()),
                        'changed_in_hit': int((truth & expanded).sum()),
                        'tile_pixels': int(expanded.sum())})
    if (index + 1) % 100 == 0:
        print(f'{index + 1}/{len(rows)} images, {len(records)} rows, '
              f'{time.perf_counter() - started:.0f}s', flush=True)
print('total rows:', len(records))
""")

    add(cells, "code", """# Two statistics, both resampled patients-first and images-first, so the correction is
# visible rather than asserted.
#
# Recall alone is gameable: a detector that flags every tile recovers every changed pixel.
# So the second statistic is a precision proxy -- the fraction of the flagged tile that was
# actually changed -- and the two are read together. Neither is a rate over the corpus:
# every row here is an edited image, so nothing below can produce a false-positive rate.
rng = np.random.default_rng(BOOTSTRAP_SEED)

def statistic(sample):
    answered = [r for r in sample if r['answered']]
    flagged = sum(r['tile_pixels'] for r in answered)
    return {
        'recall': (sum(r['hit_pixels'] for r in answered)
                   / max(sum(r['changed_pixels'] for r in answered), 1)),
        'tile_precision': (sum(r['changed_in_hit'] for r in answered) / flagged
                           if flagged else None),
    }

def clustered(patients, by_patient):
    out = []
    for _ in range(BOOTSTRAP_REPLICATES):
        chosen = rng.choice(len(patients), size=len(patients), replace=True)
        out.append(statistic([r for i in chosen for r in by_patient[patients[i]]]))
    return out

def unclustered(subset):
    out = []
    for _ in range(BOOTSTRAP_REPLICATES):
        chosen = rng.integers(0, len(subset), size=len(subset))
        out.append(statistic([subset[i] for i in chosen]))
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

    boots_c = clustered(patients, by_patient)
    boots_u = unclustered(subset)
    entry = {'images': len(subset),
             'answered': sum(1 for r in subset if r['answered']),
             'patients': len(patients),
             'answered_fraction': sum(1 for r in subset if r['answered']) / len(subset)}
    for key in ('recall', 'tile_precision'):
        entry[key] = {
            'point': statistic(subset)[key],
            'patient_clustered': interval([b[key] for b in boots_c]),
            'image_level': interval([b[key] for b in boots_u]),
        }
        a = entry[key]['patient_clustered']
        b = entry[key]['image_level']
        entry[key]['width_ratio'] = (a['width'] / b['width']) if (a and b and b['width']) else None
    results[configuration] = entry

    recalled = entry['recall']
    precise = entry['tile_precision']
    def show(block):
        if not block['patient_clustered']:
            return f"{block['point']} (no interval)"
        cl, il = block['patient_clustered'], block['image_level']
        ratio = block['width_ratio']
        return (f"{block['point']:.4f} clustered ±{cl['width']/2:.4f} "
                f"image ±{il['width']/2:.4f} ratio "
                + (f"{ratio:.2f}x" if ratio is not None else 'n/a'))
    print(f"{configuration:11} answered {entry['answered']}/{entry['images']}"
          f" ({entry['answered_fraction']:.2f})")
    print(f"{'':11} recall   {show(recalled)}")
    print(f"{'':11} precision {show(precise)}")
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
                'Recall alone is gameable by over-flagging; read it beside tile_precision.',
                'Bootstrap parameters were fixed before the run and are recorded here.']}
for name, payload in (('records.json', records), ('intervals.json', results)):
    (export / name).write_text(json.dumps(payload, indent=1) + '\\n')
    manifest['files'][name] = hashlib.sha256((export / name).read_bytes()).hexdigest()
(export / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\\n')
shutil.make_archive(str(WORK / 'siim-patient-bootstrap-export'), 'zip', export)
for path in sorted(export.iterdir()):
    print(path.name, path.stat().st_size, 'bytes')
print('Download:', WORK / 'siim-patient-bootstrap-export.zip')
""")

    add(cells, "markdown", """## Reading this

The number that matters is the **ratio** between the clustered and image-level interval
widths. If it is near 1, patients carry roughly one image each in this corpus and the
clustering changes little — worth stating plainly. If it is well above 1, every image-level
interval elsewhere in the paper is too narrow by that factor, and the paper has to say so.

Either outcome is a result. A ratio near 1 is not a failure, and it must be reported, not
buried: the reason to run this is to know which of the two is true.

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
