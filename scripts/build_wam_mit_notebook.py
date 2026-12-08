"""Build the Kaggle GPU notebook for the M2 WAM neural baseline.

The checkpoint cannot be committed (weights are excluded by policy and by the hygiene
gate), so the notebook fetches it, records its SHA-256, and runs the protocol from the
committed runner. Everything else is embedded exactly as in the M1 notebook: a fresh
session needs no checkout and no credentials.
"""
import base64
import hashlib
import io
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "deliverables/kaggle_wam_mit_validation.ipynb"
COHORT = "deliverables/verification-evidence/adapted-isic2019-cohort-v1.json"
COHORT_SHA256 = "c524a43fce2951dbd68514a94d60610a8daa4f88fd40b8b93c53ee1f03f5aa42"

FILES = [
    "src/__init__.py",
    "src/paper_aligned_operators.py",
    "src/multiscale_edits.py",
    "src/wam_metrics.py",
    "scripts/prepare_adapted_validation_v2.py",
    "scripts/experiment_wam_mit_validation.py",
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

    add("markdown", f"""# M2 — the MIT-licensed WAM neural baseline on the 500-image ISIC 2019 validation split

**GPU required.** In Kaggle: *Settings → Accelerator → GPU T4 x2* (a P100 works too),
*Internet → On* (the checkpoint and the upstream repo must be fetched). Attach the
original ISIC 2019 dataset (`andrewmvd/isic-2019`) and run all cells.

## Why this run matters

The paper currently has **no modern neural baseline**, and that is the first sentence a
reviewer writes. EditGuard and OmniGuard are the usual comparators and both ship with
`license: null`, so published numbers computed from them would be a licence problem, not
just a scientific one. Meta FAIR's *Watermark Anything* is MIT-licensed and is the clean
alternative. Its weights are fetched here and **never committed**.

## Why this is not a head-to-head ranking

WAM and the detached constructions solve different problems:

| | detached ($t$-bounded, full-grid, Merkle) | WAM |
|---|---|---|
| sidecar bytes | 8,282 – 524,378 | **0** |
| pixel distortion | **none** | nonzero (PSNR/SSIM measured below) |
| detects an edit | yes, by re-hashing | yes, statistically |
| proves an edit | **yes, adversarially** | no — a detector can be fooled |
| survives global ops without the original | yes | tolerant to some, not all |
| message capacity | full digest | 32 bits |

Reporting these in one ranked table would be a category error. They go side by side with
the axes labelled.

## Protocol pinned here

* frozen cohort SHA-256 `{COHORT_SHA256}`, verified before a pixel is read;
* `test_accessed = False`; TRAIN and TEST partitions are never decoded;
* 32-bit message = validation index, so any image's message is checkable by hand;
* `scaling_w = {2.0}`; operator seed `2301 + index`; the same ten operators as the
  detached run **plus** the six M1 localised conditions;
* fidelity recomputed from source vs watermarked RGB here, never quoted from the WAM
  paper;
* localisation thresholds chosen on the **first half** of the cohort and reported on the
  **second half**, so no operating point is earned on the images that produced it;
* intact false-positive rate is **per image, then averaged** — not pooled over pixels.

## What this cannot support

Statistical detection is not cryptographic proof. Zero sidecar bytes is not a
no-distortion result. Validation-split, image-level evidence only: no TEST-split, PH2,
external-cohort or patient-level claim, and the elliptical inpaint is an OpenCV Telea
*surrogate* for lesion removal, not lesion removal.
""")

    add("code", """import os, shutil, subprocess, sys
os.environ['OMP_NUM_THREADS'] = '2'
from pathlib import Path

INPUT = Path('/kaggle/input')
WORK = Path('/kaggle/working')
OUT = WORK / 'wam-mit-validation-500'
PREPARATION = WORK / 'wam-mit-validation-500-preparation'
# The runner creates OUT and refuses to run if it already exists, so PREPARATION must
# NOT be nested inside OUT. It was, in the version that failed on Kaggle.
# Re-entrant: preparation.json is the completion marker, so a half-written preparation
# is discarded rather than trusted. OUT is only removed when there is no summary to
# lose, which means no completed result can be destroyed by a rerun.
if PREPARATION.exists() and not (PREPARATION / 'preparation.json').is_file():
    shutil.rmtree(PREPARATION)
if OUT.exists() and not all((OUT / n).is_file() for n in ('rows.json', 'summary.json')):
    shutil.rmtree(OUT)

# The checkpoint lives only in this session's working directory. It is never written
# anywhere that could be committed, and its digest is recorded in the summary.
CHECKPOINT_DIR = WORK / 'wam-weights'
CHECKPOINT = CHECKPOINT_DIR / 'wam_mit.pth'
WAM_COMMIT = '2c08af04d037d5667c02f6ddebbda9ff04581c3e'

print('GPU:', subprocess.run(['nvidia-smi', '--query-gpu=name,memory.total',
                              '--format=csv,noheader'], capture_output=True, text=True).stdout
      or 'NO GPU VISIBLE - set Accelerator to GPU before running')

try:
    import torch
    print('torch', torch.__version__, '| cuda available:', torch.cuda.is_available())
    assert torch.cuda.is_available(), (
        'No CUDA device. Settings -> Accelerator -> GPU T4 x2, then rerun. CPU would '
        'take many hours and is not what this protocol specifies.')
except ImportError:
    raise SystemExit('torch is not installed in this image; choose a GPU image with PyTorch')

for package in ('opencv-python-headless', 'scikit-image'):
    try:
        __import__({'opencv-python-headless': 'cv2', 'scikit-image': 'skimage'}[package])
    except ImportError:
        subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', package], check=True)
print('Dependencies ready')
""")

    add("code", f"""import base64, hashlib, io, shutil, zipfile
raw = base64.b64decode({base64.b64encode(raw).decode()!r})
assert hashlib.sha256(raw).hexdigest() == {digest!r}, 'embedded source bundle changed'
CODE = WORK / ('wam-code-' + hashlib.sha256(raw).hexdigest()[:12])
if CODE.exists():
    shutil.rmtree(CODE)
CODE.mkdir(parents=True)
with zipfile.ZipFile(io.BytesIO(raw)) as archive:
    archive.extractall(CODE)
cohort = CODE / 'cohort.json'
assert hashlib.sha256(cohort.read_bytes()).hexdigest() == {COHORT_SHA256!r}, 'cohort changed'
sys.path.insert(0, str(CODE))
print('Source bundle verified:', hashlib.sha256(raw).hexdigest())
print('Cohort verified:', {COHORT_SHA256!r})
""")

    add("code", """# Upstream code at a pinned commit, so the architecture matches the weights.
WAM_REPO = WORK / 'watermark-anything'
# Both steps are needed on every run, not just the first: a resumed session can have a
# clone at the wrong revision, and skipping the checkout would then run different code
# from the one recorded in the summary.
if not WAM_REPO.exists():
    subprocess.run(['git', 'clone', '--quiet',
                    'https://github.com/facebookresearch/watermark-anything',
                    str(WAM_REPO)], check=True)
subprocess.run(['git', '-C', str(WAM_REPO), 'fetch', '--quiet', '--depth', '1', 'origin',
                WAM_COMMIT], check=False)
subprocess.run(['git', '-C', str(WAM_REPO), 'checkout', '--quiet', WAM_COMMIT], check=True)
_head = subprocess.run(['git', '-C', str(WAM_REPO), 'rev-parse', 'HEAD'],
                       capture_output=True, text=True, check=True).stdout.strip()
assert _head == WAM_COMMIT, (
    'checked-out revision is ' + _head + ', not the pinned ' + WAM_COMMIT +
    '. The weights are only valid for the architecture at the pinned commit.')
# Do NOT try `pip install -e` here. Upstream ships requirements.txt and no setup.py or
# pyproject.toml at this commit, so an editable install cannot work: it fails with
# "does not appear to be a Python project" before any weight is touched. Upstream's own
# README installs requirements and then imports the package from the checkout, which is
# what happens below via WAM_REPO being on sys.path.
#
# The dependencies are named explicitly rather than pip-installed from requirements.txt,
# because several of those pins are old enough to downgrade the image's numpy, and numpy
# 2 breaks the image's own preinstalled packages. These are the ones inference actually
# imports: omegaconf and einops come from the package itself, and matplotlib + scikit-learn
# + scikit-image come from notebooks/inference_utils.py, whose load_model_from_checkpoint
# the runner calls. torch and torchvision must already be present; they are asserted, not
# installed, because replacing them in a running kernel is not safe.
for _module, _package in (('omegaconf', 'omegaconf'),
                          ('einops', 'einops'),
                          ('matplotlib', 'matplotlib'),
                          ('sklearn', 'scikit-learn'),
                          ('skimage', 'scikit-image')):
    try:
        __import__(_module)
    except ImportError:
        subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', _package], check=True)
try:
    import torch, torchvision
except ImportError as _error:
    raise SystemExit('torch/torchvision missing from this image; pick a GPU image with '
                     'PyTorch rather than installing them into a running kernel: '
                     + str(_error))
print('torch', torch.__version__, '| torchvision', torchvision.__version__,
      '| cuda', torch.cuda.is_available())
# Fail here, with the missing module named, rather than minutes into the run.
import importlib as _importlib
for _name in ('omegaconf', 'einops', 'matplotlib', 'sklearn', 'skimage'):
    _importlib.import_module(_name)
sys.path.insert(0, str(WAM_REPO))
try:
    from watermark_anything.models import Wam, build_embedder, build_extractor
    from notebooks.inference_utils import load_model_from_checkpoint
except ImportError as _error:
    raise SystemExit('the pinned checkout is not importable: ' + str(_error) +
                     '. The package is imported from the checkout directory, not '
                     'installed; check that ' + str(WAM_REPO) + ' is on sys.path.')
print('watermark_anything importable from', WAM_REPO)
licence = (WAM_REPO / 'LICENSE').read_text()
assert 'MIT License' in licence, 'upstream licence is not the MIT text this run assumes'
print('WAM code at', WAM_COMMIT, '| licence: MIT confirmed from the checked-out tree')
print('params.json present:', (WAM_REPO / 'checkpoints' / 'params.json').is_file(),
      '(the model is built from it, not from a bare state dict)')

# No checkpoint has been published for this architecture by the project itself under a
# stable name in every release. Check the well-known location first, then fail with a
# clear message rather than a stack trace: a wrong checkpoint silently invalidates the run.
CHECKPOINT_DIR.mkdir(parents=True, exist_ok=True)
if not CHECKPOINT.is_file():
    import urllib.request
    try:
        urllib.request.urlretrieve(
            'https://dl.fbaipublicfiles.com/watermark_anything/wam_mit.pth', CHECKPOINT)
        print('Downloaded checkpoint to', CHECKPOINT)
    except Exception as error:
        raise SystemExit(
            'Could not fetch wam_mit.pth: ' + str(error) + '\\n'
            'Check that Internet is enabled for this notebook. If the URL has moved, put '
            'the file the WAM README currently names at ' + str(CHECKPOINT) +
            ' by hand and rerun this cell. Do not substitute a different checkpoint and '
            'do not commit weights to Git.')
import hashlib
digest = hashlib.sha256(CHECKPOINT.read_bytes()).hexdigest()
print('Checkpoint SHA-256:', digest)
print('Record this digest with the results; a rerun with different weights is a '
      'different experiment.')
""")

    add("code", """import shutil
free = shutil.disk_usage('/kaggle/working').free
assert free > 8 * 1024**3, f'need at least 8 GiB free; have {free / 1024**3:.1f} GiB'
assert INPUT.is_dir(), 'Attach the ISIC 2019 dataset with Add Input -> Datasets'
import json as _json
_wanted = {r['image_id'] for r in _json.loads(cohort.read_text())['selected']
           if r['split'] == 'validation'}
_present = {p.stem for p in INPUT.rglob('ISIC_*')
            if p.suffix.lower() in ('.jpg', '.jpeg', '.png')}
_missing = sorted(_wanted - _present)
print('Validation images required:', len(_wanted), '| found:', len(_wanted & _present))
assert not _missing, (
    'Missing ' + str(len(_missing)) + ' of ' + str(len(_wanted)) + ' validation images, '
    'first few: ' + str(_missing[:5]) + '. Usually an unextracted .zip or the wrong '
    'attachment. TRAIN and TEST pixels are never opened.')
assert not OUT.exists(), ('The runner refuses an existing OUT. If this fires after a '
                          'completed run, download the export first, then delete '
                          + str(OUT))
""")

    add("code", """# Preparation hashes each prepared 512x512 RGB; the runner checks every image against
# those digests and refuses the run on a mismatch.
# Re-entrant after a crash: preparation.json is the completion marker, so rerunning this
# notebook in the same Kaggle working directory must not fail merely because the prepared
# directory already exists.
if (PREPARATION / 'preparation.json').is_file():
    print('Reusing complete preparation:', PREPARATION)
else:
    subprocess.run([
        sys.executable, str(CODE / 'scripts/prepare_adapted_validation_v2.py'),
        '--manifest', str(cohort),
        '--images', str(INPUT),
        '--out', str(PREPARATION),
        '--source-image-license-reviewed',
        '--authorize-validation-preparation',
    ], check=True)
    print('Prepared validation pixels:', PREPARATION)
""")

    add("code", """# Note the argument order: the runner needs the *directory* named preparation, not the
# JSON file inside it. Passing the file is the mistake that cost time on the M1 runner.
process = subprocess.run([
    sys.executable, str(CODE / 'scripts/experiment_wam_mit_validation.py'),
    '--preparation', str(PREPARATION),
    '--checkpoint', str(CHECKPOINT),
    '--repo', str(WAM_REPO),
    '--out', str(OUT),
    '--device', 'cuda',
    '--cohort-sha256', """ + repr(COHORT_SHA256) + """,
])
print('Exit code:', process.returncode, '(2 = invariant violation; outputs retained)')
# Exit 2 means the run finished and found something it must flag, not that it crashed.
# The whole point of the checks added below is to report a bad measurement rather than
# produce a silent one, so a flagged run must still hand its outputs to the next cell.
# Anything else (1 = error, 3 = refused) is a failure and must stop here.
assert process.returncode in (0, 2), (
    'Run failed for a reason other than an invariant flag; read the log above')
if process.returncode == 2:
    print()
    print('The run completed but flagged an invariant. The export is still written and')
    print('is the honest record of what happened; the reporting cell explains the flags.')
""")

    add("code", """import json
summary = json.loads((OUT / 'summary.json').read_text())
# Two different things, and the difference matters for whether this export is evidence.
#
# invariant_violations is STRUCTURAL: the run contradicts its own protocol (a case battery
# that lost entries, a summary that collapsed names). Any non-zero count means this export
# should not be committed.
#
# measured_flags is a FINDING: the detector's response is anti-correlated with the truth
# mask. That is a property of this checkpoint and it happens on every correct run. It must
# be reported, and it must not read as a broken run.
structural = summary['invariant_violations']
findings = summary.get('flag_count', 0)
if structural:
    print(f"!! {structural} STRUCTURAL invariant violation(s): this run contradicts its")
    print("   own protocol, so do not commit this export. They are listed in full:")
    for violation in summary.get('violation_details', []):
        print('   -', violation.get('reason', violation))
    print()
elif findings:
    print(f"OK: 0 structural violations. {findings} measured flag(s), reported, not errors:")
    for flag in summary.get('measured_flags', []):
        print('   -', flag.get('reason', flag))
    print('   Meaning: the detector marks where the watermark SURVIVES, so on an edit that')
    print('   erased it the response is inverted. Report the pooled AUC; do not report a')
    print('   pooled pixel F1 or IoU from this threshold as a localisation result.')
    print()
else:
    print("OK: 0 structural violations, 0 measured flags.")
    print()

print('FIDELITY (measured here, not quoted)')
fid = summary['fidelity']
print(f"  MSE {fid['mean_mse']:.6f} | PSNR {fid['mean_psnr_db']:.2f} dB "
      f"(min {fid['min_psnr_db']:.2f}) | SSIM {fid['mean_ssim']:.4f} (min {fid['min_ssim']:.4f})")
print()
print('DETECTION')
det = summary['detection']
cov = det.get('embedding_coverage_fraction_median')
if cov is not None:
    print(f"  embedding coverage:               {cov:.3f} of the frame "
          "(pixels outside it carry no watermark)")
# This used to be printed as "intact FPR". It is not a false-positive rate: the mask
# predicts where the watermark lives, so a high value on an intact watermarked image is
# the detector working. It was renamed after the first run reported 1.000 and read as
# the opposite of what it measured.
recall = det.get('watermark_presence_recall_median')
if recall is not None:
    print(f"  watermark presence recall:        {recall:.3f} (median over images)")
print(f"  intact 32-bit message accuracy:   {det['intact_bit_accuracy_mean']:.4f}")
print(f"  embed {det['embed_seconds_mean'] * 1000:.1f} ms | detect {det['detect_seconds_mean'] * 1000:.1f} ms")
print()
print('PER CASE (localisation, computed only inside the embedded region)')
header = (f"{'case':24} {'family':20} {'AUC':>6} {'AP':>6} {'bits':>5} "
          f"{'erased':>7} {'outside':>8} {'ms':>7}")
print(header)
print('-' * len(header))
for case, row in sorted(summary['cases'].items()):
    def fmt(key, places=3, dash='   -'):
        value = row.get(key)
        return f'{value:.{places}f}' if value is not None else dash
    print(f"{case:24} {str(row.get('family', '?')):20} {fmt('mean_auc'):>6} "
          f"{fmt('mean_average_precision'):>6} {fmt('mean_bit_accuracy', 2):>5} "
          f"{fmt('mean_erased_recall'):>7} {fmt('pixels_outside_watermark_fraction'):>8} "
          f"{row.get('mean_detect_seconds', 0) * 1000:>7.1f}")
print()
print("Columns. 'erased' is the mean mask response on the changed pixels inside the "
      "embedded region: the lower it is, the more the edit destroyed the watermark. "
      "'outside' is the fraction of changed pixels outside that region, which cannot "
      "be detected at all and are excluded from AUC/AP rather than scored as misses.")
print()

# An AUC far BELOW 0.5 is not a weak detector; it is an inverted one. The upstream mask
# marks where the watermark survives, so on an edit that erased it the mask is low exactly
# where the truth mask is high. Reporting "AUC 0.002" without saying that invites the
# reader to treat it as a poor score, when the honest statement is that this score answers
# the opposite question. Flag it, and say what the numbers can and cannot support.
inverted = {name: row['mean_auc'] for name, row in summary['cases'].items()
            if row.get('mean_auc') is not None and row['mean_auc'] < 0.35}
if inverted:
    print('INVERTED RESPONSE on', len(inverted), 'of', len(summary['cases']), 'cases:')
    for name, value in sorted(inverted.items(), key=lambda kv: kv[1]):
        print(f"  {name:24} AUC {value:.3f}  (1 - AUC = {1 - value:.3f} as a conventional score)")
    print("  The upstream mask predicts where the watermark SURVIVES. On these edits the")
    print("  watermark is destroyed where the edit is, so the response is anti-correlated")
    print("  with the truth mask by construction. Do not report these as localisation")
    print("  results and do not report them as detector failures: neither reading is true.")
    print()
print('OPERATING POINTS (threshold fitted on intact-image maxima, applied to edited pixels)')
for key, point in summary.get('operating_points', {}).items():
    pooled = point.get('pooled_pixel_auc')
    usable = point.get('interpretable_as_localisation')
    pooled_text = f'{pooled:.4f}' if pooled is not None else '-'
    print(f"  {key:8} target FPR {point['target_fpr']:.2f} | pooled pixel AUC {pooled_text} | "
          f"F1 {point['pixel_f1']:.4f} | IoU {point['pixel_iou']:.4f} | "
          f"localisation result: {'yes' if usable else 'NO - threshold answers a different question'}")
if any(not p.get('interpretable_as_localisation', True)
       for p in summary.get('operating_points', {}).values()):
    print()
    print('  The F1/IoU above are structurally zero and are NOT evidence that the baseline')
    print('  was tested and failed. The threshold is a watermark-presence threshold applied')
    print('  to a tamper question, so the two are answering different things. Re-fit the')
    print('  operating point inside a single case family before quoting an F1 for it.')
print()
print("Read fidelity and detection separately. A small sidecar and a small PSNR cost are "
      "not comparable quantities, and this embedded contract is not ranked against the "
      "detached sidecar.")
""")

    add("code", """# Export the JSON only: no source pixel, no prepared pixel, no weight, no per-image figure.
import hashlib, shutil
export = WORK / 'wam-mit-export'
if export.exists():
    shutil.rmtree(export)
export.mkdir()
manifest = {'schema': 'wam-mit-validation-export-v1', 'files': {}}
for name in ('rows.json', 'summary.json'):
    shutil.copy2(OUT / name, export / name)
    manifest['files'][name] = hashlib.sha256((OUT / name).read_bytes()).hexdigest()
manifest['checkpoint_sha256'] = summary['checkpoint']['sha256']
manifest['checkpoint_url'] = summary['checkpoint']['url']
manifest['checkpoint_commit'] = summary['checkpoint']['commit']
manifest['licence'] = summary['checkpoint']['license']
manifest['cohort_sha256'] = """ + repr(COHORT_SHA256) + """
manifest['limits'] = summary['limits']
# Carry the findings into the manifest. A rerun legitimately records the
# inverted-response finding (it fires on any run where the stored mask marks where the
# watermark survives), and the export must arrive saying so rather than looking clean
# until someone opens summary.json. These are findings, not structural violations:
# invariant_violations stays 0 and the gate item still passes.
manifest['invariant_violations'] = summary['invariant_violations']
manifest['violation_details'] = summary.get('violation_details', [])
manifest['flag_count'] = summary.get('flag_count', 0)
manifest['measured_flags'] = summary.get('measured_flags', [])
assert manifest['checkpoint_sha256'], (
    'the checkpoint digest is empty; a manifest without it cannot show which weights '
    'produced these numbers')
(export / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\\n')
shutil.make_archive(str(WORK / 'wam-mit-export'), 'zip', export)
for path in sorted(export.iterdir()):
    print(path.name, path.stat().st_size, 'bytes')
print('Download:', WORK / 'wam-mit-export.zip')
print()
print('Checkpoint digest to record in LICENSE_COMPLIANCE.md:', manifest['checkpoint_sha256'])
print()
# The gate does not read a zip. It reads three files from the repository, verified against
# the digests in the manifest. Printing the exact rename step here is the difference
# between "an export was produced" and "the gate can see it", and the previous version of
# this notebook left the owner to work that out.
print('TO CLOSE GATE ITEM 7, unzip wam-mit-export.zip into')
print('  deliverables/verification-evidence/kaggle-returns-2026-12-07/')
print('renaming the three files to the wam- prefix, so they land as:')
for name in ('rows.json', 'summary.json', 'manifest.json'):
    print(f'  wam-{name}')
print('Then run: python scripts/check_submission_gate.py')
""")

    add("markdown", """## What to send back

`wam-mit-export.zip` — `rows.json`, `summary.json`, `manifest.json`. Nothing else, and
in particular no prepared pixels and no checkpoint.

## Two numbers to read carefully

1. **Intact FPR.** If it is not near zero at the default threshold, the detector flags
   untouched images and every localisation number below it is inflated. Report it as
   measured.
2. **Operating-point F1 at 1% FPR.** This is the only localisation number that is
   comparable to a deployable setting. The AUC is threshold-free and easier to like; the
   F1 at a fixed false-positive budget is the one that decides whether anyone could use it.

## What must appear beside these numbers

The seven-axis table puts WAM against `full4`, `full16`, `full32`, `bounded289` and the
Merkle comparator on: sidecar bytes, PSNR/SSIM, intact FPR, local IoU/PR-AUC, global
coverage and abstention, embed/sign latency, verify/detect latency. WAM wins the byte
column outright and loses the proof column outright. Say both.
""")
    return {"cells": cells,
            "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python",
                                        "name": "python3"},
                         "language_info": {"name": "python"}},
            "nbformat": 4, "nbformat_minor": 5}


if __name__ == "__main__":
    OUTPUT.write_text(json.dumps(build(), indent=1) + "\n", encoding="utf-8")
    print(OUTPUT)
