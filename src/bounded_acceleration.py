"""Equivalent NumPy/native implementation optimisations, not a new coding construction.

Reuse hash logarithms, reuse identical per-lane locators within a call, vectorise
row elimination, and optionally compile the Berlekamp-Massey locator with Numba.
No persistent image-dependent caches, probabilistic lane sampling, shortened
hashes or changes to signed-root acceptance.

The compiled locator is a line-for-line translation of
``src.bounded_syndrome.locator``; it is an engineering optimisation of a
textbook algorithm and is never described as a new code, theorem or guarantee.
If Numba is unavailable, or if ``BOUNDED_ACCEL_BACKEND=python`` is exported, the
module falls back to the pure-Python locator with byte-identical output.
"""
import os

import numpy as np

from .bounded_syndrome import inverse
from .bounded_syndrome import locator as _reference_locator
from .index_syndrome import EXP, LOG, mul

FORCE_PYTHON = os.environ.get("BOUNDED_ACCEL_BACKEND", "").strip().lower() == "python"

_NUMBA = None
_NATIVE_STATUS = "python"
try:  # pragma: no cover - exercised only when Numba is installed
    import numba as _numba
    _NUMBA = _numba
except Exception:  # pragma: no cover - absence is the documented fallback
    _NUMBA = None


if _NUMBA is not None and not FORCE_PYTHON:  # pragma: no cover - native path

    @_NUMBA.njit(cache=False, boundscheck=False, nogil=True)
    def _locator_kernel(sequence, t, exp_table, log_table):
        """Berlekamp-Massey over GF(2^16); same control flow as the reference loop."""
        width = 2 * t + 1
        c = np.zeros(width, np.int64)
        b = np.zeros(width, np.int64)
        prior = np.zeros(width, np.int64)
        c[0] = 1
        b[0] = 1
        length = 0
        shift = 1
        last = 1
        for position in range(2 * t):
            discrepancy = sequence[position]
            for j in range(1, length + 1):
                left = c[j]
                right = sequence[position - j]
                if left != 0 and right != 0:
                    discrepancy ^= exp_table[log_table[left] + log_table[right]]
            if discrepancy == 0:
                shift += 1
                continue
            for j in range(width):
                prior[j] = c[j]
            factor = 0
            if discrepancy != 0 and last != 0:
                factor = exp_table[log_table[discrepancy] + (65535 - log_table[last]) % 65535]
            for j in range(width - shift):
                left = factor
                right = b[j]
                product = 0
                if left != 0 and right != 0:
                    product = exp_table[log_table[left] + log_table[right]]
                c[j + shift] ^= product
            if 2 * length <= position:
                length = position + 1 - length
                for j in range(width):
                    b[j] = prior[j]
                last = discrepancy
                shift = 1
            else:
                shift += 1
        if length > t:
            return np.zeros(0, np.int64)
        return c[: length + 1].copy()

    _locator_jit = _locator_kernel
    _NATIVE_STATUS = "numba"
else:
    _locator_jit = None


def native_backend():
    """Return the active locator backend name: ``numba`` or ``python``."""
    return _NATIVE_STATUS


def locator_native(sequence, t):
    """Compiled locator when available; otherwise the reference implementation.

    Returns the same coefficient list as ``src.bounded_syndrome.locator`` or
    ``None`` when the syndrome sequence does not fit the correction budget.
    """
    if _locator_jit is None:
        return _reference_locator(sequence, t)
    coefficients = _locator_jit(np.asarray(sequence, dtype=np.int64), int(t), EXP, LOG)
    if coefficients.size == 0:
        return None
    return [int(value) for value in coefficients]


def locator_python(sequence, t):
    """Pure-Python locator, exposed so parity can be asserted in one process."""
    return _reference_locator(sequence, t)


def moments_fast(hashes, t):
    values = np.frombuffer(b"".join(hashes), dtype=">u2").astype(np.uint16).reshape(-1, 16)
    logarithms = LOG[values]
    zero = values == 0
    log_positions = LOG[np.arange(1, len(hashes) + 1, dtype=np.uint16)]
    result = np.empty((2 * t, 16), np.uint16)
    # Bounded temporary allocation: one moment at a time, no n*t*16 tensor.
    for j in range(2 * t):
        product = EXP[logarithms + ((j * log_positions) % 65535)[:, None]]
        product[zero] = 0
        result[j] = np.bitwise_xor.reduce(product, axis=0)
    return result


def recover_fast(delta, n, t, *, locator=None):
    points = np.arange(1, n + 1, dtype=np.uint16)
    invpoints = EXP[(65535 - LOG[points]) % 65535]
    locate = locator_native if locator is None else locator
    support = set()
    seen = set()
    for lane in range(16):
        if not delta[:, lane].any():
            continue
        polynomial = locate(delta[:, lane], t)
        if polynomial is None:
            return None
        coefficients = tuple(polynomial)
        if coefficients in seen:
            continue
        seen.add(coefficients)
        value = np.zeros(n, np.uint16)
        for coefficient in reversed(polynomial):
            value = mul(value, invpoints) ^ np.uint16(coefficient)
        found = np.flatnonzero(value == 0)
        if len(found) != len(polynomial) - 1:
            return None
        support.update(map(int, found))
        if len(support) > t:
            return None
    if not support:
        return None
    indices = sorted(support)
    k = len(indices)
    alphas = np.array(indices, np.uint16) + 1
    matrix = np.zeros((k, k + 16), np.uint16)
    powers = np.ones(k, np.uint16)
    for row in range(k):
        matrix[row, :k] = powers
        powers = mul(powers, alphas)
    matrix[:, k:] = delta[:k]
    for column in range(k):
        candidates = np.flatnonzero(matrix[column:, column])
        if not len(candidates):
            return None
        pivot = column + int(candidates[0])
        matrix[[column, pivot]] = matrix[[pivot, column]]
        matrix[column] = mul(matrix[column], inverse(int(matrix[column, column])))
        factors = matrix[:, column].copy()
        factors[column] = 0
        matrix ^= mul(factors[:, None], matrix[column][None, :])
    return indices, matrix[:, k:]
