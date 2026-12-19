"""Ed25519 signatures with the standard library only.

Discord signs every interaction request with Ed25519. KazmaX ships no
cryptography package, and the developer guide allows a third-party import
only inside an adapter method for the module's own SDK, so the check lives
here and uses ``hashlib`` only. ``sign`` exists for the simulator and its
tests: the private seeds are made up and never leave the process.
"""

from __future__ import annotations

import hashlib

_P = 2**255 - 19
_L = 2**252 + 27742317777372353535851937790883648493
_D = (-121665 * pow(121666, _P - 2, _P)) % _P
_SQRT_M1 = pow(2, (_P - 1) // 4, _P)


def _recover_x(y: int, sign: int) -> int | None:
    if y >= _P:
        return None
    x2 = (y * y - 1) * pow(_D * y * y + 1, _P - 2, _P) % _P
    x = pow(x2, (_P + 3) // 8, _P)
    if (x * x - x2) % _P != 0:
        x = x * _SQRT_M1 % _P
    if (x * x - x2) % _P != 0:
        return None
    if x == 0 and sign:
        return None
    if x & 1 != sign:
        x = _P - x
    return x


def _decode(data: bytes) -> tuple[int, int] | None:
    if len(data) != 32:
        return None
    y = int.from_bytes(data, "little") & ((1 << 255) - 1)
    x = _recover_x(y, data[31] >> 7)
    if x is None:
        return None
    return x, y


def _encode(point: tuple[int, int]) -> bytes:
    x, y = point
    data = bytearray(y.to_bytes(32, "little"))
    data[31] |= (x & 1) << 7
    return bytes(data)


def _add(p: tuple[int, int], q: tuple[int, int]) -> tuple[int, int]:
    x1, y1 = p
    x2, y2 = q
    t = _D * x1 * x2 * y1 * y2 % _P
    x3 = (x1 * y2 + x2 * y1) * pow(1 + t, _P - 2, _P) % _P
    y3 = (y1 * y2 + x1 * x2) * pow(1 - t, _P - 2, _P) % _P
    return x3, y3


def _mul(k: int, point: tuple[int, int]) -> tuple[int, int]:
    result = (0, 1)
    addend = point
    while k:
        if k & 1:
            result = _add(result, addend)
        addend = _add(addend, addend)
        k >>= 1
    return result


def _base() -> tuple[int, int]:
    y = 4 * pow(5, _P - 2, _P) % _P
    x = _recover_x(y, 0)
    assert x is not None
    return x, y


_B = _base()


def verify(public_key: bytes, message: bytes, signature: bytes) -> bool:
    """True when ``signature`` is a valid Ed25519 signature of ``message``.

    The equation is checked strictly, not cofactored: a small-order point is
    not accepted in place of a real signature.
    """
    if not isinstance(public_key, bytes) or not isinstance(message, bytes):
        return False
    if not isinstance(signature, bytes) or len(signature) != 64:
        return False
    point = _decode(public_key)
    if point is None:
        return False
    r_point = _decode(signature[:32])
    if r_point is None:
        return False
    s = int.from_bytes(signature[32:], "little")
    if s >= _L:
        return False
    k = int.from_bytes(
        hashlib.sha512(signature[:32] + public_key + message).digest(), "little"
    ) % _L
    return _mul(s, _B) == _add(r_point, _mul(k, point))


def sign(seed: bytes, message: bytes) -> tuple[bytes, bytes]:
    """(public key, signature) for a 32-byte seed. The simulator uses this."""
    if not isinstance(seed, bytes) or len(seed) != 32:
        raise ValueError("the seed is 32 bytes")
    if not isinstance(message, bytes):
        raise TypeError("the message is bytes")
    digest = hashlib.sha512(seed).digest()
    scalar = int.from_bytes(digest[:32], "little")
    scalar &= (1 << 254) - 8
    scalar |= 1 << 254
    public_key = _encode(_mul(scalar, _B))
    nonce = int.from_bytes(
        hashlib.sha512(digest[32:] + message).digest(), "little"
    ) % _L
    r_point = _encode(_mul(nonce, _B))
    k = int.from_bytes(
        hashlib.sha512(r_point + public_key + message).digest(), "little"
    ) % _L
    s = (nonce + k * scalar) % _L
    return public_key, r_point + s.to_bytes(32, "little")
