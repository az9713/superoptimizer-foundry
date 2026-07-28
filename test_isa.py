"""Self-check for the evaluator. Run: python test_isa.py

Every op is checked against an independent pure-Python definition on the FULL
input domain at w=8 (and w=4, to catch width-dependent mistakes). If this file
does not print PASS, nothing downstream means anything.
"""
import itertools
import numpy as np
import isa


def py_signed(v, w):
    return v - (1 << w) if v >= (1 << (w - 1)) else v


def py_op(op, a, b, w):
    """Independent definition of each op, written from the spec in plain Python."""
    m = (1 << w) - 1
    sa, sb = py_signed(a, w), py_signed(b, w) if b is not None else None
    if op == "add":
        return (a + b) & m
    if op == "sub":
        return (a - b) & m
    if op == "mul":
        return (a * b) & m
    if op == "and":
        return a & b
    if op == "or":
        return a | b
    if op == "xor":
        return a ^ b
    if op == "shl":
        return (a << b) & m
    if op == "shr":
        return (a >> b) & m
    if op == "sar":
        return (sa >> b) & m           # Python >> on a negative int is arithmetic
    if op == "slt":
        return 1 if sa < sb else 0
    if op == "ult":
        return 1 if a < b else 0
    if op == "eq":
        return 1 if a == b else 0
    if op == "not":
        return (~a) & m
    if op == "neg":
        return (-a) & m
    if op == "mov":
        return a
    raise AssertionError(op)


def check_ops(w):
    dom = np.arange(1 << w, dtype=np.uint64)
    A, B = np.meshgrid(dom, dom, indexing="ij")
    A, B = A.ravel(), B.ravel()
    for op in isa.BINOPS:
        if op in isa.SHIFTS:
            for k in range(w):
                got = isa.apply_op(op, A, np.full(A.size, k, dtype=np.uint64), w)
                want = np.array([py_op(op, int(a), k, w) for a in dom], dtype=np.uint64)
                got_first = got.reshape(1 << w, 1 << w)[:, 0]
                assert np.array_equal(got_first, want), (op, k, w)
        else:
            got = isa.apply_op(op, A, B, w)
            want = np.array([py_op(op, int(a), int(b), w)
                             for a, b in zip(A.tolist(), B.tolist())], dtype=np.uint64)
            assert np.array_equal(got, want), (op, w)
    for op in isa.UNOPS:
        got = isa.apply_op(op, dom, None, w)
        want = np.array([py_op(op, int(a), None, w) for a in dom], dtype=np.uint64)
        assert np.array_equal(got, want), (op, w)


def check_parser():
    ok = "t0 = sar x, 7\nt1 = xor x, t0\nt2 = sub t1, t0\nret t2\n"
    assert isa.cost(ok, {"x"}, 8) == (3, 3, 3)

    bad = [
        ("t0 = sar x, 8\nret t0", "shift count out of range"),
        ("t0 = sar x, y\nret t0", "variable shift count"),
        ("t0 = frobnicate x, 1\nret t0", "hallucinated op"),
        ("t0 = add x\nret t0", "wrong arity"),
        ("t0 = add x, t9\nret t0", "undefined temp"),
        ("t0 = add x, 256\nret t0", "literal too wide for w=8"),
        ("t0 = add x, 1", "no ret"),
        ("t0 = add x, 1\nt0 = add x, 2\nret t0", "temp assigned twice"),
    ]
    for src, why in bad:
        try:
            isa.parse(src, {"x", "y"}, 8)
        except isa.ISAError:
            continue
        raise AssertionError("should have been rejected (%s): %r" % (why, src))


def check_known_sequences():
    """Hand-traced sequences from the plan document must actually work."""
    w = 8
    x = np.arange(256, dtype=np.uint64)
    absv = "t0 = sar x, 7\nt1 = xor x, t0\nt2 = sub t1, t0\nret t2"
    got = isa.evaluate(absv, {"x": x}, w)
    want = np.array([abs(py_signed(int(v), w)) & 0xFF for v in x], dtype=np.uint64)
    assert np.array_equal(got, want), "3-instruction abs failed"

    # The deliberately broken variant from the plan: shr instead of sar.
    # NOTE: the plan document originally claimed 128 failing inputs. Exhaustive
    # checking says 126 -- x=128 and x=129 agree by coincidence, because
    # (x^1)-1 happens to equal 256-x at exactly those two points. The estimate
    # was wrong by 2 and the oracle caught it; the document has been corrected.
    broken = absv.replace("sar", "shr")
    bad = isa.evaluate(broken, {"x": x}, w)
    diff = np.nonzero(bad != want)[0]
    assert diff.size == 126, "expected 126 failing inputs, got %d" % diff.size
    assert int(diff[0]) == 130, "expected first divergence at 130, got %d" % diff[0]
    for coincidence in (128, 129):
        assert bad[coincidence] == want[coincidence], (
            "%d was expected to agree by coincidence" % coincidence)
    assert int(bad[0xFB]) == 0xF9 and int(want[0xFB]) == 0x05, (
        "plan document claims x=0xFB gives 0xF9 vs expected 0x05; got %#x vs %#x"
        % (int(bad[0xFB]), int(want[0xFB])))

    # depth must distinguish a chain from a tree
    chain = "t0 = add x, 1\nt1 = add t0, 1\nt2 = add t1, 1\nret t2"
    tree = "t0 = add x, 1\nt1 = add x, 2\nt2 = add t0, t1\nret t2"
    assert isa.cost(chain, {"x"}, 8)[1] == 3
    assert isa.cost(tree, {"x"}, 8)[1] == 2
    assert isa.cost("t0 = mul x, x\nret t0", {"x"}, 8)[2] == 3, "mul must weigh 3"


if __name__ == "__main__":
    for w in (4, 8):
        check_ops(w)
        print("  ops verified exhaustively at w=%d (%d pairs)" % (w, (1 << w) ** 2))
    check_parser()
    print("  parser rejects all 8 malformed programs")
    check_known_sequences()
    print("  known-good sequences and cost model verified")
    print("PASS")
