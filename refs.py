"""Reference implementations -- the trust root for correctness.

Each reference is written in the most obvious way possible, optimising ONLY for
being self-evidently the thing its description says. They are deliberately slow
and deliberately dumb: a loop over bits beats a clever trick here, because the
whole point is that a reader can see it is right without thinking hard.

Signature: f(inputs: dict[str, np.ndarray], w: int) -> np.ndarray
"""
import numpy as np

M = lambda w: (1 << w) - 1


def _signed(a, w):
    sb = 1 << (w - 1)
    s = a.astype(np.int64)
    return np.where(s >= sb, s - (1 << w), s)


def _u(a, w):
    return (a.astype(np.int64) & M(w)).astype(np.uint64)


# ---------------------------------------------------------------- calibration
def r_abs(v, w):
    return _u(np.abs(_signed(v["x"], w)), w)


def r_sign(v, w):
    s = _signed(v["x"], w)
    return _u(np.sign(s), w)


def r_min(v, w):
    return _u(np.minimum(_signed(v["x"], w), _signed(v["y"], w)), w)


def r_max(v, w):
    return _u(np.maximum(_signed(v["x"], w), _signed(v["y"], w)), w)


def r_umin(v, w):
    return np.minimum(v["x"], v["y"])


def r_umax(v, w):
    return np.maximum(v["x"], v["y"])


def r_parity(v, w):
    """1 if the number of set bits is odd."""
    out = np.zeros_like(v["x"])
    for i in range(w):
        out = out ^ ((v["x"] >> np.uint64(i)) & np.uint64(1))
    return out


def r_popcount(v, w):
    """Count the set bits, one bit at a time."""
    out = np.zeros_like(v["x"])
    for i in range(w):
        out = out + ((v["x"] >> np.uint64(i)) & np.uint64(1))
    return out & np.uint64(M(w))


def r_isolate_lowest(v, w):
    """Keep only the lowest set bit; 0 stays 0."""
    x = v["x"]
    out = np.zeros_like(x)
    for i in range(w - 1, -1, -1):
        bit = np.uint64(1) << np.uint64(i)
        out = np.where((x & bit) != 0, bit, out)
    return out


def r_clear_lowest(v, w):
    return v["x"] & ~r_isolate_lowest(v, w) & np.uint64(M(w))


def r_is_pow2(v, w):
    """1 if exactly one bit is set."""
    return (r_popcount(v, w) == 1).astype(np.uint64)


def r_ctz(v, w):
    """Count trailing zeros. Defined as w when the input is 0."""
    x = v["x"]
    out = np.full(x.shape, w, dtype=np.uint64)
    for i in range(w - 1, -1, -1):
        out = np.where((x & (np.uint64(1) << np.uint64(i))) != 0, np.uint64(i), out)
    return out


def r_clz(v, w):
    """Count leading zeros. Defined as w when the input is 0."""
    x = v["x"]
    out = np.full(x.shape, w, dtype=np.uint64)
    for i in range(w):
        out = np.where((x & (np.uint64(1) << np.uint64(w - 1 - i))) != 0,
                       np.uint64(i), out)
    return out


# -------------------------------------------------------------------- medium
def r_avg_floor(v, w):
    """Unsigned average, rounded down, computed WITHOUT overflow (wide ints)."""
    return ((v["x"].astype(object) + v["y"].astype(object)) // 2).astype(np.uint64)


def r_avg_ceil(v, w):
    return ((v["x"].astype(object) + v["y"].astype(object) + 1) // 2).astype(np.uint64)


def r_sat_add_u(v, w):
    """Unsigned saturating add: clamp to the maximum instead of wrapping."""
    s = v["x"].astype(object) + v["y"].astype(object)
    return np.array([min(int(t), M(w)) for t in s], dtype=np.uint64)


def r_sat_sub_u(v, w):
    """Unsigned saturating subtract: clamp at 0 instead of wrapping."""
    s = v["x"].astype(object) - v["y"].astype(object)
    return np.array([max(int(t), 0) for t in s], dtype=np.uint64)


def r_reverse_bits(v, w):
    x = v["x"]
    out = np.zeros_like(x)
    for i in range(w):
        bit = (x >> np.uint64(i)) & np.uint64(1)
        out = out | (bit << np.uint64(w - 1 - i))
    return out


def r_swap_halves(v, w):
    """Swap the top and bottom halves of the word (byte swap when w=16)."""
    h = w // 2
    lo = v["x"] & np.uint64((1 << h) - 1)
    hi = v["x"] >> np.uint64(h)
    return ((lo << np.uint64(h)) | hi) & np.uint64(M(w))


# -------------------------------------------------------------------- obscure
def r_gray_encode(v, w):
    """Binary to reflected Gray code."""
    x = v["x"].astype(object)
    return np.array([int(t) ^ (int(t) >> 1) for t in x], dtype=np.uint64)


def r_gray_decode(v, w):
    """Reflected Gray code back to binary."""
    out = []
    for t in v["x"].tolist():
        acc, t = 0, int(t)
        while t:
            acc ^= t
            t >>= 1
        out.append(acc & M(w))
    return np.array(out, dtype=np.uint64)


def r_mod3(v, w):
    return (v["x"].astype(object) % 3).astype(np.uint64)


def r_mod5(v, w):
    return (v["x"].astype(object) % 5).astype(np.uint64)


def r_div3(v, w):
    return (v["x"].astype(object) // 3).astype(np.uint64)


def r_div5(v, w):
    return (v["x"].astype(object) // 5).astype(np.uint64)


def r_is_mult_of_5(v, w):
    return ((v["x"].astype(object) % 5) == 0).astype(np.uint64)


def r_exactly_one_of_low3(v, w):
    """1 when exactly one of the three lowest bits is set."""
    x = v["x"]
    n = ((x & np.uint64(1)) != 0).astype(np.uint64) \
        + ((x & np.uint64(2)) != 0).astype(np.uint64) \
        + ((x & np.uint64(4)) != 0).astype(np.uint64)
    return (n == 1).astype(np.uint64)


def r_clamp_to_15(v, w):
    """Clamp an unsigned value to at most 15."""
    return np.minimum(v["x"], np.uint64(15))


def r_nibble_max(v, w):
    """Maximum of the two nibbles of an 8-bit value (w must be 8)."""
    lo = v["x"] & np.uint64(0x0F)
    hi = (v["x"] >> np.uint64(4)) & np.uint64(0x0F)
    return np.maximum(lo, hi)


TARGETS = {
    # name                  (fn, inputs, tier, description)
    "abs":            (r_abs, ("x",), "calibration", "absolute value, signed, wrapping at the minimum"),
    "sign":           (r_sign, ("x",), "calibration", "-1, 0 or 1 according to the sign"),
    "min":            (r_min, ("x", "y"), "calibration", "signed minimum"),
    "max":            (r_max, ("x", "y"), "calibration", "signed maximum"),
    "umin":           (r_umin, ("x", "y"), "calibration", "unsigned minimum"),
    "umax":           (r_umax, ("x", "y"), "calibration", "unsigned maximum"),
    "parity":         (r_parity, ("x",), "calibration", "1 if the set-bit count is odd"),
    "popcount":       (r_popcount, ("x",), "calibration", "number of set bits"),
    "isolate_lowest": (r_isolate_lowest, ("x",), "calibration", "keep only the lowest set bit"),
    "clear_lowest":   (r_clear_lowest, ("x",), "calibration", "clear the lowest set bit"),
    "is_pow2":        (r_is_pow2, ("x",), "calibration", "1 if exactly one bit is set"),
    "ctz":            (r_ctz, ("x",), "medium", "count trailing zeros, w for zero"),
    "clz":            (r_clz, ("x",), "medium", "count leading zeros, w for zero"),
    "avg_floor":      (r_avg_floor, ("x", "y"), "medium", "unsigned average rounded down, no overflow"),
    "avg_ceil":       (r_avg_ceil, ("x", "y"), "medium", "unsigned average rounded up, no overflow"),
    "sat_add_u":      (r_sat_add_u, ("x", "y"), "medium", "unsigned saturating add"),
    "sat_sub_u":      (r_sat_sub_u, ("x", "y"), "medium", "unsigned saturating subtract"),
    "reverse_bits":   (r_reverse_bits, ("x",), "medium", "reverse the bit order"),
    "swap_halves":    (r_swap_halves, ("x",), "medium", "swap the high and low halves"),
    "gray_encode":    (r_gray_encode, ("x",), "obscure", "binary to reflected Gray code"),
    "gray_decode":    (r_gray_decode, ("x",), "obscure", "reflected Gray code to binary"),
    "mod3":           (r_mod3, ("x",), "obscure", "remainder modulo 3"),
    "mod5":           (r_mod5, ("x",), "obscure", "remainder modulo 5"),
    "div3":           (r_div3, ("x",), "obscure", "unsigned division by 3"),
    "div5":           (r_div5, ("x",), "obscure", "unsigned division by 5"),
    "is_mult_of_5":   (r_is_mult_of_5, ("x",), "obscure", "1 if divisible by 5"),
    "exactly_one_of_low3": (r_exactly_one_of_low3, ("x",), "obscure", "1 if exactly one of bits 0-2 is set"),
    "clamp_to_15":    (r_clamp_to_15, ("x",), "obscure", "clamp unsigned to at most 15"),
    "nibble_max":     (r_nibble_max, ("x",), "obscure", "maximum of the two nibbles (w=8 only)"),
}

WIDTH_SPECIFIC = {"nibble_max": (8,), "clamp_to_15": (8, 16)}
