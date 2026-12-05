"""Build the self-contained Kaggle notebook for adapted-validation-v2.

The notebook embeds a source ZIP at build time (so a fresh Kaggle session needs no
network or repository checkout), pins the frozen cohort SHA-256, keeps
``test_accessed=False`` and both authorization attestations, and exports the
public-key fingerprint out of band with the results.
"""
import base64
import hashlib
import io
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "deliverables/kaggle_adapted_validation_v2.ipynb"
COHORT = "deliverables/verification-evidence/adapted-isic2019-cohort-v1.json"
COHORT_SHA256 = "c524a43fce2951dbd68514a94d60610a8daa4f88fd40b8b93c53ee1f03f5aa42"
FILES = [
    "src/__init__.py", "src/signed_manifest.py", "src/binary_signed_grid.py",
    "src/index_syndrome.py", "src/sparse_refinement.py", "src/bounded_syndrome.py",
    "src/bounded_acceleration.py", "src/paper_aligned_operators.py",
    "src/persistence.py", "src/paired_coding_analysis.py",
    "scripts/prepare_adapted_isic_cohort.py",
    "scripts/prepare_adapted_validation_v2.py",
    "scripts/experiment_adapted_validation_v2.py",
    "scripts/run_adapted_validation_v2.py",
    "scripts/review_adapted_validation_v2.py",
    "scripts/package_validation_results.py",
]


def bundle() -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in FILES:
            archive.writestr(name, (ROOT / name).read_bytes())
        archive.writestr("cohort.json", (ROOT / COHORT).read_bytes())
    return buffer.getvalue()


def build() -> dict:
    raw = bundle()
    digest = hashlib.sha256(raw).hexdigest()
    cells = []

    def add(kind, text):
        cells.append({"cell_type": kind, "metadata": {}, "source": text.splitlines(True),
                      **({"outputs": [], "execution_count": None} if kind == "code" else {})})

    add("markdown", f"""# Adapted-validation-v2 — five Track A configurations on the 500-image ISIC 2019 validation split

CPU only. Attach the original ISIC 2019 dataset (Kaggle: `andrewmvd/isic-2019`) and run all cells.
No TEST or PH2 pixel is opened by any code in this notebook.

**What this produces:** 500 validation images x 10 fixed operators x 5 configurations
(`full4`, `full8`, `full16`, `full32`, `bounded289` with the accelerated backend)
= 25,000 verification rows, with per-image signed packets, a returned public key and
its SHA-256 fingerprint, an environment record naming the locator backend, and
independent ZIP parts below 90 MB for upload.

**Protocol facts pinned in this notebook**

* frozen cohort SHA-256 `{COHORT_SHA256}` (verified before any pixel is hashed);
* `test_accessed = False`; TRAIN/TEST partitions are never decoded;
* operator seed rule `2301 + validation index`; exact decoded-RGB truth, not semantic truth;
* byte-identical packets between the reference and accelerated backends are asserted by the
  benchmark, not assumed here; this run records which backend served it.

**Limits to keep in any write-up:** validation/development evidence only; image-level
descriptive intervals, not patient-level inference; the returned public key binds this
return internally and does not authenticate the issuer; wall-clock seconds are not
cryptographic attestation; a local Gaussian-blur surrogate is not lesion removal.
""")

    add("code", """import os
os.environ['OMP_NUM_THREADS'] = '2'
os.environ['MKL_NUM_THREADS'] = '2'
from pathlib import Path

COHORT_SHA256 = '""" + COHORT_SHA256 + """'
# Change only these three paths if your layout differs.
PREPARATION = Path('/kaggle/working/adapted-isic2500-preparation-v2')
OUT = Path('/kaggle/working/adapted-validation-v2-500')
INPUT = Path('/kaggle/input')          # attached original ISIC 2019 dataset
PREPARED_IMAGES = Path('/kaggle/working')  # fallback image root if preparation already exists

import numpy, PIL, cryptography, sys
print('Dependencies:', sys.version.split()[0], numpy.__version__, PIL.__version__, cryptography.__version__)
assert not OUT.exists(), 'Choose a fresh OUT; this notebook never overwrites earlier results'
print('test_accessed = False (declared and enforced by the runner)')
""")

    add("code", f"""import base64, hashlib, io, subprocess, sys, zipfile
raw = base64.b64decode({base64.b64encode(raw).decode()!r})
assert hashlib.sha256(raw).hexdigest() == {digest!r}, 'embedded source bundle changed'
CODE = Path('/kaggle/working/adapted-validation-v2-code-' + hashlib.sha256(raw).hexdigest()[:12])
if CODE.exists():
    import shutil
    shutil.rmtree(CODE)
CODE.mkdir(parents=True)
with zipfile.ZipFile(io.BytesIO(raw)) as archive:
    archive.extractall(CODE)
cohort = CODE / 'cohort.json'
assert hashlib.sha256(cohort.read_bytes()).hexdigest() == COHORT_SHA256, 'cohort manifest changed'
print('Source bundle verified:', hashlib.sha256(raw).hexdigest())
print('Cohort verified:', COHORT_SHA256)
""")

    add("code", """import shutil
free = shutil.disk_usage('/kaggle/working').free
assert free > 6 * 1024**3, f'need at least 6 GiB free for preparation, packets and maps; have {free / 1024**3:.1f} GiB'
image_root = INPUT
if not (PREPARATION / 'preparation.json').is_file():
    assert INPUT.is_dir(), 'Attach the original ISIC 2019 dataset under /kaggle/input'
    print('Rebuilding the identical fixed 2,500-image cohort; no replacements or split changes.', flush=True)
    subprocess.run([sys.executable, str(CODE / 'scripts/prepare_adapted_isic_cohort.py'),
                    '--manifest', str(cohort), '--images', str(INPUT), '--out', str(PREPARATION)], check=True)
else:
    print('Reusing existing preparation:', PREPARATION)
print('Preparation ready:', (PREPARATION / 'preparation.json').is_file())
""")

    add("code", """# The launcher refuses a wrong cohort digest, an existing OUT, or a missing attestation.
process = subprocess.run([
    sys.executable, str(CODE / 'scripts/run_adapted_validation_v2.py'),
    '--manifest', str(cohort),
    '--images', str(INPUT),
    '--preparation', str(PREPARATION),
    '--reuse-prepared',
    '--out', str(OUT),
    '--source-image-license-reviewed',
    '--authorize-validation-only-run',
])
print('Exit code:', process.returncode, '(3 = preconditions unmet, 2 = invariant violation; retain outputs either way)')
assert process.returncode == 0, 'Validation run did not complete cleanly; inspect the log above'
""")

    add("code", """import json
RUN = OUT / 'run'
attestation = json.loads((RUN / 'attestation.json').read_text())
print(json.dumps({k: attestation[k] for k in
                  ('cohort_sha256', 'test_accessed', 'expected_images', 'expected_rows',
                   'observed_rows', 'invariant_violations', 'locator_backend')}, indent=2))
fingerprint = attestation['public_key']['sha256']
(RUN / 'PUBLIC_KEY_FINGERPRINT.txt').write_text(
    'public-key.bin SHA-256: ' + fingerprint + '\\n'
    'Record this value out of band now. The digest binds this return internally;\\n'
    'it does NOT authenticate the issuer identity.\\n')
print('PUBLIC KEY FINGERPRINT (record out of band):', fingerprint)
assert attestation['test_accessed'] is False
assert attestation['invariant_violations'] == 0, 'Invariant violations present; do not report these rows'
""")

    add("code", """# Independent ZIP parts, each below 90 MB. Upload ALL parts; never upload prepared pixels.
subprocess.run([sys.executable, str(CODE / 'scripts/package_validation_results.py'),
                '--out', str(RUN), '--code', str(CODE), '--preparation', str(PREPARATION)], check=True)
print('Completed summary:', (RUN / 'summary.json').read_text() if (RUN / 'summary.json').exists() else 'INCOMPLETE')
try:
    from IPython.display import FileLink, display
except ImportError:
    FileLink = str
    display = print
for part in sorted(OUT.parent.glob(OUT.name + '-results-part*.zip')):
    print(part.name, part.stat().st_size, 'bytes')
    display(FileLink(str(part)))
print('Use Save Version / Save & Run All to retain Kaggle outputs.')
""")

    add("markdown", """## What must accompany these results

1. `public-key.bin`, `public-key.sha256`, and the fingerprint printed above, sent through a
   channel separate from the results archive.
2. `environment.json` (names the locator backend; a pure-Python run and a compiled run are
   both acceptable but must be labeled).
3. `attestation.json` (cohort digest, `test_accessed = False`, row counts, invariant count).
4. Every ZIP part, including parts from an incomplete run.

## What these results cannot support

* No TEST-split, PH2, or external-cohort generalization claim.
* No patient-level interval: the ISIC 2019 cohort carries no usable patient grouping here.
* No clinical-utility, diagnostic-preservation or SOTA claim.
* No claim that a fine map is pixel-exact: maps are tile-granular.
""")
    return {"cells": cells,
            "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                         "language_info": {"name": "python"}},
            "nbformat": 4, "nbformat_minor": 5}


if __name__ == "__main__":
    OUTPUT.write_text(json.dumps(build(), indent=1) + "\n", encoding="utf-8")
    print(OUTPUT)
