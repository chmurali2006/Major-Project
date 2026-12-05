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
    "scripts/prepare_adapted_validation_v2.py",
    "scripts/experiment_adapted_validation_v2.py",
    "scripts/run_adapted_validation_v2.py",
    "scripts/review_adapted_validation_v2.py",
    "scripts/package_validation_results.py",
]


# A fixed timestamp and permission word make the bundle byte-reproducible. Without
# them every rebuild changes the embedded SHA-256, so the notebook shows a spurious
# diff and the digest records a build time rather than a content identity.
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
import subprocess
# Change only OUT if your layout differs.
# Attach the dataset with Add Input -> Datasets -> andrewmvd/isic-2019.
# The images land at INPUT/<dataset-slug>/ISIC_2019_Training_Input/; the code below
# searches recursively, so any nesting depth is fine. If the archive is still a .zip,
# add a cell that extracts it into /kaggle/working first, or unzip it before attaching.
INPUT = Path('/kaggle/input')
OUT = Path('/kaggle/working/adapted-validation-v2-500')
PREPARATION = OUT / 'preparation'   # created by the launcher, not by this notebook

import numpy, PIL, cryptography, sys
# Numba is optional but strongly preferred: it compiles the locator used by
# bounded289. Without it the run still completes with byte-identical output, but
# the attestation records locator_backend='python' and the raw run is slower.
try:
    import numba
    NUMBA = numba.__version__
except Exception:
    subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', 'numba'], check=True)
    import numba
    NUMBA = numba.__version__ + ' (installed at runtime)'
print('Dependencies:', sys.version.split()[0], 'numpy', numpy.__version__,
      'Pillow', PIL.__version__, 'cryptography', cryptography.__version__, 'numba', NUMBA)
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
assert free > 6 * 1024**3, f'need at least 6 GiB free; have {free / 1024**3:.1f} GiB'
assert INPUT.is_dir(), ('Attach the ISIC 2019 dataset with Add Input -> Datasets. '
                        'It must appear under ' + str(INPUT))
import json as _json
_wanted = {r['image_id'] for r in _json.loads(cohort.read_text())['selected']
           if r['split'] == 'validation'}
_present = {p.stem for p in INPUT.rglob('ISIC_*')
            if p.suffix.lower() in ('.jpg', '.jpeg', '.png')}
_missing = sorted(_wanted - _present)
print('Validation images required:', len(_wanted), '| found under', INPUT, ':', len(_wanted & _present))
assert not _missing, (
    'Missing ' + str(len(_missing)) + ' of ' + str(len(_wanted)) + ' fixed validation images, '
    'first few: ' + str(_missing[:5]) + '. The usual cause is that the attached archive is still '
    'a .zip, or it is attached under a different input than /kaggle/input. Only validation IDs are '
    'needed here; TRAIN and TEST pixels are never opened.')
# The launcher creates PREPARATION itself: it verifies the frozen cohort digest,
# writes the authorization attestations the runner requires, and refuses to
# overwrite an existing directory. Do not pre-build it with another script.
print('Preparation will be built by the launcher into:', PREPARATION)
""")

    add("code", """# The launcher refuses a wrong cohort digest, an existing OUT, or a missing attestation.
# Do not pass --preparation/--reuse-prepared here: those tell the launcher to skip
# building the preparation, and nothing has built it yet. Let it create OUT/preparation.
process = subprocess.run([
    sys.executable, str(CODE / 'scripts/run_adapted_validation_v2.py'),
    '--manifest', str(cohort),
    '--images', str(INPUT),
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
assert attestation['observed_rows'] == attestation['expected_rows'], (
    'Row-count mismatch: the run is incomplete, so the table cells stay unmeasured')
print('Locator backend:', attestation['locator_backend'], '(record this in the PR)')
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
