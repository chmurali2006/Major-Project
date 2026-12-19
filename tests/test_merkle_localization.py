"""Tests for the signed Merkle localisation baseline.

The construction is textbook, so the tests concentrate on the two things that are
easy to get wrong and that would make the published comparison meaningless:

* a proof must come from the **original** tree. A path rebuilt from the received
  image cannot lead back to the signed root, and an implementation that tries is
  silently unable to localise anything;
* a receiver must reject a fabricated original leaf, and must not report a tile as
  changed when it has not.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src import merkle_localization as M  # noqa: E402


@pytest.fixture(scope="module")
def setup():
    key = Ed25519PrivateKey.generate()
    public = key.public_key()
    x = np.random.default_rng(11).integers(0, 256, (512, 512, 3), dtype=np.uint8)
    evidence = M.sign(x, key, 7)
    levels, root = M.build(M.leaves(x, 7))
    return key, public, x, evidence, levels, root


def edited(x, tiles):
    y = x.copy()
    for index in tiles:
        row, col = divmod(index, M.GRID)
        y[row * M.BLOCK, col * M.BLOCK, 2] ^= 1
    return y


class TestWireFormat:
    def test_packet_is_header_root_signature(self, setup):
        _, _, _, evidence, _, _ = setup
        assert len(evidence) == M.HEADER.size + M.ROOT_BYTES + M.SIGNATURE_BYTES == 122

    def test_proof_size_formula(self):
        assert M.PROOF_BYTES_PER_TILE == 2 + 32 + 14 * 32 == 482
        assert M.proof_bytes(0) == 0
        assert M.proof_bytes(289) == 139298

    def test_full_walk_is_reported_separately(self):
        # The honest non-interactive cost, never claimed as a practical localisation.
        assert M.full_walk_bytes() == M.LEAVES * M.PROOF_BYTES_PER_TILE == 7897088


class TestTree:
    def test_depth_and_leaf_count(self, setup):
        _, _, _, _, levels, _ = setup
        assert len(levels[0]) == M.LEAVES == 16384
        assert len(levels) == M.DEPTH + 1

    def test_root_is_committed_by_the_signature(self, setup):
        _, _, _, evidence, _, root = setup
        assert evidence[M.HEADER.size:M.HEADER.size + M.ROOT_BYTES] == root

    def test_audit_path_round_trips(self, setup):
        _, _, _, _, levels, root = setup
        for index in (0, 1, 16383, 4097):
            siblings = M.audit_path(levels, index)
            assert len(siblings) == M.DEPTH
            assert M.verify_path(levels[0][index], index, siblings, root)

    def test_wrong_index_does_not_verify(self, setup):
        _, _, _, _, levels, root = setup
        siblings = M.audit_path(levels, 5)
        assert not M.verify_path(levels[0][5], 6, siblings, root)


class TestIntegrity:
    def test_intact_verifies(self, setup):
        _, public, x, evidence, _, _ = setup
        assert M.verify(x, evidence, public, 7).verdict == "VERIFIED"

    def test_edited_image_fails_integrity(self, setup):
        _, public, x, evidence, _, _ = setup
        y = edited(x, [0])
        assert M.verify(y, evidence, public, 7).verdict == "FAILED_INTEGRITY"

    def test_wrong_identifier_cannot_authenticate(self, setup):
        _, public, x, evidence, _, _ = setup
        result = M.verify(x, evidence, public, 8)
        assert result.verdict == "CANNOT_AUTHENTICATE"
        assert result.reason == "identifier_mismatch"

    def test_flipped_signature_byte_cannot_authenticate(self, setup):
        _, public, x, evidence, _, _ = setup
        broken = bytearray(evidence)
        broken[-1] ^= 1
        assert M.verify(x, bytes(broken), public, 7).verdict == "CANNOT_AUTHENTICATE"

    def test_truncated_evidence_cannot_authenticate(self, setup):
        _, public, x, evidence, _, _ = setup
        assert M.verify(x, evidence[:-1], public, 7).verdict == "CANNOT_AUTHENTICATE"


class TestLocalisation:
    def test_proof_must_come_from_the_original_tree(self, setup):
        """The bug this module shipped with: paths from the received tree never verify."""
        _, public, x, _, levels, root = setup
        y = edited(x, [0])
        received_levels, _ = M.build(M.leaves(y, 7))
        wrong = M.prove(received_levels, [0])
        index = int.from_bytes(wrong[:M.INDEX_BYTES], "big")
        leaf = wrong[M.INDEX_BYTES:M.INDEX_BYTES + M.LEAF_BYTES]
        start = M.INDEX_BYTES + M.LEAF_BYTES
        siblings = [wrong[start + i * 32:start + (i + 1) * 32] for i in range(M.DEPTH)]
        genuine, _ = M.check_proof(y, index, leaf, siblings, root, 7)
        assert not genuine, "a proof from the received tree must not look genuine"

    @pytest.mark.parametrize("tiles", [[0], [0, 3250], [1, 500, 16000]])
    def test_every_changed_tile_is_proved_and_detected(self, setup, tiles):
        _, public, x, evidence, levels, root = setup
        y = edited(x, tiles)
        proof = M.prove(levels, tiles)
        assert len(proof) == M.proof_bytes(len(tiles))
        width = M.PROOF_BYTES_PER_TILE
        packets = [proof[i:i + width] for i in range(0, len(proof), width)]
        verification, accepted, rejected = M.localize(evidence, public, 7, packets)
        assert not rejected
        assert len(accepted) == len(tiles)
        assert verification.verdict == "FAILED_INTEGRITY"
        for index, leaf, siblings in accepted:
            genuine, changed = M.check_proof(y, index, leaf, siblings, root, 7)
            assert genuine and changed

    def test_fabricated_original_leaf_is_rejected(self, setup):
        _, _, x, _, levels, root = setup
        y = edited(x, [0])
        proof = M.prove(levels, [0])
        index = int.from_bytes(proof[:M.INDEX_BYTES], "big")
        leaf = bytearray(proof[M.INDEX_BYTES:M.INDEX_BYTES + M.LEAF_BYTES])
        leaf[0] ^= 1
        start = M.INDEX_BYTES + M.LEAF_BYTES
        siblings = [proof[start + i * 32:start + (i + 1) * 32] for i in range(M.DEPTH)]
        genuine, _ = M.check_proof(y, index, bytes(leaf), siblings, root, 7)
        assert not genuine

    def test_claiming_an_unchanged_tile_changed_is_not_accepted(self, setup):
        """A genuine path for a tile that did not change must not read as a change."""
        _, _, x, _, levels, root = setup
        y = edited(x, [0])
        other = 4096
        proof = M.prove(levels, [other])
        index = int.from_bytes(proof[:M.INDEX_BYTES], "big")
        leaf = proof[M.INDEX_BYTES:M.INDEX_BYTES + M.LEAF_BYTES]
        start = M.INDEX_BYTES + M.LEAF_BYTES
        siblings = [proof[start + i * 32:start + (i + 1) * 32] for i in range(M.DEPTH)]
        genuine, changed = M.check_proof(y, index, leaf, siblings, root, 7)
        assert genuine, "the path itself is valid"
        assert not changed, "but that tile did not change, so no tamper is reported"

    def test_malformed_packet_is_rejected(self, setup):
        _, public, _, evidence, _, _ = setup
        _, accepted, rejected = M.localize(evidence, public, 7, [b"too short"])
        assert not accepted and rejected


class TestCommittedBenchmark:
    """The committed measurement must stay internally consistent."""

    @pytest.fixture(scope="class")
    @classmethod
    def payload(cls):
        import json
        path = ROOT / "deliverables/verification-evidence/merkle-comparator-v1.json"
        return json.loads(path.read_text(encoding="utf-8"))

    def test_schema_and_synthetic_flag(self, payload):
        assert payload["schema"] == "merkle-comparator-v1"
        assert payload["synthetic"] is True

    def test_sizes_agree_with_the_formula(self, payload):
        for row in payload["merkle_arm"]:
            assert row["sidecar_bytes"] == 122
            assert row["proof_bytes"] == M.proof_bytes(row["changed"])
            assert row["localisation_bytes"] == row["sidecar_bytes"] + row["proof_bytes"]

    def test_every_proof_was_genuine_and_detected(self, payload):
        for row in payload["merkle_arm"]:
            assert row["paths_accepted"] == row["changed"]
            assert row["tiles_detected_changed"] == row["changed"]

    def test_crossover_points_match_the_arithmetic(self, payload):
        summary = payload["summary"]
        # 122 + 482k first exceeds the baseline at k = floor((baseline-122)/482)+1
        assert summary["crossover_vs_bounded289"] == (18620 - 122) // 482 + 1
        assert summary["crossover_vs_full4"] == (524378 - 122) // 482 + 1

    def test_grid_arm_matches_the_published_sizes(self, payload):
        sizes = {row["configuration"]: row["sidecar_bytes"] for row in payload["grid_arm"]}
        assert sizes == {"full4": 524378, "full8": 131162, "full16": 32858, "full32": 8282}
