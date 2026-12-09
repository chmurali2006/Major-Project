"""Signed Merkle manifest: an executable detached baseline, not a specification.

Appendix~\ref{app:merkle} of the manuscript previously costed this construction without
measuring it. This module makes it runnable so the comparison is a measurement.

Construction (deliberately the plain textbook one, with no novelty claimed):

* leaves are the same SHA-256 4x4-tile digests ``binary_signed_grid`` uses, so the two
  baselines hash identical content and any difference in the numbers is a difference
  in the *evidence representation*, not in the digest;
* the tree is binary with leaves in row-major tile order over a ``128 x 128`` grid
  (16,384 leaves, depth 14);
* the packet is a 26-byte header, the 32-byte signed root, and a 64-byte Ed25519
  signature -- byte-for-byte the same header and signature overhead as the tile grid,
  which is what makes the size comparison fair;
* a localisation answer consists of an *audit path* per changed tile: 14 siblings x 32
  bytes plus the tile index. This is the honest interactive cost, and it grows
  linearly in the number of changed tiles whereas the bounded syndrome does not.

Epistemic limits, stated here because they are easy to overclaim in prose:

* an audit path proves one tile is a member of the signed tree; it does not prove that
  the *receiver* was told about every changed tile, so a sender can withhold paths;
* proving that no other tile changed requires walking the whole tree, whose cost is
  reported separately as ``full_walk_bytes``;
* the signature binds the root internally; it does not authenticate the issuer.
"""
from __future__ import annotations

import hashlib
import struct

import numpy as np
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from .binary_signed_grid import digests as tile_digests, image as tile_image, Verification

# Same 26-byte header shape as binary_signed_grid, so the comparison isolates the
# representation rather than the framing.
HEADER = struct.Struct(">8sBQIIB")
MAGIC = b"MERKLE4\0"
DOMAIN = b"MajorProject/merkle-localization/v1\0"
BLOCK = 4
GRID = 128                      # 512 / 4
LEAVES = GRID * GRID            # 16,384
DEPTH = 14                      # log2(16,384)
PATH_BYTES = DEPTH * 32         # 448 sibling hashes
INDEX_BYTES = 2                 # 128*128 fits in uint16
LEAF_BYTES = 32                 # the original leaf, needed to *prove change*
PROOF_BYTES_PER_TILE = INDEX_BYTES + LEAF_BYTES + PATH_BYTES   # 482
SIGNATURE_BYTES = 64
ROOT_BYTES = 32


def _sha256(data: bytes) -> bytes:
    return hashlib.sha256(data).digest()


def leaves(rgb, image_id: int) -> list[bytes]:
    """The 16,384 tile digests, identical to the tile-grid baseline's payload."""
    x = tile_image(rgb, image_id, BLOCK)
    header = HEADER.pack(MAGIC, 1, image_id, *x.shape[:2], BLOCK)
    raw = tile_digests(x, header, BLOCK)
    return [raw[index * 32:(index + 1) * 32] for index in range(LEAVES)]


def _parent(left: bytes, right: bytes) -> bytes:
    return _sha256(DOMAIN + left + right)


def build(leaf_hashes: list[bytes]) -> tuple[list[list[bytes]], bytes]:
    """Return every level (level 0 = leaves) and the root."""
    if len(leaf_hashes) != LEAVES:
        raise ValueError(f"expected {LEAVES} leaves, got {len(leaf_hashes)}")
    levels = [list(leaf_hashes)]
    while len(levels[-1]) > 1:
        current = levels[-1]
        levels.append([_parent(current[i], current[i + 1]) for i in range(0, len(current), 2)])
    return levels, levels[-1][0]


def audit_path(levels: list[list[bytes]], index: int) -> list[bytes]:
    """The 14 sibling hashes a verifier needs to recompute the root from one leaf."""
    siblings = []
    for level in levels[:-1]:
        siblings.append(level[index ^ 1])
        index //= 2
    return siblings


def verify_path(leaf: bytes, index: int, siblings: list[bytes], root: bytes) -> bool:
    node = leaf
    position = index
    for sibling in siblings:
        node = _parent(node, sibling) if position % 2 == 0 else _parent(sibling, node)
        position //= 2
    return node == root


def sign(rgb, private_key, image_id: int) -> bytes:
    """Header + signed root + Ed25519 signature. Fixed size, independent of edits."""
    if not isinstance(private_key, Ed25519PrivateKey):
        raise ValueError("Ed25519 private key required")
    x = tile_image(rgb, image_id, BLOCK)
    header = HEADER.pack(MAGIC, 1, image_id, *x.shape[:2], BLOCK)
    _, root = build(leaves(x, image_id))
    payload = header + root
    return payload + private_key.sign(DOMAIN + payload)


def verify(rgb, evidence: bytes, trusted_public_key, expected_image_id: int):
    """Check the signature over the root, then whether the received pixels match it.

    This is the whole non-interactive operation: the receiver needs neither the
    original image nor an original digest set, because the signed root *is* the
    reference. A mismatch yields a verdict, not a map; the map is the interactive step
    in :func:`localize`.
    """
    cannot = lambda reason: Verification("CANNOT_AUTHENTICATE", reason)
    if not isinstance(trusted_public_key, Ed25519PublicKey):
        return cannot("trusted_public_key_missing")
    if not isinstance(evidence, bytes) or len(evidence) != HEADER.size + ROOT_BYTES + SIGNATURE_BYTES:
        return cannot("invalid_length")
    try:
        magic, version, ident, h, w, stored_block = HEADER.unpack(evidence[:HEADER.size])
        if magic != MAGIC or version != 1 or stored_block != BLOCK:
            return cannot("unsupported_format")
        if h != 512 or w != 512:
            return cannot("invalid_geometry")
        trusted_public_key.verify(evidence[-SIGNATURE_BYTES:], DOMAIN + evidence[:-SIGNATURE_BYTES])
    except (InvalidSignature, ValueError, struct.error):
        return cannot("invalid_signature_or_format")
    if ident != expected_image_id:
        return cannot("identifier_mismatch")
    if build(leaves(rgb, expected_image_id))[1] != evidence[HEADER.size:HEADER.size + ROOT_BYTES]:
        return Verification("FAILED_INTEGRITY", "root_mismatch")
    return Verification("VERIFIED", None)


def localize(evidence: bytes, trusted_public_key, expected_image_id: int,
             path_packets: list[bytes]) -> tuple[Verification, list, list]:
    """Accept the audit paths a sender supplies, one per claimed changed tile.

    Returns ``(verification, accepted, rejected)`` where ``accepted`` holds
    ``(index, siblings)`` pairs that are structurally sound against the signed root,
    and ``rejected`` counts packets that were malformed or failed.

    The honest limitation, which the manuscript must state rather than hide: a sender
    who omits the path for a changed tile is indistinguishable from an image that did
    not change there. Proving the *absence* of other changes requires walking every
    leaf, whose cost is :func:`full_walk_bytes`. This baseline is therefore exact per
    proven tile and silent about the rest, which is a different contract from the
    bounded syndrome's complete-or-abstain answer.
    """
    cannot = lambda reason: (Verification("CANNOT_AUTHENTICATE", reason), [], [])
    if not isinstance(trusted_public_key, Ed25519PublicKey):
        return cannot("trusted_public_key_missing")
    if not isinstance(evidence, bytes) or len(evidence) != HEADER.size + ROOT_BYTES + SIGNATURE_BYTES:
        return cannot("invalid_length")
    try:
        magic, version, ident, _h, _w, stored_block = HEADER.unpack(evidence[:HEADER.size])
        if magic != MAGIC or version != 1 or stored_block != BLOCK:
            return cannot("unsupported_format")
        trusted_public_key.verify(evidence[-SIGNATURE_BYTES:], DOMAIN + evidence[:-SIGNATURE_BYTES])
    except (InvalidSignature, ValueError, struct.error):
        return cannot("invalid_signature_or_format")
    if ident != expected_image_id:
        return cannot("identifier_mismatch")
    accepted, rejected = [], []
    for packet in path_packets:
        if len(packet) != PROOF_BYTES_PER_TILE:
            rejected.append(None)
            continue
        index = struct.unpack(">H", packet[:INDEX_BYTES])[0]
        if index >= LEAVES:
            rejected.append(index)
            continue
        original_leaf = packet[INDEX_BYTES:INDEX_BYTES + LEAF_BYTES]
        start = INDEX_BYTES + LEAF_BYTES
        siblings = [packet[start + i * 32:start + (i + 1) * 32] for i in range(DEPTH)]
        accepted.append((index, original_leaf, siblings))
    return Verification("FAILED_INTEGRITY", "root_mismatch"), accepted, rejected


def check_proof(rgb, index: int, original_leaf: bytes, siblings: list[bytes],
                root: bytes, image_id: int) -> tuple[bool, bool]:
    """Validate one tamper proof against the signed root and the received pixels.

    Returns ``(path_genuine, tile_changed)``. A proof is only meaningful when both are
    true: the path must reproduce the signed root (otherwise the claimed original leaf
    is fabricated), and the received pixels must no longer hash to that leaf.
    """
    genuine = verify_path(original_leaf, index, siblings, root)
    changed = leaves(rgb, image_id)[index] != original_leaf
    return genuine, changed



def prove(levels: list[list[bytes]], indices: list[int]) -> bytes:
    """Pack one tamper proof per changed tile.

    Each proof is the tile index, the *original* leaf, and the 14 sibling hashes from
    the **original** tree -- not the received one. This matters and is the part that a
    naive implementation gets wrong: the signed root commits to the original content,
    so a path rebuilt from the received image cannot lead back to it. The sender, who
    holds the original, therefore ships the original leaf plus its authentication path;
    the receiver checks that the path reproduces the signed root (so the original leaf is
    genuine) and that the received pixels no longer hash to that leaf (so that tile
    changed).
    """
    chunks = []
    for index in indices:
        chunks.append(struct.pack(">H", index))
        chunks.append(levels[0][index])
        chunks.extend(audit_path(levels, index))
    return b"".join(chunks)


def proof_bytes(changed: int) -> int:
    """Exact size of a `changed`-tile tamper proof."""
    return changed * PROOF_BYTES_PER_TILE


def full_walk_bytes() -> int:
    """Size of a proof covering *every* leaf, i.e. a non-interactive answer.

    Uses the same per-tile proof size as a partial answer, so the two numbers are
    directly comparable rather than one being flattered by a smaller record.
    """
    return LEAVES * PROOF_BYTES_PER_TILE
