#!/usr/bin/env python3
"""Build the M3b notebook: close the four protocol cases the classifier archive lacks.

``classifier-mechanism-v1`` carries ECE, Brier, AUC and the reconstructed logit margin for
the frozen classifiers over ten operators, but four protocol cases are missing:
``copy64``, ``ellipse_inpaint``, ``wam_mit_intact``, ``wam_mit_jpeg70``. The first two need
the M1 multi-scale edits; the last two need a WAM watermark applied before the operator.
None of that exists in the returned classifier archive, so the gate item stays blocked.

This notebook produces exactly those four cases and, for each, the *probabilities* the
classifiers emit. It does not retrain anything and does not touch the closed holdout: it
takes the 500 validation images, applies a deterministic edit, and runs the two frozen
checkpoints on the result.

The weights are never committed. The notebook asserts them and refuses to run without
them, on the same contract as every other hand-off in this repository.

Usage:  python scripts/build_classifier_missing_cases_notebook.py
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "deliverables" / "kaggle_classifier_missing_cases.ipynb"

COHORT_SHA256 = "c524a43fce2951dbd68514a94d60610a8daa4f88fd40b8b93c53ee1f03f5aa42"
WAM_COMMIT = "2c08af04d037d5667c02f6ddebbda9ff04581c3e"
CASES = ("copy64", "ellipse_inpaint", "wam_mit_intact", "wam_mit_jpeg70")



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
    names = _module_closure(("multiscale_edits", "paper_aligned_operators",
                                        "wam_metrics", "isic_classifier_training"))
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        # Fixed timestamps and permissions so a rebuilt notebook is byte-identical when
        # the inputs did not change (see build_siim_patient_bootstrap_notebook.py).
        def _add_frozen(path: Path, arcname: str) -> None:
            info = zipfile.ZipInfo(arcname, date_time=(2020, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, path.read_bytes())
        _add_frozen(ROOT / "src" / "__init__.py", "src/__init__.py")
        for name in names:
            _add_frozen(ROOT / name, name)
        _add_frozen(ROOT / "deliverables" / "verification-evidence"
                    / "kaggle-returns-2026-12-07" / "m1-manifest.json",
                    "cohort-anchor.json")
        # The frozen validation cohort and its deterministic preparer. The notebook used
        # to demand a preparation.json attached from another hand-off, but those exports
        # do not contain one; preparing locally from the same pinned cohort yields the
        # same digests and removes the hand-off entirely.
        _add_frozen(ROOT / "deliverables" / "verification-evidence"
                    / "adapted-isic2019-cohort-v1.json", "cohort.json")
        _add_frozen(ROOT / "scripts" / "prepare_adapted_validation_v2.py",
                    "scripts/prepare_adapted_validation_v2.py")
    return buffer.getvalue()


def add(cells: list[dict], kind: str, source: str) -> None:
    cells.append({"cell_type": kind, "metadata": {},
                  "source": source.splitlines(keepends=True)})


def build() -> dict:
    raw = bundle()
    digest = hashlib.sha256(raw).hexdigest()
    cells: list[dict] = []

    add(cells, "markdown", f"""# Four missing protocol cases: classifier response under M1 and WAM edits

The dermoscopy-justification gate item needs AUC, ECE, Brier and the logit margin for every
case the protocol names. Four are missing from the returned classifier archive:

| case | what it is | why it was missing |
|---|---|---|
| `copy64` | 64x64 self-copy (M1) | the multi-scale battery ran after the classifier return |
| `ellipse_inpaint` | Telea elliptical inpaint (M1) | same |
| `wam_mit_intact` | WAM watermark, no operator | needs the neural embedder |
| `wam_mit_jpeg70` | WAM watermark, then JPEG 70 | same |

This notebook produces exactly those four and records the classifiers' probabilities on
them. Nothing is retrained, nothing is selected on these results, and no TEST pixel or PH2
image is opened.

**What must be attached**

* ISIC 2019 (`andrewmvd/isic-2019`) -- source pixels. The notebook prepares the 500
  validation images itself from the frozen, digest-pinned cohort (the same preparation the
  M1/WAM batteries used), so no `preparation.json` needs to be attached from anywhere.
* The two T1 augmented checkpoints in `t1-checkpoints-v1.zip`: `densenet121_aug/best.pt`
  and `resnet50_aug/best.pt`. **These are not and never will be in Git.** The historical
  baseline is not loaded: its ten-operator decomposition already exists, and this hand-off
  supplies the four cases that are missing across the protocol.
* For the two WAM cases (optional): the upstream checkout at `{WAM_COMMIT[:12]}` and
  `wam_mit.pth`. Without them the two WAM cases are reported as unavailable rather than faked.

Everything runs on CPU. The WAM embedder is the only heavy part and it is two passes over
500 images. Re-running after a crash is safe: a completed preparation is reused.
""")

    add(cells, "code", f"""import base64, hashlib, io, json, os, sys, zipfile
from pathlib import Path
os.environ['OMP_NUM_THREADS'] = '2'

WORK = Path('/kaggle/working')
INPUT = Path('/kaggle/input')
COHORT_SHA256 = {COHORT_SHA256!r}

def find(*names):
    \"\"\"Locate an attached input by filename, wherever Kaggle nested it.\"\"\"
    for name in names:
        hits = sorted(INPUT.rglob(name))
        if hits:
            return hits[0]
    return None

# Locate the pixel tree by content, not by a folder name that differs between copies of the
# dataset. A fixed name is a good way to be wrong on someone else's Kaggle account.
candidates = [p for p in sorted(INPUT.rglob('ISIC_2019_Training_Input')) if p.is_dir()]
if not candidates:
    candidates = [p for p in sorted(INPUT.rglob('*'))
                  if p.is_dir() and next(iter(p.glob('ISIC_*.jpg')), None) is not None]
assert candidates, ('Attach the ISIC 2019 dataset (andrewmvd/isic-2019) with '
                    'Add Input -> Datasets, then rerun: no directory holding ISIC_*.jpg '
                    'files was found under ' + str(INPUT))
IMAGES = candidates[0]
print('source pixels:', IMAGES)
print('attached under /kaggle/input:', sorted({{p.name for p in INPUT.iterdir()}}))
""")

    add(cells, "code", f"""# The modules this notebook needs, verified before anything is imported. A bundle that
# changed is a different experiment, so the digest is pinned rather than trusted.
raw = base64.b64decode('{base64.b64encode(raw).decode()}')
assert hashlib.sha256(raw).hexdigest() == {digest!r}, 'embedded source bundle changed'
CODE = WORK / ('missing-cases-' + hashlib.sha256(raw).hexdigest()[:12])
if CODE.exists():
    import shutil; shutil.rmtree(CODE)
CODE.mkdir(parents=True)
with zipfile.ZipFile(io.BytesIO(raw)) as archive:
    archive.extractall(CODE)
# The anchor is the M1 manifest. Its two file digests pin which returned run produced the
# cohort these cases belong to; if either is wrong this is a different experiment.
_anchor = json.loads((CODE / 'cohort-anchor.json').read_text())
assert _anchor['cohort_sha256'] == COHORT_SHA256, 'anchor cohort digest differs'
assert set(_anchor['files']) == {{'rows.json', 'summary.json'}}, _anchor['files']
sys.path.insert(0, str(CODE))
from src import multiscale_edits as E
print('source bundle verified:', hashlib.sha256(raw).hexdigest())
print('M1 conditions:', E.CONDITIONS)
""")

    add(cells, "code", """# The preparation pins each validation image's exact RGB. It is rebuilt HERE from the
# frozen cohort rather than handed over from another notebook run. An earlier version
# required the owner to attach the preparation.json written by the M1 hand-off, but the
# wam-mit-export.zip and multiscale-edits-v3-export.zip files do NOT contain preparation.json,
# so the only file an owner could attach was the one inside the classifier-training archive
# (adapted-isic2500-classifier-v1-results.zip) -- which is the classifier-training cohort
# manifest, not the validation hand-off, and failed the schema check with 'it has
# schema=adapted-isic2019-preparation-v1 ... no ready_for_validation'. The preparer is
# deterministic and digest-pinned, so preparing locally yields the same digests.
import json
import subprocess

PREPARATION = WORK / 'classifier-missing-cases-preparation'
preparation = PREPARATION / 'preparation.json'
if PREPARATION.exists() and not preparation.is_file():
    # A previous run died mid-preparation: the directory exists but is incomplete. The
    # preparer refuses to overwrite an existing directory, so rerunning would fail with
    # "new output directory required". An incomplete preparation is safe to delete; the
    # complete one (preparation.json present) is never touched.
    import shutil
    shutil.rmtree(PREPARATION)
if preparation.is_file():
    print('reusing complete preparation:', PREPARATION)
else:
    subprocess.run([sys.executable, str(CODE / 'scripts/prepare_adapted_validation_v2.py'),
                    '--manifest', str(CODE / 'cohort.json'),
                    '--images', str(IMAGES),
                    '--out', str(PREPARATION),
                    '--source-image-license-reviewed',
                    '--authorize-validation-preparation'], check=True)

prep = json.loads(preparation.read_text())
# Local preparation is expected to satisfy this by construction; the check stays as an
# invariant so a doctored or partial preparation cannot be scored silently.
assert prep.get('ready_for_validation') is True, (
    'local preparation did not mark itself ready_for_validation: it has '
    f"schema={prep.get('schema')!r} and keys {sorted(prep)}. The embedded preparer is"
    ' digest-pinned; a mismatch means the bundle changed and must be rebuilt.')
attest = prep.get('authorization_attestations', {})
assert attest.get('source_image_license_reviewed') and \
       attest.get('validation_preparation_authorized'), \
       'preparation lacks the source/licence attestations'

selected = [row for row in prep['selected'] if row.get('split') == 'validation']
assert len(selected) == 500, f"validation split has {len(selected)} images, expected 500"
print('validation images:', len(selected))
""")

    add(cells, "code", """# The two frozen checkpoints. They are not in Git and never will be; the notebook stops
# here rather than silently scoring one model and calling it the two-model protocol.
#
# Two architectures are involved, and `load_frozen_densenet` builds only DenseNet. The first
# draft of this cell sent the ResNet checkpoint through it and got a 700-line missing-keys
# traceback, which is a confusing way to learn the loader is architecture-specific.
#
# The graph is built with weights=None on purpose. Every weight is then overwritten by the
# strict state_dict load, so downloading ImageNet initialisation would be 100 MB of network
# traffic that changes nothing -- and a network failure there would kill the run after the
# corpus had already been read. The repository's training code uses IMAGENET1K_V1/V2
# initialisation; the checkpoint is the authority here, not the initialisation.
import torch
from torchvision.models import densenet121, resnet50

# Locate the checkpoints by WHAT THEY SAY ABOUT THEMSELVES, not by filename. Filenames
# cannot do this job: t1-checkpoints-v1.zip ships densenet121_aug/best.pt and
# resnet50_aug/best.pt, and the baseline results archive ships a bare best.pt at its root.
# Every one of them is named best.pt. The previous version looked for
# 'densenet121_base_best.pt' and friends, which no produced archive contains, so this cell
# would have stopped with "attach the best.pt files" on an owner who had attached them all.
#
# Architecture alone is still not enough, because the baseline is ALSO DenseNet-121. The
# training protocol is the authority, and both runs write one:
#   baseline -> schema 'adapted-isic-classifier-training-v1', augmentation 'none'
#   T1 run   -> schema 't1-multi-architecture-v1',        flips/turn/jitter, per arm
# Reading it places each file by what it says about itself, and the state_dict keys are
# cross-checked against the declared arm so a mislabelled file cannot be loaded silently.
import zipfile as _zipfile

def _architecture(state_dict):
    keys = list(state_dict)
    if any(k.startswith('features.denseblock1') for k in keys):
        return 'densenet121'
    if any(k.startswith('layer1.0.conv1') for k in keys):
        return 'resnet50'
    return None

def _scan_checkpoints():
    # Every checkpoint-looking file, as (hint, archive_or_None, member, loader). The loader
    # is a thunk so a zip member is read only once inspected, and it reopens the archive by
    # path: a ZipFile handle does not survive the scan, and a document-format input is a
    # directory rather than a zip, so handles are best not kept at all.
    found = []
    for path in sorted(INPUT.rglob('*.pt')):
        if path.is_file():
            found.append((str(path.parent.name), None, path, lambda p=path: p.read_bytes()))
    for archive in sorted(INPUT.rglob('*.zip')):
        try:
            with _zipfile.ZipFile(archive) as z:
                members = [m for m in z.namelist() if Path(m).name == 'best.pt']
        except (OSError, _zipfile.BadZipFile):
            continue
        for member in members:
            found.append((Path(member).parent.name or archive.stem, str(archive), member,
                          lambda a=str(archive), m=member: _zipfile.ZipFile(a).read(m)))
    return found

# Only the two augmented checkpoints are needed here. The baseline already produced metrics
# in the returned archive, so demanding it would force a rerun of a model whose numbers
# already exist and are digest-pinned.
WANTED = ('densenet121_aug', 'resnet50_aug')
WEIGHTS, seen = {}, []
for hint, archive, member, load in _scan_checkpoints():
    try:
        state = torch.load(io.BytesIO(load()), map_location='cpu', weights_only=True)
    except Exception:
        continue                      # not a torch checkpoint; some inputs hold several files
    if not isinstance(state, dict) or 'state_dict' not in state:
        continue
    protocol = state.get('protocol') or {}
    schema, label = protocol.get('schema'), protocol.get('architecture')
    seen.append((hint, schema, label, _architecture(state['state_dict'])))
    if schema != 't1-multi-architecture-v1' or label not in WANTED or label in WEIGHTS:
        del state                 # baseline, foreign checkpoint, or a duplicate arm
        continue
    WEIGHTS[label] = (str(member if archive is None else f'{archive}!{member}'), load, state)
print('checkpoints found (folder -> protocol schema -> arm -> architecture from weights):')
for entry in seen:
    print('  ' + ' | '.join(str(part) for part in entry))
missing = sorted(set(WANTED) - set(WEIGHTS))
assert not missing, (f'no checkpoint for {missing}. Attach t1-checkpoints-v1.zip from the '
                     'multi-architecture run (it holds densenet121_aug/best.pt and '
                     f'resnet50_aug/best.pt). Found: {seen}')
print()
for name in sorted(WEIGHTS):
    print(f'{name:18} {WEIGHTS[name][0]}')
print()
print('Record these digests in your run notes; the report cell writes them into the export.')
""")

    add(cells, "code", """# The two WAM cases need the embedder. Assert the checkout and the weights rather than
# installing torch, which is already in the image and must not be replaced.
import hashlib
from pathlib import Path

wam_repo = None
for candidate in sorted(Path('/kaggle/input').rglob('watermark-anything')):
    if (candidate / 'watermark_anything').is_dir():
        wam_repo = candidate
        break
if wam_repo is None:
    # Idempotent: Kaggle keeps /kaggle/working between runs, so a bare `git clone` fails
    # with "destination already exists" on the second run -- which is exactly the run you
    # need after a first one died. Reuse an existing checkout and only fetch when missing.
    import subprocess
    clone = WORK / 'watermark-anything'
    if (clone / '.git').is_dir():
        # Best effort: the checkout below is what actually pins the commit, and it works
        # offline as long as the pin already exists locally. Requiring the fetch to
        # succeed would kill the run on a GitHub outage or an expired session.
        subprocess.run(['git', '-C', str(clone), 'fetch', '--quiet', 'origin'], check=False)
    else:
        subprocess.run(['git', 'clone', '--quiet',
                        'https://github.com/facebookresearch/watermark-anything', str(clone)],
                       check=True)
    subprocess.run(['git', '-C', str(clone), 'checkout', '--quiet', WAM_COMMIT_PIN], check=True)
    wam_repo = clone

# The WAM weights are optional HERE, unlike in the WAM notebook: this notebook's other two
# cases are still worth producing without them, and the two WAM cases are then reported as
# unavailable rather than dropped in silence. In the WAM battery itself the weights are
# mandatory, because that notebook has no other purpose.
wam_weights = find('wam_mit.pth')
if wam_weights:
    print('checkout :', wam_repo)
    print('weights  :', wam_weights, hashlib.sha256(wam_weights.read_bytes()).hexdigest()[:16])
else:
    print('wam_mit.pth not attached; the two WAM cases will be listed as unavailable.')
    print('  get it from dl.fbaipublicfiles.com/watermark_anything/wam_mit.pth (MIT)')
""".replace("WAM_COMMIT_PIN", repr(WAM_COMMIT)))

    add(cells, "code", """# Build the four cases, one image at a time, and score them.
#
# The edit is applied to the SOURCE image, exactly as the M1 and WAM batteries do, so the
# classifier sees the same pixel distribution it was trained on rather than a re-encoded
# copy. Determinism comes from the same seeds the other batteries use:
#   copy64 / ellipse_inpaint -> E.operator(source, E.SEED_BASE + index, case)
#   wam_mit_intact           -> embed(source, deterministic_message(index))
#   wam_mit_jpeg70           -> embed, then O's jpeg70 operator
import time
import numpy as np
from PIL import Image
from src.paper_aligned_operators import operators
from src.isic_classifier_training import MEAN, STD

# Every case the decomposition needs, not only the missing four. The margin decomposition is
# defined as a CONTRAST against intact, so an export without an intact baseline cannot be
# turned into the artifact this hand-off exists to produce. `intact` is measured on the source
# pixels themselves.
CASES = ('intact', 'copy64', 'ellipse_inpaint', 'wam_mit_intact', 'wam_mit_jpeg70')
MISSING_CASES = ('copy64', 'ellipse_inpaint', 'wam_mit_intact', 'wam_mit_jpeg70')
MESSAGE_BITS = 32

def deterministic_message(index):
    return [int(bit) for bit in format(index, '032b')]

# The loader refuses a checkpoint trained on a cohort other than the one passed here. The
# split hash the training run recorded is not in the returned classifier archive, so it is
# read from the checkpoint's own protocol rather than assumed to equal the M1 manifest
# digest -- asserting COHORT_SHA256 there would fail on a correct checkpoint for a reason
# that has nothing to do with this run.
# The checkpoint name says which training run produced it, not which graph it is. Declaring
# the mapping explicitly is the difference between "we know these are both DenseNet-121" and
# "we guessed from the name", and a wrong guess here produces a missing-keys traceback or,
# worse, a silently mis-head-ed model.
ARCHITECTURE = {'densenet121_aug': 'densenet121', 'resnet50_aug': 'resnet50'}
assert set(ARCHITECTURE) == set(WEIGHTS), (sorted(ARCHITECTURE), sorted(WEIGHTS))


def build(architecture):
    if architecture == 'resnet50':
        model = resnet50(weights=None)
        model.fc = torch.nn.Linear(model.fc.in_features, 2)
    elif architecture == 'densenet121':
        model = densenet121(weights=None)
        model.classifier = torch.nn.Linear(model.classifier.in_features, 2)
    else:
        raise ValueError(f'unsupported architecture {architecture!r}')
    return model

models = {}
for name, (source, load, state) in WEIGHTS.items():
    # The digest is over the checkpoint bytes, whichever container they came out of, so a
    # zip member and a loose file with the same weights record the same identity.
    digest = hashlib.sha256(load()).hexdigest()
    protocol = state['protocol']
    trained_on = protocol['cohort_sha256']
    # Class order, preprocessing and cohort are the properties that make a number comparable,
    # so they are checked here too. The T1 checkpoint records its protocol as counts and
    # digests, not id lists: train/validation/test split overlap was enforced at training
    # time (multi_arch_classifier.fit_one refuses on overlap), and the frozen cohort digest
    # is checked here, so the checkpoint must have been trained against THIS preparation's
    # cohort. A checkpoint trained on anything else stops the run.
    assert protocol['class_names'] == ['nonMEL', 'MEL'], (name, protocol['class_names'])
    assert protocol['input_size'] == 512, (name, protocol['input_size'])
    assert trained_on == COHORT_SHA256, (name, trained_on)
    assert protocol.get('train_n') == 1500 and protocol.get('validation_n') == 500, (
        name, protocol.get('train_n'), protocol.get('validation_n'))
    assert protocol.get('test_accessed') is False, (name, 'checkpoint accessed the test split')

    # Cross-check the declaration against what the weights themselves say. If these
    # disagree the file was mislabelled, and building the declared graph would produce
    # either a missing-keys traceback or a silently wrong model.
    architecture = ARCHITECTURE[name]
    assert _architecture(state['state_dict']) == architecture, (
        name, 'checkpoint weights are not', architecture)
    model = build(architecture)
    model.load_state_dict(state['state_dict'], strict=True)
    model.to('cpu').eval()
    for parameter in model.parameters():
        parameter.requires_grad_(False)
    identity = {'checkpoint_sha256': digest, 'selected_epoch': state['epoch'],
                'architecture': architecture, 'cohort_sha256': trained_on,
                'class_names': protocol['class_names'], 'input_size': protocol['input_size']}
    models[name] = (model, identity)
    print(f'loaded {name}: {architecture}, epoch {identity["selected_epoch"]}, '
          f'cohort {trained_on[:16]}')
    del state
print()
print('The cases use the M1 validation manifest:', COHORT_SHA256[:16])

def predict(model, rgb):
    import torch
    value = torch.tensor(rgb.transpose(2, 0, 1).copy(), dtype=torch.float32)[None] / 255.
    mean = torch.tensor(MEAN, dtype=torch.float32)[None, :, None, None]
    std = torch.tensor(STD, dtype=torch.float32)[None, :, None, None]
    with torch.no_grad():
        probability = model((value - mean) / std).softmax(1).numpy()[0]
    assert probability.shape == (2,) and np.isfinite(probability).all()
    return probability

# Only the WAM embedder is optional: if its checkout or weights are absent the two WAM
# cases are reported as unavailable rather than silently replaced by something else.
#
# The model is built through upstream's own loader. An earlier draft imported `WAM` and
# `create_model_from_config` from `watermark_anything`, which does not export them: the
# cell would have raised at import and the two cases would have vanished behind a bare
# `except`.
backend = None
try:
    if wam_weights is None:
        raise RuntimeError('wam_mit.pth was not attached')
    from notebooks.inference_utils import load_model_from_checkpoint
    from watermark_anything.data.transforms import default_transform, unnormalize_img
    previous_cwd = Path.cwd()
    try:
        os.chdir(wam_repo)                    # params.json names configs relative to the repo
        wam_model = load_model_from_checkpoint(
            str(Path(wam_repo) / 'checkpoints' / 'params.json'), str(wam_weights))
    finally:
        os.chdir(previous_cwd)
    wam_model = wam_model.to(torch.device('cpu')).eval()
    for parameter in wam_model.parameters():
        parameter.requires_grad_(False)

    def embed(rgb, message):
        from PIL import Image
        image = Image.fromarray(np.asarray(rgb, np.uint8)).convert('RGB')
        tensor = default_transform(image).unsqueeze(0)
        with torch.no_grad():
            outputs = wam_model.embed(tensor, torch.tensor([message], dtype=torch.float32))
        # Upstream composites through the predicted mask: uncovered pixels keep the
        # source. Returning the raw model output would differ at every pixel.
        mask = outputs['preds'][:, 0:1]
        blended = mask * outputs['imgs_w'] + (1 - mask) * tensor
        array = (unnormalize_img(blended).clamp(0, 1) * 255).round()
        return array.to(torch.uint8).permute(0, 2, 3, 1).numpy()[0]
    backend = embed
    print('WAM embedder ready')
except Exception as error:
    print('WAM embedder unavailable; its two cases will be listed as unavailable.')
    print('  reason:', type(error).__name__, error)
""")

    add(cells, "code", """rows = []
# Resolve source pixels RECURSIVELY, exactly as the preparation step did. A direct
# IMAGES / f'{image_id}.jpg' join misses images one level deeper in the tree, which is
# what produced 'source image for ISIC_0028294 not found under .../ISIC_2019_Training_Input'
# on a corpus the preparer had just validated as complete.
by_id = {}
for path in IMAGES.rglob('*'):
    if path.is_file() and path.suffix.lower() in ('.jpg', '.jpeg', '.png'):
        by_id.setdefault(path.stem, []).append(path)
resolved = {}
for entry in selected:
    match = by_id.get(entry['image_id']) or []
    assert len(match) == 1, (entry['image_id'] + ': expected exactly one source image under '
                             + str(IMAGES) + ', found ' + str(len(match))
                             + '. The tree changed after preparation; wipe '
                             + '/kaggle/working/classifier-missing-cases-preparation and rerun.')
    resolved[entry['image_id']] = match[0]
print('resolved source pixels for', len(resolved), 'validation images')

# The label comes from the preparation manifest, never from the filename or a guess.
FAMILY = {'intact': 'intact',
          'copy64': 'multiscale_localised', 'ellipse_inpaint': 'multiscale_localised',
          'wam_mit_intact': 'wam_intact', 'wam_mit_jpeg70': 'wam_benign'}
missing_labels = [e['image_id'] for e in selected if e.get('melanoma_label') is None]
assert not missing_labels, (
    'preparation.json has no melanoma_label for ' + str(len(missing_labels)) +
    ' validation images (e.g. ' + str(missing_labels[:3]) + '); ECE and Brier need it')
started = time.perf_counter()
for index, entry in enumerate(selected):
    image_id = entry['image_id']
    label = int(entry['melanoma_label'])
    path = resolved[image_id]
    with Image.open(path) as handle:
        source = np.array(handle.convert('RGB').resize((512, 512), Image.BICUBIC))
    # The preparation digest is over the prepared 512x512 RGB. Checking it here means the
    # classifier is scored on the same pixels the other batteries used. The field is
    # mandatory: the preparer always writes it, so its absence means a foreign or
    # doctored preparation file, and the digest check must not silently skip.
    assert entry.get('prepared_rgb_sha256'), (
        image_id + ': preparation.json lacks prepared_rgb_sha256 for this image')
    assert hashlib.sha256(source.tobytes()).hexdigest() == entry['prepared_rgb_sha256'], \\
        f'{image_id}: prepared RGB does not match the manifest'

    edits = {'intact': source}
    seed = E.SEED_BASE + index
    for case in ('copy64', 'ellipse_inpaint'):
        received, _parameters = E.operator(source, seed, case)
        edits[case] = received
    if backend is not None:
        watermarked = backend(source, deterministic_message(index))
        edits['wam_mit_intact'] = watermarked
        for packet in operators(watermarked, seed=2301 + index):
            if packet['case'] == 'jpeg70':
                edits['wam_mit_jpeg70'] = packet['received']
                break
    for case in CASES:
        if case not in edits:
            continue
        probabilities = {name: predict(model, edits[case]).tolist()
                         for name, (model, _identity) in models.items()}
        # One row per (image, case, model), which is the shape the reference
        # predictions.jsonl uses and the shape the decomposition reads. It also carries the
        # label: without it ECE and Brier are not computable at all, because a probability
        # without its ground truth is not a calibration measurement. The first version
        # grouped the models into one dict per (image, case) and dropped the label, so the
        # archive it produced could not have been recomputed into the very artifact this
        # hand-off exists to produce.
        changed = int(np.any(edits[case] != source, axis=2).sum())
        for name, probability in probabilities.items():
            rows.append({'image_id': image_id, 'index': index, 'case': case,
                         'family': FAMILY[case], 'model': name,
                         'label': int(label), 'probabilities': probability,
                         'changed_pixels': changed})
    if (index + 1) % 50 == 0:
        print(f'{index + 1}/{len(selected)} images, {len(rows)} rows, '
              f'{time.perf_counter() - started:.0f}s', flush=True)

print()
print('rows:', len(rows), 'from', len(selected), 'images')
missing_cases = [case for case in CASES if case not in {r['case'] for r in rows}]
if missing_cases:
    print('cases with no data (reported, not invented):', missing_cases)
""")

    add(cells, "code", """# Export probabilities only. The decomposition (ECE, Brier, margin) is computed from these
# by the repository's own code, so the numbers the paper quotes are reproducible from the
# export without rerunning a GPU.
import json, hashlib, shutil
export = WORK / 'classifier-missing-cases-export'
if export.exists():
    shutil.rmtree(export)
export.mkdir()
present = {r['case'] for r in rows}
assert 'intact' in present, (
    'no intact rows: the margin decomposition is a contrast against intact, so an export '
    'without it cannot be recomputed into classifier-mechanism-v1')
assert {'copy64', 'ellipse_inpaint'} <= present, (
    'the two multi-scale cases were not produced; they need no checkpoint beyond the '
    'classifiers, so this is a defect rather than an unavailable dependency')
payload = {'schema': 'classifier-missing-cases-v1',
           'cohort_sha256': COHORT_SHA256,
           # The four this hand-off exists to supply. `intact` is carried too but is not
           # listed here: it is the contrast baseline, not a missing case.
           'cases': [c for c in MISSING_CASES if c in present],
           'cases_unavailable': [c for c in MISSING_CASES if c not in present],
           'baseline_case': 'intact' if 'intact' in present else None,
           'models': {name: identity for name, (_m, identity) in models.items()},
           'rows': rows,
           'limits': [
               'Validation split only; this is development evidence, not a test result.',
               'The four cases were chosen by the protocol, not by their outcome.',
               'A classifier probability is not a clinical risk estimate.',
               'wam_mit cases require the MIT-licensed checkpoint; no other weights were used.',
               'Rows are per (image, case, model) and carry melanoma_label, so ECE and '
               'Brier are computable from this file alone.']}
(export / 'probabilities.json').write_text(json.dumps(payload, indent=1) + '\\n')
manifest = {'schema': 'classifier-missing-cases-export-v1',
            'files': {'probabilities.json':
                      hashlib.sha256((export / 'probabilities.json').read_bytes()).hexdigest()},
            'cohort_sha256': COHORT_SHA256,
            'cases': payload['cases'],
            'cases_unavailable': payload['cases_unavailable']}
(export / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\\n')
shutil.make_archive(str(WORK / 'classifier-missing-cases-export'), 'zip', export)
for path in sorted(export.iterdir()):
    print(path.name, path.stat().st_size, 'bytes')
print('Download:', WORK / 'classifier-missing-cases-export.zip')
""")

    add(cells, "markdown", """## What to send back

`classifier-missing-cases-export.zip`. It holds `probabilities.json` and `manifest.json`.

## What it will and will not support

It closes the four missing protocol cases, so the decomposition can be computed over the
full protocol instead of ten operators. It does **not** make the classifier result a test
result: these are validation images, the cases were fixed by the protocol before the run,
and the classifiers were frozen. It also does not license any clinical claim, and a
softmax probability is not a risk estimate.

If a WAM checkpoint was not attached, the export lists the two WAM cases under
`cases_unavailable` rather than omitting them silently, and the gate item stays blocked.
""")

    return {
        "cells": cells,
        "metadata": {
            "kernelspec": {"display_name": "Python 3", "language": "python",
                           "name": "python3"},
            "language_info": {"name": "python", "version": "3.11"},
        },
        "nbformat": 4, "nbformat_minor": 5,
    }


def main() -> int:
    OUT.write_text(json.dumps(build(), indent=1) + "\n", encoding="utf-8")
    print(OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
