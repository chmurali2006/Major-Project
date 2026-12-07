#!/usr/bin/env python3
"""Build the M3b notebook: close the four protocol cases the classifier archive lacks.

``classifier-mechanism-v1`` carries ECE, Brier, AUC and the reconstructed logit margin for
three frozen classifiers over ten operators, but four protocol cases are missing:
``copy64``, ``ellipse_inpaint``, ``wam_mit_intact``, ``wam_mit_jpeg70``. The first two need
the M1 multi-scale edits; the last two need a WAM watermark applied before the operator.
None of that exists in the returned classifier archive, so the gate item stays blocked.

This notebook produces exactly those four cases and, for each, the *probabilities* the
classifiers emit. It does not retrain anything and does not touch the closed holdout: it
takes the 500 validation images, applies a deterministic edit, and runs three frozen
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
        archive.write(ROOT / "src" / "__init__.py", "src/__init__.py")
        for name in names:
            archive.write(ROOT / name, name)
        archive.write(ROOT / "deliverables" / "verification-evidence"
                      / "kaggle-returns-2026-12-07" / "m1-manifest.json",
                      "cohort-anchor.json")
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

* ISIC 2019 (`andrewmvd/isic-2019`) -- source pixels.
* The prepared validation manifest from the M1 hand-off (`preparation.json`), which pins
  every image's RGB digest. If you no longer have it, rerun `kaggle_multiscale_edits_v3`.
* Your three frozen classifier checkpoints (`best.pt` from each training run). **These are
  not and never will be in Git.** Without them the notebook stops at the first cell that
  needs one.
* For the two WAM cases: the upstream checkout at `{WAM_COMMIT[:12]}` and `wam_mit.pth`.

Everything runs on CPU. The WAM embedder is the only heavy part and it is two passes over
500 images.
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
from src import paper_aligned_operators as O
print('source bundle verified:', hashlib.sha256(raw).hexdigest())
print('M1 conditions:', E.CONDITIONS)
""")

    add(cells, "code", """# The prepared validation manifest pins each image's exact RGB. Reuse it rather than
# re-deriving pixels: a mismatch here means the classifier is being shown something other
# than the images it was scored on, which would make every number incomparable.
import json
from PIL import Image

preparation = find('preparation.json')
assert preparation, ('Attach the preparation.json written by the M1 hand-off. It carries the '
                     'per-image RGB digests this notebook checks against.')
prep = json.loads(preparation.read_text())
assert prep.get('ready_for_validation') is True, 'preparation is not marked ready'
attest = prep.get('authorization_attestations', {})
assert attest.get('source_image_license_reviewed') and \\
       attest.get('validation_preparation_authorized'), \\
       'preparation lacks the source/licence attestations'

import hashlib as _hash
import numpy as np
selected = [row for row in prep['selected'] if row.get('split') == 'validation']
assert len(selected) == 500, f"validation split has {len(selected)} images, expected 500"
print('validation images:', len(selected))
""")

    add(cells, "code", """# The three frozen checkpoints. They are not in Git and never will be; the notebook stops
# here rather than silently scoring two models and calling it three.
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

def find_weight(*names):
    for name in names:
        hit = find(name)
        if hit:
            return hit
    return None

WEIGHTS = {
    'densenet121_base': find_weight('densenet121_base_best.pt', 'base_best.pt',
                                    'densenet121_base.pt'),
    'densenet121_aug': find_weight('densenet121_aug_best.pt', 'aug_best.pt',
                                   'densenet121_aug.pt'),
    'resnet50_aug': find_weight('resnet50_aug_best.pt', 'resnet_best.pt',
                                'resnet50_aug.pt'),
}
missing = [name for name, path in WEIGHTS.items() if path is None]
assert not missing, (f'no checkpoint found for {missing}. Attach the three best.pt files; '
                     'weights are never in the repository.')
for name, path in WEIGHTS.items():
    print(f'{name:18} {path.name}')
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
        subprocess.run(['git', '-C', str(clone), 'fetch', '--quiet', 'origin'], check=True)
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
from src.paper_aligned_operators import operators
from src.isic_classifier_training import MEAN, STD

CASES = ('copy64', 'ellipse_inpaint', 'wam_mit_intact', 'wam_mit_jpeg70')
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
ARCHITECTURE = {'densenet121_base': 'densenet121', 'densenet121_aug': 'densenet121',
                'resnet50_aug': 'resnet50'}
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
for name, path in WEIGHTS.items():
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    state = torch.load(path, map_location='cpu', weights_only=True)
    protocol = state['protocol']
    trained_on = protocol['cohort_sha256']
    # Class order, preprocessing and split overlap are the properties that make a number
    # comparable, so they are checked here too, not only inside the densenet helper.
    assert protocol['class_names'] == ['nonMEL', 'MEL'], (name, protocol['class_names'])
    assert protocol['input_size'] == 512, (name, protocol['input_size'])
    assert not set(protocol['train_ids']) & set(protocol['validation_ids']), name

    architecture = ARCHITECTURE[name]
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
started = time.perf_counter()
for index, entry in enumerate(selected):
    image_id = entry['image_id']
    path = IMAGES / f'{image_id}.jpg'
    if not path.is_file():
        path = IMAGES / f'{image_id}.png'
    assert path.is_file(), f'source image for {image_id} not found under {IMAGES}'
    with Image.open(path) as handle:
        source = np.array(handle.convert('RGB').resize((512, 512), Image.BICUBIC))
    # The preparation digest is over the prepared 512x512 RGB. Checking it here means the
    # classifier is scored on the same pixels the other batteries used.
    if entry.get('prepared_rgb_sha256'):
        assert hashlib.sha256(source.tobytes()).hexdigest() == entry['prepared_rgb_sha256'], \\
            f'{image_id}: prepared RGB does not match the manifest'

    edits = {}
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
        rows.append({'image_id': image_id, 'index': index, 'case': case,
                     'probabilities': probabilities,
                     'changed_pixels': int(np.any(edits[case] != source, axis=2).sum())})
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
payload = {'schema': 'classifier-missing-cases-v1',
           'cohort_sha256': COHORT_SHA256,
           'cases': [c for c in CASES if c in {r['case'] for r in rows}],
           'cases_unavailable': [c for c in CASES if c not in {r['case'] for r in rows}],
           'models': {name: identity for name, (_m, identity) in models.items()},
           'rows': rows,
           'limits': [
               'Validation split only; this is development evidence, not a test result.',
               'The four cases were chosen by the protocol, not by their outcome.',
               'A classifier probability is not a clinical risk estimate.',
               'wam_mit cases require the MIT-licensed checkpoint; no other weights were used.']}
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
