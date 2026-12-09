"""Build the self-contained Kaggle notebook for the M1 multi-scale edit battery.

Same discipline as ``build_adapted_validation_v2_notebook.py``: embed the source at
build time so a fresh Kaggle session needs no network or checkout, pin the frozen
cohort digest, require both authorization attestations, and refuse to overwrite an
existing output.

The difference is what it measures. Batch v2 applied two fixed 32x32 squares. This
one applies six conditions spanning 16px to 80px plus an irregular elliptical inpaint
and three scattered patches, and it is the first run that can say whether the t=289
correction budget behaves the way the paper claims as edit *size* grows -- including
the conditions that deliberately straddle the budget.
"""
import base64
import hashlib
import io
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "deliverables/kaggle_multiscale_edits_v3.ipynb"
COHORT = "deliverables/verification-evidence/adapted-isic2019-cohort-v1.json"
COHORT_SHA256 = "c524a43fce2951dbd68514a94d60610a8daa4f88fd40b8b93c53ee1f03f5aa42"

# Everything the runner imports, transitively. A missing entry fails loudly at
# bundle time rather than at import time on Kaggle, where the traceback is buried.
FILES = [
    "src/__init__.py",
    "src/signed_manifest.py",
    "src/binary_signed_grid.py",
    "src/index_syndrome.py",
    "src/sparse_refinement.py",
    "src/bounded_syndrome.py",
    "src/bounded_acceleration.py",
    "src/persistence.py",
    "src/multiscale_edits.py",
    "scripts/prepare_adapted_validation_v2.py",
    "scripts/experiment_multiscale_edits_v3.py",
]

FIXED_DATE = (1980, 1, 1, 0, 0, 0)


def bundle() -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        members = [(name, (ROOT / name).read_bytes()) for name in FILES]
        members.append(("cohort.json", (ROOT / COHORT).read_bytes()))
        for name, payload in members:
            info = zipfile.ZipInfo(name, date_time=FIXED_DATE)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, payload)
    return buffer.getvalue()


def build() -> dict:
    raw = bundle()
    digest = hashlib.sha256(raw).hexdigest()
    cells = []

    def add(kind, text):
        cells.append({"cell_type": kind, "metadata": {}, "source": text.splitlines(True),
                      **({"outputs": [], "execution_count": None} if kind == "code" else {})})

    add("markdown", f"""# Multi-scale edit battery (M1) — six edit conditions on the 500-image ISIC 2019 validation split

CPU only. Attach the original ISIC 2019 dataset (Kaggle: `andrewmvd/isic-2019`) and run
all cells. No TEST or PH2 pixel is opened by any code in this notebook.

**Why this run exists.** The executed evidence uses two fixed $32\\times32$ squares. A
tile-granular map's behaviour depends on edit *size*, and the paper currently says so
without measuring it. This battery spans four square sizes plus an irregular ellipse and
three scattered patches, sized deliberately so that `copy64` lands **inside** the
$t=289$ correction budget and `copy80` lands **outside** it.

| condition | changed tiles (4px grid) | expected band | relation to $t=289$ |
|---|---|---|---|
| `copy16` | ~20 | 16–25 | far inside |
| `copy32` | ~81 | 64–81 | inside |
| `copy64` | ~272 | 256–289 | inside, near the boundary |
| `copy80` | ~420 | 400–441 | **outside** |
| `ellipse_inpaint` | ~206–366 | 200–370 | **straddles the boundary, per image** |
| `multi_patch_3x24` | ~127–140 | 108–200 | inside, non-contiguous |

The ellipse straddling $t=289$ is the most informative single condition here: it is the
only one where the *same* operator sometimes falls inside the correction radius and
sometimes outside, on the same budget. Report its abstentions per image. Do **not** pool
it with the others, and do not report a mean IoU that silently drops abstained images.

**What this produces:** 500 images x 6 conditions x 5 configurations = 15,000 rows,
`rows.json` and `summary.json`, with the invariant checks that a bounded configuration
must not answer above $t=289$ tiles and must not abstain below it (the ellipse excepted).

**Protocol facts pinned here**

* frozen cohort SHA-256 `{COHORT_SHA256}`, verified before any pixel is hashed;
* `test_accessed = False`; TRAIN and TEST partitions are never decoded;
* per-image condition seed `7301 + validation index`, so each image gets one condition
  and the condition list cycles deterministically — auditable, not hash-derived;
* exact decoded-RGB truth (any pixel that differs), not semantic truth;
* the prepared 512x512 RGB is hashed per image and checked against the preparation
  manifest before the image is used.

**Limits to carry into any write-up:** validation/development evidence only; image-level
descriptive intervals, not patient-level inference; the elliptical inpaint is an OpenCV
Telea *surrogate* for lesion removal, not lesion removal; maps are tile-granular at 4 px;
wall-clock seconds are a record of system time, not cryptographic attestation.
""")

    add("code", """import os, shutil
os.environ['OMP_NUM_THREADS'] = '2'
os.environ['MKL_NUM_THREADS'] = '2'
from pathlib import Path

COHORT_SHA256 = '""" + COHORT_SHA256 + """'
import subprocess

# Attach the dataset with Add Input -> Datasets -> andrewmvd/isic-2019.
# Images land under INPUT/<slug>/ISIC_2019_Training_Input/; the code searches
# recursively, so any nesting depth is fine. If the attachment is still a .zip,
# extract it into /kaggle/working first.
INPUT = Path('/kaggle/input')
OUT = Path('/kaggle/working/multiscale-edits-v3')
PREPARATION = Path('/kaggle/working/multiscale-edits-v3-preparation')
# The runner creates OUT and refuses to run if it already exists, so PREPARATION must
# NOT be nested inside OUT. It was, in the version that failed on Kaggle: preparation
# wrote OUT/preparation, then the runner saw OUT, refused, and the session ended at
# 170 s before a single image was edited.
# Re-entrant: a rerun must work. preparation.json is the completion marker, so a
# half-written preparation is discarded rather than trusted; OUT is only removed when
# both rows.json and summary.json are absent, which means no results can be lost.
if PREPARATION.exists() and not (PREPARATION / 'preparation.json').is_file():
    shutil.rmtree(PREPARATION)
if OUT.exists() and not all((OUT / n).is_file() for n in ('rows.json', 'summary.json')):
    shutil.rmtree(OUT)

import numpy, PIL, cryptography, sys
# Numba is optional. It compiles the locator that bounded289 uses; without it the run
# still completes with byte-identical packets, but the recorded backend is 'python'
# and the run is slower. Either is acceptable; label which one produced the results.
try:
    import numba
    NUMBA = numba.__version__
except Exception:
    subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', 'numba'], check=True)
    import numba
    NUMBA = numba.__version__ + ' (installed at runtime)'
try:
    import cv2
    print('OpenCV', cv2.__version__, '- required for the elliptical inpaint condition')
except ImportError:
    subprocess.run([sys.executable, '-m', 'pip', 'install', '-q',
                    'opencv-python-headless'], check=True)
    import cv2
    print('OpenCV', cv2.__version__, '(installed at runtime)')
print('Dependencies:', sys.version.split()[0], 'numpy', numpy.__version__,
      'Pillow', PIL.__version__, 'cryptography', cryptography.__version__, 'numba', NUMBA)
print('test_accessed = False (declared and enforced by the runner)')
""")

    add("code", f"""import base64, hashlib, io, shutil, sys, zipfile
raw = base64.b64decode({base64.b64encode(raw).decode()!r})
assert hashlib.sha256(raw).hexdigest() == {digest!r}, 'embedded source bundle changed'
CODE = Path('/kaggle/working/multiscale-code-' + hashlib.sha256(raw).hexdigest()[:12])
if CODE.exists():
    shutil.rmtree(CODE)
CODE.mkdir(parents=True)
with zipfile.ZipFile(io.BytesIO(raw)) as archive:
    archive.extractall(CODE)
cohort = CODE / 'cohort.json'
assert hashlib.sha256(cohort.read_bytes()).hexdigest() == COHORT_SHA256, 'cohort manifest changed'
sys.path.insert(0, str(CODE))
print('Source bundle verified:', hashlib.sha256(raw).hexdigest())
print('Cohort verified:', COHORT_SHA256)

# Import the runner here, not later: a broken bundle should fail before any pixel is
# opened rather than 500 images into the run.
import importlib.util
spec = importlib.util.spec_from_file_location(
    'multiscale_v3', CODE / 'scripts/experiment_multiscale_edits_v3.py')
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)
print('Conditions:', runner.CASES)
print('Configurations:', [c[0] for c in runner.CONFIGS])
print('Expected rows:', runner.FIXED_IMAGES * len(runner.CASES) * len(runner.CONFIGS))
""")

    add("code", """import shutil
free = shutil.disk_usage('/kaggle/working').free
assert free > 4 * 1024**3, f'need at least 4 GiB free; have {free / 1024**3:.1f} GiB'
assert INPUT.is_dir(), ('Attach the ISIC 2019 dataset with Add Input -> Datasets. '
                        'It must appear under ' + str(INPUT))
import json as _json
_wanted = {r['image_id'] for r in _json.loads(cohort.read_text())['selected']
           if r['split'] == 'validation'}
_present = {p.stem for p in INPUT.rglob('ISIC_*')
            if p.suffix.lower() in ('.jpg', '.jpeg', '.png')}
_missing = sorted(_wanted - _present)
print('Validation images required:', len(_wanted), '| found under', INPUT, ':',
      len(_wanted & _present))
assert not _missing, (
    'Missing ' + str(len(_missing)) + ' of ' + str(len(_wanted)) + ' fixed validation '
    'images, first few: ' + str(_missing[:5]) + '. The usual cause is an unextracted '
    '.zip, or the dataset attached somewhere other than under ' + str(INPUT) +
    '. Only validation IDs are needed; TRAIN and TEST pixels are never opened.')
assert not OUT.exists(), ('The runner refuses an existing OUT. If this fires after a '
                          'completed run, download the export first, then delete '
                          + str(OUT))
print('Preparation will be built into:', PREPARATION)
""")

    add("code", """# The preparation step writes ready_for_validation plus the two attestations the
# runner requires, and hashes each prepared 512x512 RGB. Do not skip it: the runner
# checks every image against those digests and refuses the run on a mismatch.
subprocess.run([
    sys.executable, str(CODE / 'scripts/prepare_adapted_validation_v2.py'),
    '--manifest', str(cohort),
    '--images', str(INPUT),
    '--out', str(PREPARATION),
    '--source-image-license-reviewed',
    '--authorize-validation-preparation',
], check=True)
print('Prepared batch v2 validation pixels into', PREPARATION)
""")

    add("code", """# The runner refuses an existing OUT, a wrong cohort digest, a preparation that
# disagrees with the cohort, and a run without both attestations.
process = subprocess.run([
    sys.executable, str(CODE / 'scripts/experiment_multiscale_edits_v3.py'),
    '--preparation', str(PREPARATION),
    '--cohort', str(cohort),
    '--out', str(OUT),
    '--source-image-license-reviewed',
    '--authorize-validation-only-run',
])
print('Exit code:', process.returncode,
      '(2 = invariant violation; retain the outputs either way)')
assert process.returncode == 0, (
    'The run reported invariant violations or did not complete. Do not report these '
    'numbers; inspect the log above and the violation_details in summary.json.')
""")

    add("code", """import json
summary = json.loads((OUT / 'summary.json').read_text())
print(json.dumps({k: v for k, v in summary.items() if k != 'violation_details'}, indent=2))
assert summary['invariant_violations'] == 0, 'Do not report rows from a run with violations'

# The interesting part is not the pooled mean: it is how the answer changes with edit
# size, and where the budget decides to abstain.
#
# Field names here are the runner's actual row schema: `method`, `fine_map`,
# `changed_tiles_4px`, `abstained`. An earlier version asked for `configuration`,
# `fine` and `changed_tiles`, none of which the runner emits, so this cell raised
# KeyError after the whole 2.1-hour sweep had finished.
rows = json.loads((OUT / 'rows.json').read_text())
print('rows:', len(rows), '| cases:', len({r['case'] for r in rows}),
      '| methods:', len({r['method'] for r in rows}))
print()

by_case = {}
for row in rows:
    by_case.setdefault(row['case'], {}).setdefault(row['method'], []).append(row)

header = (f"{'condition':18} {'tiles':>7} {'config':11} {'answered':>9} "
          f"{'abstained':>10} {'no-map':>7} {'mean IoU':>9} {'extra px':>10}")
print(header)
print('-' * len(header))
for case in runner.CASES:
    for name, _module, _parameter, _block, _backend in runner.CONFIGS:
        group = by_case.get(case, {}).get(name, [])
        if not group:
            continue
        answered = [r for r in group if r.get('fine_map')]
        # `abstained` is only meaningful where a budget exists (bounded289). On the
        # full4..full32 configs an empty fine map is a miss over the whole image, so it
        # is reported in its own column rather than being flattered into an abstention.
        abstained = [r for r in group if r.get('abstained')]
        misses = [r for r in group if not r.get('fine_map') and not r.get('abstained')]
        ious = [r['pixel_iou'] for r in answered if r.get('pixel_iou') is not None]
        extras = [r['extra_pixels'] for r in answered if r.get('extra_pixels') is not None]
        tiles = sorted({r['changed_tiles_4px'] for r in group})
        tile_text = str(tiles[0]) if len(tiles) == 1 else f'{tiles[0]}-{tiles[-1]}'
        mean_iou = f'{sum(ious) / len(ious):.3f}' if ious else '-'
        mean_extra = f'{sum(extras) / len(extras):,.0f}' if extras else '-'
        print(f'{case:18} {tile_text:>7} {name:11} {len(answered):>9} '
              f'{len(abstained):>10} {len(misses):>7} {mean_iou:>9} {mean_extra:>10}')
print()

# Abstention is the paper's claim, so it is checked rather than described. Above t=289
# the bounded decoder must refuse; below it, it must answer. The ellipse straddles the
# boundary by construction and is reported per image, never pooled.
#
# `by_case` is keyed by CONDITION, not by configuration. An earlier version asked for
# `by_case.get('bounded289')` -- a configuration name in a condition-keyed dict -- which
# returned {} every time. The audit below then looped over nothing, printed 'consistent'
# on an empty denominator, and reported no ellipse mix, while looking exactly like a
# passing check. Same shape as the KeyError: a check that passes because it never ran.
bounded = {case: by_case.get(case, {}).get('bounded289', []) for case in runner.CASES}
checked = {case: group for case, group in bounded.items() if group}
if not checked:
    raise SystemExit('no bounded289 rows found for any condition; the abstention audit '
                     'has nothing to check and must not report success')
print('bounded289 rows per condition:', {c: len(g) for c, g in checked.items()})

problems = []
for case, group in bounded.items():
    for row in group:
        over = row['changed_tiles_4px'] > 289
        if case == 'ellipse_inpaint':
            continue
        if over and row['fine_map']:
            problems.append(f"{case}: answered at {row['changed_tiles_4px']} tiles (over t=289)")
        if not over and not row['fine_map']:
            problems.append(f"{case}: abstained at {row['changed_tiles_4px']} tiles (under t=289)")
audited = sum(len(group) for case, group in bounded.items() if case != 'ellipse_inpaint')
print(f'bounded289 abstention rule over {audited} non-ellipse rows:',
      'consistent' if not problems else f'{len(problems)} breaks')
for line in problems[:5]:
    print('  ', line)

ellipse = bounded.get('ellipse_inpaint', [])
if not ellipse:
    raise SystemExit('no bounded289 rows for ellipse_inpaint; the straddle report, which is '
                     'the point of that condition, has nothing to report')
answered = sum(1 for r in ellipse if r['fine_map'])
print(f"ellipse_inpaint: {answered}/{len(ellipse)} images answered, "
      f"{len(ellipse) - answered} abstained (expected to mix: it straddles t=289)")
if answered in (0, len(ellipse)):
    print('  NOTE: the split did not materialise on this cohort; report it as observed '
          'rather than as a straddle.')

distinct = {case: sorted({r['changed_tiles_4px'] for r in group.get('full4', [])})
            for case, group in by_case.items()}
print()
print('changed tiles per condition (full4):', distinct)
if len({tuple(v) for v in distinct.values()}) == 1 and len(distinct) > 1:
    raise SystemExit('every condition changed an identical number of tiles; the case name '
                     'is not reaching the operator, and nothing below is a size sweep')
print()
print('Read this as an exchange, not a ranking: bounded289 must abstain above the '
      'correction radius, and abstaining is a correct refusal rather than a miss.')
""")

    add("code", """# Ship the two JSON files plus a small manifest. No prepared pixel, no source image,
# and no per-image derived figure leaves this notebook.
import hashlib, shutil
export = Path('/kaggle/working/multiscale-edits-v3-export')
if export.exists():
    shutil.rmtree(export)
export.mkdir()
manifest = {'schema': 'multiscale-edits-v3-export-v1', 'files': {}}
for name in ('rows.json', 'summary.json'):
    source = OUT / name
    shutil.copy2(source, export / name)
    manifest['files'][name] = hashlib.sha256(source.read_bytes()).hexdigest()
manifest['cohort_sha256'] = COHORT_SHA256
manifest['source_bundle_sha256'] = hashlib.sha256(raw).hexdigest()
manifest['conditions'] = list(runner.CASES)
manifest['configurations'] = [c[0] for c in runner.CONFIGS]
manifest['limits'] = [
    'Validation/development evidence only; no TEST-split, PH2 or external-cohort claim.',
    'Image-level descriptive intervals; the cohort carries no usable patient grouping here.',
    'The elliptical inpaint is an OpenCV Telea surrogate for lesion removal.',
    'Maps are tile-granular at 4 px, not pixel-exact.',
    'Wall-clock seconds record system time, not cryptographic attestation.',
]
(export / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\\n')
shutil.make_archive('/kaggle/working/multiscale-edits-v3-export', 'zip', export)
for path in sorted(export.iterdir()):
    print(path.name, path.stat().st_size, 'bytes')
print('Download: /kaggle/working/multiscale-edits-v3-export.zip')
""")

    add("markdown", """## What to send back

`multiscale-edits-v3-export.zip` (it contains `rows.json`, `summary.json` and
`manifest.json`), plus `preparation/preparation.json` if it is not already committed —
the runner checks every image against its per-image digest, so the manifest is part of
the evidence.

## What these results cannot support

* No TEST-split, PH2, or external-cohort generalisation claim.
* No patient-level interval.
* No clinical-utility or SOTA claim.
* No pixel-exact localisation claim: maps are tile-granular at 4 px.
* The elliptical inpaint is a surrogate and must be labelled as one wherever it appears.
""")
    return {"cells": cells,
            "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python",
                                        "name": "python3"},
                         "language_info": {"name": "python"}},
            "nbformat": 4, "nbformat_minor": 5}


if __name__ == "__main__":
    OUTPUT.write_text(json.dumps(build(), indent=1) + "\n", encoding="utf-8")
    print(OUTPUT)
