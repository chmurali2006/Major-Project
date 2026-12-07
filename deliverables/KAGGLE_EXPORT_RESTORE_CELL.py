# =============================================================================
# RECOVER A DOWNLOADED EXPORT AFTER A SESSION RESTART
# =============================================================================
# A Kaggle session that ends takes /kaggle/working with it. The zip you downloaded is
# the only surviving copy of the run, so read it from *its* directory and verify it
# before any number from it is quoted.
#
# Upload the zip with Add Input -> Upload (here: /kaggle/input/wam-mit-export.zip), or
# uncomment the direct-upload line and pick the file from your machine. Set SOURCE to
# wherever it actually is; the code searches rather than assuming a path.
#
# This cell deliberately does NOT trust the archive:
#   * every file named in manifest.json must be present and hash to the recorded digest;
#   * nothing outside that allow-list is written to disk (no rel path, no absolute path,
#     no symlink escape -- a zip is attacker-controlled input);
#   * the row/summary keys are checked against the names the analysis expects, because
#     a rename is what turned a 2.1-hour run into a KeyError in the sibling notebook;
#   * the failure mode is a raised SystemExit with the reason, never a partial extract
#     that looks successful.
#
# Works for either export (wam-mit-export.zip or multiscale-edits-v3-export.zip); the
# schema string in the manifest decides which checks run.
import hashlib
import json
import pathlib
import shutil
import zipfile

# ---- 1. configure -----------------------------------------------------------
SOURCE = pathlib.Path('/kaggle/input/wam-mit-export.zip')
# from google.colab import files as _colab_files      # Colab / local notebook
# SOURCE = pathlib.Path('/content') / next(iter(_colab_files.upload()))
RESTORE = pathlib.Path('/kaggle/working/restored')     # where the verified JSON lands

# ---- 2. locate and sanity-check the archive --------------------------------
if not SOURCE.is_file():
    candidates = sorted(pathlib.Path('/kaggle/input').rglob('*export*.zip'))
    raise SystemExit(
        f'no zip at {SOURCE}. Attach it with Add Input -> Upload, then set SOURCE.\n'
        f'Found under /kaggle/input: {[str(p) for p in candidates] or "nothing"}')
archive_bytes = SOURCE.stat().st_size
print(f'archive : {SOURCE}  ({archive_bytes:,} bytes)')
print(f'archive sha256: {hashlib.sha256(SOURCE.read_bytes()).hexdigest()}')

if RESTORE.exists():
    shutil.rmtree(RESTORE)
RESTORE.mkdir(parents=True)

# ---- 3. verify against the manifest, then extract only what it names --------
# Everything happens inside the open block: the archive must stay open while its members
# are read, and an earlier version of this cell closed it first and died at the first
# extraction with "Attempt to use ZIP archive that was already closed".
extracted = {}
with zipfile.ZipFile(SOURCE) as archive:
    bad = archive.testzip()
    if bad is not None:
        raise SystemExit(f'archive is corrupt at member {bad!r}; re-download it')
    names = archive.namelist()
    if 'manifest.json' not in names:
        raise SystemExit(
            f'manifest.json is missing; members are {names}. Without it there is no way '
            'to tell a complete export from a truncated one, so this run is unusable.')
    manifest = json.loads(archive.read('manifest.json'))

    schema = manifest.get('schema', '')
    expected_files = dict(manifest.get('files') or {})
    if not expected_files:
        raise SystemExit(f'manifest lists no files; got keys {sorted(manifest)}')
    print(f'schema  : {schema}')
    print(f'declared: {", ".join(sorted(expected_files))}')

    # The digest in the manifest is the whole point of having a manifest. Recompute it.
    for name in sorted(expected_files):
        if name not in names:
            raise SystemExit(f'manifest names {name!r} but the archive does not contain it')
        raw = archive.read(name)
        actual = hashlib.sha256(raw).hexdigest()
        if actual != expected_files[name]:
            raise SystemExit(
                f'{name}: sha256 {actual} != manifest {expected_files[name]}. The archive '
                'was modified or the download truncated. Do not analyse it.')
        safe = pathlib.PurePosixPath(name)
        if safe.is_absolute() or '..' in safe.parts or len(safe.parts) != 1:
            raise SystemExit(f'refusing to write {name!r}: not a plain filename')
        (RESTORE / name).write_bytes(raw)
        extracted[name] = len(raw)
        print(f'  verified {name:14} {len(raw):>10,} bytes  sha256 {actual[:16]}...')

# ---- 4. load and check the payload against the names the analysis uses ------
rows = json.loads((RESTORE / 'rows.json').read_text())
summary = json.loads((RESTORE / 'summary.json').read_text())

if isinstance(rows, dict) and 'rows' in rows:
    rows = rows['rows']          # tolerate an older wrapper without hiding a real change
if not isinstance(rows, list) or not rows:
    raise SystemExit(
        f'rows.json parsed as {type(rows).__name__} with {len(rows) if hasattr(rows, "__len__") else "?"} '
        'entries; expected a non-empty list of per-image rows.')

if 'wam-mit' in schema:
    # The WAM export is one record per IMAGE with a nested per-case dict, not one row per
    # case. This was written from the real 2026-12-07 export after an earlier guess at
    # the schema rejected a perfectly good archive.
    required_row_keys = {'index', 'cases', 'mse', 'psnr', 'ssim', 'embed_seconds',
                         'detect_seconds', 'intact_bit_accuracy'}
    required_case_keys = {'case', 'family', 'detected', 'changed_pixels', 'auc',
                          'average_precision', 'detect_seconds', 'bit_accuracy'}
    required_summary_keys = {'checkpoint', 'fidelity', 'protocol', 'detection',
                             'operating_points', 'cases'}
elif 'multiscale' in schema:
    required_row_keys = {'image_id', 'index', 'case', 'method', 'fine_map',
                         'abstained', 'changed_tiles_4px', 'verdict'}
    required_summary_keys = {'images', 'methods', 'cases', 'invariant_violations'}
else:
    raise SystemExit(f'unrecognised export schema {schema!r}; not guessing at its rows')

missing = required_row_keys - set(rows[0]) if rows else required_row_keys
if missing:
    raise SystemExit(
        f'rows.json is missing {sorted(missing)}; it has {sorted(rows[0]) if rows else []}. '
        'A renamed field is how a finished run gets thrown away at the reporting step.')
missing = required_summary_keys - set(summary)
if missing:
    raise SystemExit(f'summary.json is missing {sorted(missing)}')

if 'wam-mit' in schema:
    # Every nested case must carry the keys the comparison table reads, and the case
    # battery must be complete. `copy32` lives in two families; a dict keyed by bare name
    # silently deletes one, which is exactly what happened before the fix.
    families = set()
    worst = None
    for record in rows:
        for key, case in record.get('cases', {}).items():
            families.add(case.get('family'))
            absent = required_case_keys - set(case)
            if absent and worst is None:
                worst = (record.get('index'), key, sorted(absent))
    if worst is not None:
        raise SystemExit(f'row {worst[0]} case {worst[1]!r} is missing {worst[2]}')
    expected_families = {'classic_tamper', 'classic_surrogate', 'paper_benign',
                         'multiscale_localised'}
    if not expected_families <= families:
        raise SystemExit(
            f'case families {sorted(expected_families - families)} are absent. copy32 exists '
            'in both the classic and multiscale batteries; if only one family survives, the '
            'two collided on a shared key and one case was overwritten.')
    print(f'cases   : {sorted(families)}')
    print(f'per-record case entries: {sorted({len(r["cases"]) for r in rows})}')

# A run that recorded invariant violations is not reportable, whatever its numbers say.
violations = summary.get('invariant_violations', 0)
if violations:
    raise SystemExit(
        f'summary.json records {violations} invariant violation(s); this run cannot be '
        'reported. Inspect violation_details in the original run before re-running.')

print()
# The two exports count different things: M1 has one row per (image, case, config), WAM
# has one record per image with the cases nested inside it.
if 'image_id' in rows[0]:
    print(f'rows    : {len(rows):,}  ({len({r["image_id"] for r in rows}):,} images, '
          f'{len({r["case"] for r in rows})} cases)')
else:
    print(f'records : {len(rows):,} images')
    per_image = sorted({len(r.get('cases', {})) for r in rows})
    if len(per_image) > 1:
        raise SystemExit(f'inconsistent per-image case counts {per_image}; the battery '
                         'changed partway through the run, so these rows are not comparable')
    print(f'cases per image: {per_image[0]}')
print(f'manifest cohort_sha256  : {manifest.get("cohort_sha256")}')
print(f'summary cohort_sha256   : {summary.get("cohort_sha256")}')
print(f'restored to: {RESTORE}')
print()
print('Guard for anything downstream that needs the raw paths:')
print('  OUT        = RESTORE                 # the two JSON files')
print('  MANIFEST   = manifest                # already parsed, digests verified')
