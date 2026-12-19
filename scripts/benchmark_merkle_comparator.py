#!/usr/bin/env python3
"""Measure the signed Merkle baseline against the tile grids and the bounded syndrome.

The manuscript previously *costed* a Merkle manifest in an appendix and *measured*
everything else. This closes that gap on the one axis that is protocol-identical:
serialized bytes and verification latency for a given number of changed tiles.

Scope, stated because it is easy to overclaim: pixels here are seeded synthetic
``512 x 512`` RGB, the same convention as ``benchmark_bounded_acceleration.py``. The
comparison is content-agnostic by construction -- every baseline hashes the same 4x4
tile digests -- so a synthetic image measures the *representation* cost exactly and
says nothing about medical-image behaviour. Real-image behaviour lives in the v2
validation run, not here.

Output: ``deliverables/verification-evidence/merkle-comparator-v1.json``

Usage:
    python scripts/benchmark_merkle_comparator.py [--repeats 3]
"""
from __future__ import annotations

import argparse
import json
import platform
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from src import binary_signed_grid as G
from src import bounded_syndrome as B
from src import merkle_localization as M

SEEDS = (1601, 1602)
CHANGED = (0, 1, 8, 32, 64, 128, 256, 289, 290, 350)
REPEATS = 3
TILE_BYTES_4PX = 524378      # full4, for the ratio column
BOUNDED289_BYTES = 18620


def tile_indices(seed: int, count: int) -> list[int]:
    """Deterministic scattered 4x4 tile indices in the 128x128 tile grid."""
    rng = np.random.default_rng(seed)
    return sorted(int(v) for v in rng.choice(M.LEAVES, size=count, replace=False))


def edit(x: np.ndarray, indices: list[int]) -> np.ndarray:
    y = x.copy()
    for index in indices:
        row, col = divmod(index, M.GRID)
        y[row * M.BLOCK, col * M.BLOCK, 0] ^= 1
    return y


def merkle_arm(key, public_key, reps: int) -> dict:
    """Bytes and latency for signing and for verifying at each changed-tile count."""
    rows = []
    for seed in SEEDS:
        x = np.random.default_rng(seed).integers(0, 256, (512, 512, 3), dtype=np.uint8)
        M.sign(x, key, seed)                                   # warm-up, untimed
        signing = []
        for _ in range(reps):
            start = time.perf_counter()
            evidence = M.sign(x, key, seed)
            signing.append(time.perf_counter() - start)
        original_levels, root = M.build(M.leaves(x, seed))
        for changed in CHANGED:
            indices = tile_indices(seed * 1000 + changed, changed)
            y = edit(x, indices)
            # The proof must come from the ORIGINAL tree: the signed root commits to
            # the original content, so a path rebuilt from the received image cannot
            # lead back to it. This is the detail a naive implementation gets wrong.
            proof = M.prove(original_levels, indices)
            # Verify: signature check, then one audit path per changed tile tested
            # against the signed root (the interactive localisation operation).
            timings = []
            for _ in range(reps):
                start = time.perf_counter()
                verification = M.verify(y, evidence, public_key, seed)
                width = M.PROOF_BYTES_PER_TILE
                accepted = detected = 0
                for offset in range(0, len(proof), width):
                    packet = proof[offset:offset + width]
                    index = int.from_bytes(packet[:M.INDEX_BYTES], "big")
                    leaf = packet[M.INDEX_BYTES:M.INDEX_BYTES + M.LEAF_BYTES]
                    siblings = [packet[M.INDEX_BYTES + M.LEAF_BYTES + i * 32:
                                       M.INDEX_BYTES + M.LEAF_BYTES + (i + 1) * 32]
                                for i in range(M.DEPTH)]
                    genuine, changed_here = M.check_proof(y, index, leaf, siblings, root, seed)
                    accepted += int(genuine)
                    detected += int(genuine and changed_here)
                timings.append(time.perf_counter() - start)
            rows.append({
                "seed": seed,
                "changed": changed,
                "sidecar_bytes": len(evidence),
                "proof_bytes": len(proof),
                "localisation_bytes": len(evidence) + len(proof),
                "sign_median_seconds": statistics.median(signing),
                "verify_median_seconds": statistics.median(timings),
                "verdict": verification.verdict,
                "paths_accepted": accepted,
                "tiles_detected_changed": detected,
                # The bounded syndrome can answer without any per-tile traffic; the
                # Merkle baseline cannot. This column is the trade, not a bug.
                "ratio_vs_full4": round((len(evidence) + len(proof)) / TILE_BYTES_4PX, 4),
                "ratio_vs_bounded289": round((len(evidence) + len(proof)) / BOUNDED289_BYTES, 4),
            })
    return {"rows": rows}


def grid_arm(key, public_key, reps: int) -> list[dict]:
    """The four complete-digest configurations, for a like-for-like sidecar column."""
    out = []
    x = np.random.default_rng(SEEDS[0]).integers(0, 256, (512, 512, 3), dtype=np.uint8)
    for name, block in (("full4", 4), ("full8", 8), ("full16", 16), ("full32", 32)):
        G.sign(x, key, SEEDS[0], block)                        # warm-up, untimed
        timings = []
        evidence = G.sign(x, key, SEEDS[0], block)
        for _ in range(reps):
            start = time.perf_counter()
            G.verify(x, evidence, public_key, SEEDS[0], block)
            timings.append(time.perf_counter() - start)
        out.append({"configuration": name, "block": block, "sidecar_bytes": len(evidence),
                    "verify_median_seconds": statistics.median(timings)})
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=REPEATS)
    parser.add_argument("--out", default=str(ROOT / "deliverables/verification-evidence"
                                              / "merkle-comparator-v1.json"))
    args = parser.parse_args()

    key = Ed25519PrivateKey.generate()
    public_key = key.public_key()

    merkle = merkle_arm(key, public_key, args.repeats)
    grids = grid_arm(key, public_key, args.repeats)

    # Fail closed on anything that would make the numbers meaningless.
    for row in merkle["rows"]:
        if row["changed"] and row["paths_accepted"] != row["changed"]:
            raise SystemExit(f"path not genuine for k={row['changed']}: "
                             f"{row['paths_accepted']}/{row['changed']} accepted")
        if row["changed"] and row["tiles_detected_changed"] != row["changed"]:
            raise SystemExit(f"changed tile not detected for k={row['changed']}: "
                             f"{row['tiles_detected_changed']}/{row['changed']}")
        if row["changed"] == 0 and row["verdict"] != "VERIFIED":
            raise SystemExit(f"intact image did not verify: {row['verdict']}")
        if row["changed"] and row["verdict"] != "FAILED_INTEGRITY":
            raise SystemExit(f"edited image verified at k={row['changed']}")

    summary = {}
    for name, block in (("full4", 4), ("full8", 8), ("full16", 16), ("full32", 32)):
        del block
    at = {row["changed"]: row for row in merkle["rows"] if row["seed"] == SEEDS[0]}
    summary = {
        "fixed_sidecar_bytes": at[0]["sidecar_bytes"],
        "proof_bytes_per_changed_tile": M.PROOF_BYTES_PER_TILE,
        "full_walk_bytes": M.full_walk_bytes(),
        "crossover_vs_full4": None,
        "crossover_vs_bounded289": None,
    }
    # Where does the Merkle localisation packet overtake each fixed-size baseline?
    for key_name, baseline in (("crossover_vs_full4", TILE_BYTES_4PX),
                               ("crossover_vs_bounded289", BOUNDED289_BYTES)):
        for changed in range(1, M.LEAVES):
            if summary["fixed_sidecar_bytes"] + M.proof_bytes(changed) > baseline:
                summary[key_name] = changed
                break

    payload = {
        "schema": "merkle-comparator-v1",
        "synthetic": True,
        "pixels": "seeded numpy RGB, 512x512, no medical content",
        "construction": {
            "leaf": "SHA-256 over the same 4x4 tile digest the grid baseline uses",
            "tree": f"binary, {M.LEAVES} leaves, depth {M.DEPTH}",
            "header_bytes": M.HEADER.size,
            "root_bytes": M.ROOT_BYTES,
            "signature_bytes": M.SIGNATURE_BYTES,
            "path_bytes_per_tile": M.PATH_BYTES,
            "original_leaf_bytes": M.LEAF_BYTES,
            "index_bytes": M.INDEX_BYTES,
        },
        "environment": {
            "python": platform.python_version(),
            "numpy": np.__version__,
            "machine": platform.machine(),
            "system": platform.system(),
        },
        "repeats": args.repeats,
        "seeds": list(SEEDS),
        "changed_tile_counts": list(CHANGED),
        "grid_arm": grids,
        "merkle_arm": merkle["rows"],
        "summary": summary,
        "limits": [
            "Synthetic pixels: measures the representation, not medical-image behaviour.",
            "One machine, one CPU; latency is a within-machine comparison, not a "
            "deployment or cross-machine claim.",
            "Each proof carries the original leaf plus its authentication path, so a "
            "receiver can confirm the tile was genuine before signing and has since "
            "changed. It does not prove the receiver was told about every changed "
            "tile: a sender can withhold proofs, which the bounded syndrome cannot do "
            "because it either answers completely or abstains.",
            "Proving the absence of other changes costs a full walk, reported as "
            "full_walk_bytes and never claimed as a practical localisation cost.",
            "The signature binds the root internally; it does not authenticate the "
            "issuer without an out-of-band trusted fingerprint.",
        ],
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"out": str(out.relative_to(ROOT)), "summary": summary,
                      "grid_arm": grids}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
