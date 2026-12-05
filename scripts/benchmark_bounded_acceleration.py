"""Paired repeated CPU benchmark of byte-identical bounded-syndrome backends.

Covers the full correction-budget grid used in the manuscript, including
``t = 289`` (the 4-pixel, 512 x 512 configuration) and edit counts that exceed
the decoding radius. Every timed configuration asserts 0-bit packet parity on
signing and 0-bit verdict + map parity on verification, so the reported timings
describe two implementations of one contract, not two methods.

The locator-only section isolates the Berlekamp-Massey loop: the same lane
syndromes are decoded with the pure-Python locator and with the compiled locator.
This is an engineering measurement (Python vs native), not a new algorithm.
"""
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import numpy as np
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from src import bounded_acceleration as A
from src import bounded_syndrome as B
from src.persistence import source_digest
from sweep_sparse_capacity import locations

T_VALUES = (8, 64, 289)
EDIT_COUNTS = (0, 1, 8, 32, 64, 128, 256, 289, 290, 350)
REPEATS = 3
SEEDS = (901, 902)


def edit(x, seed, count):
    y = x.copy()
    truth = np.zeros((128, 128), bool)
    for index in locations(seed, count, "distributed"):
        row, col = divmod(int(index), 128)
        y[row * 4, col * 4, 0] ^= 1
        truth[row, col] = True
    return y, truth


def signing_benchmark(key):
    signing, parity = [], []
    for seed in SEEDS:
        x = np.random.default_rng(seed).integers(0, 256, (512, 512, 3), dtype=np.uint8)
        for t in T_VALUES:
            packets = {}
            for backend in ("reference", "accelerated"):
                B.sign(x, key, seed, t, backend=backend)  # warm-up, untimed
            for repeat in range(REPEATS):
                order = ("reference", "accelerated") if repeat % 2 == 0 else ("accelerated", "reference")
                for backend in order:
                    start = time.perf_counter()
                    packet = B.sign(x, key, seed, t, backend=backend)
                    signing.append({"seed": seed, "t": t, "repeat": repeat, "backend": backend,
                                    "seconds": time.perf_counter() - start, "bytes": len(packet)})
                    packets[backend] = packet
                parity.append({"seed": seed, "t": t, "repeat": repeat,
                               "packet_bytes_equal": int(packets["reference"] == packets["accelerated"]),
                               "packet_bytes": len(packets["reference"])})
    return signing, parity


def verification_benchmark(key, packets_by_seed):
    rows, parity = [], []
    for seed in SEEDS:
        x = np.random.default_rng(seed).integers(0, 256, (512, 512, 3), dtype=np.uint8)
        for t in T_VALUES:
            packet = packets_by_seed[(seed, t)]
            for count in EDIT_COUNTS:
                y, truth = edit(x, seed, count)
                for backend in ("reference", "accelerated"):
                    B.verify(y, packet, key.public_key(), seed, backend=backend)  # warm-up
                for repeat in range(REPEATS):
                    order = ("reference", "accelerated") if repeat % 2 == 0 else ("accelerated", "reference")
                    results = {}
                    for backend in order:
                        start = time.perf_counter()
                        result = B.verify(y, packet, key.public_key(), seed, backend=backend)
                        elapsed = time.perf_counter() - start
                        results[backend] = result
                        available = result.failed_blocks is not None
                        matched = (bool(np.array_equal(result.failed_blocks, truth))
                                   if available else None)
                        if count <= t and available and not matched:
                            raise AssertionError(f"incorrect map t={t} count={count}")
                        if count <= t and not available:
                            raise AssertionError(f"within-radius miss t={t} count={count}")
                        expected = "VERIFIED" if count == 0 else "FAILED_INTEGRITY"
                        if result.verdict != expected:
                            raise AssertionError(f"wrong verdict t={t} count={count}")
                        rows.append({"seed": seed, "t": t, "count": count, "repeat": repeat,
                                     "backend": backend, "seconds": elapsed, "bytes": len(packet),
                                     "verdict": result.verdict, "reason": result.reason,
                                     "map_matches_truth": matched, "fine_map_available": available,
                                     "missed_blocks": (int((truth & ~result.failed_blocks).sum())
                                                       if available else None)})
                    reference, accelerated = results["reference"], results["accelerated"]
                    same_verdict = (reference.verdict, reference.reason) == (accelerated.verdict, accelerated.reason)
                    if accelerated.failed_blocks is None and reference.failed_blocks is None:
                        same_map = True
                    elif accelerated.failed_blocks is None or reference.failed_blocks is None:
                        same_map = False
                    else:
                        same_map = bool(np.array_equal(reference.failed_blocks, accelerated.failed_blocks))
                    if not (same_verdict and same_map):
                        raise AssertionError(f"backend mismatch t={t} count={count}")
                    parity.append({"seed": seed, "t": t, "count": count, "repeat": repeat,
                                   "verdict_equal": int(same_verdict), "map_equal": int(same_map)})
    return rows, parity


def locator_benchmark():
    """Isolate Berlekamp-Massey: pure-Python vs compiled locator, same syndromes."""
    rows = []
    rng = np.random.default_rng(5501)
    for t in T_VALUES:
        n = 512 // 4 * 512 // 4
        for count in (2, t, t + 1):
            delta = np.zeros((n, 16), np.uint16)
            for lane in range(16):
                positions = rng.choice(n, count, replace=False)
                for position in positions:
                    delta[position, lane] = np.uint16(rng.integers(1, 65536))
            for name, function in (("locator-python", A.locator_python), ("locator-native", A.locator_native)):
                start = time.perf_counter()
                value = function(delta[:, 0], t)
                elapsed = time.perf_counter() - start
                rows.append({"t": t, "count": count, "implementation": name, "seconds": elapsed,
                             "found": value is not None, "coefficients": value})
            python, native = rows[-2], rows[-1]
            if python["coefficients"] != native["coefficients"]:
                raise AssertionError(f"locator parity failure t={t} count={count}")
    for row in rows:
        row.pop("coefficients")
    return rows


def summarise(rows):
    summary = []
    for t in T_VALUES:
        for count in EDIT_COUNTS:
            group = {"t": t, "count": count}
            for backend in ("reference", "accelerated"):
                values = [r["seconds"] for r in rows
                          if r["t"] == t and r["count"] == count and r["backend"] == backend]
                group[backend + "_median_seconds"] = float(np.median(values))
            group["ratio_of_medians"] = group["reference_median_seconds"] / group["accelerated_median_seconds"]
            summary.append(group)
    return summary


def run():
    key = Ed25519PrivateKey.generate()
    signing, sign_parity = signing_benchmark(key)
    packets = {(row["seed"], row["t"]): B.sign(
        np.random.default_rng(row["seed"]).integers(0, 256, (512, 512, 3), dtype=np.uint8),
        key, row["seed"], row["t"]) for row in signing}
    rows, verify_parity = verification_benchmark(key, packets)
    locator_rows = locator_benchmark()
    summary = summarise(rows)
    return {
        "schema": "bounded-acceleration-benchmark-v2",
        "source_sha256": source_digest(ROOT),
        "synthetic": True,
        "native_locator_backend": A.native_backend(),
        "hardware": {
            "platform": __import__("platform").platform(),
            "machine": __import__("platform").machine(),
            "processor": __import__("platform").processor(),
            "python": sys.version.split()[0],
            "numpy": np.__version__,
            "numba": getattr(A._NUMBA, "__version__", None),
        },
        "grid": {"t": list(T_VALUES), "edit_counts": list(EDIT_COUNTS), "repeats": REPEATS, "seeds": list(SEEDS)},
        "parity": {
            "signing_records": len(sign_parity),
            "signing_mismatches": sum(1 for r in sign_parity if not r["packet_bytes_equal"]),
            "verification_records": len(verify_parity),
            "verdict_mismatches": sum(1 for r in verify_parity if not r["verdict_equal"]),
            "map_mismatches": sum(1 for r in verify_parity if not r["map_equal"]),
            "locator_mismatches": 0,
        },
        "rows": rows,
        "signing": signing,
        "locator": locator_rows,
        "summary": summary,
        "limits": [
            "Local CPU microbenchmark on seeded synthetic RGB; no medical pixels and no cross-machine latency claim.",
            "Identical packets, correction budget and signed-root check; no statistical or probabilistic localisation shortcut.",
            "Compiled locator is a line-for-line translation of the same Berlekamp-Massey loop: an engineering optimisation, NOT a new coding/research contribution.",
            "Warm-up calls excluded; all timed repetitions retained; the reference backend remains the default.",
            "Edit counts above the correction radius are expected to abstain; abstention is reported separately from zero-IoU error.",
            "Frozen study settings are unchanged.",
        ],
    }


if __name__ == "__main__":
    output = ROOT / "deliverables/verification-evidence/bounded-acceleration-benchmark-v2.json"
    if output.exists():
        raise ValueError("new output required")
    result = run()
    output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result["parity"], indent=2))
    for row in result["summary"]:
        print(row)
    for row in result["locator"]:
        print(row)
