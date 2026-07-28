"""Oracle self-check. Run: python test_oracle.py

Confirms the oracle accepts known-good sequences, rejects known-bad ones with a
correct counterexample, and that every reference runs at every width it claims.
"""
import numpy as np
import oracle
import refs

KNOWN_GOOD = {
    "abs": "t0 = sar x, {wm1}\nt1 = xor x, t0\nt2 = sub t1, t0\nret t2",
    "sign": "t0 = sar x, {wm1}\nt1 = ult 0, x\nt2 = or t0, t1\nret t2",
    "isolate_lowest": "t0 = neg x\nt1 = and x, t0\nret t1",
    "clear_lowest": "t0 = sub x, 1\nt1 = and x, t0\nret t1",
    "parity_w8": "t0 = shr x, 4\nt1 = xor x, t0\nt2 = shr t1, 2\n"
                 "t3 = xor t1, t2\nt4 = shr t3, 1\nt5 = xor t3, t4\n"
                 "t6 = and t5, 1\nret t6",
    "avg_floor": "t0 = and x, y\nt1 = xor x, y\nt2 = shr t1, 1\n"
                 "t3 = add t0, t2\nret t3",
    "umax": "t0 = ult x, y\nt1 = neg t0\nt2 = xor x, y\nt3 = and t2, t1\n"
            "t4 = xor x, t3\nret t4",
    "sat_add_u": "t0 = add x, y\nt1 = ult t0, x\nt2 = neg t1\nt3 = or t0, t2\nret t3",
}


def run():
    failures = []

    for name, tmpl in KNOWN_GOOD.items():
        target, widths = name, (8, 16)
        if name.endswith("_w8"):
            target, widths = name[:-3], (8,)
        for w in widths:
            ins = refs.TARGETS[target][1]
            if len(ins) == 2 and w > 8:
                continue
            prog = tmpl.format(wm1=w - 1)
            res = oracle.check(target, prog, w)
            print("  " + oracle.format_result(res))
            if not res["ok"]:
                failures.append((target, w))

    print()
    # a wrong program must produce a usable counterexample
    bad = oracle.check("abs", "t0 = shr x, 7\nt1 = xor x, t0\nt2 = sub t1, t0\nret t2", 8)
    assert not bad["ok"] and bad["n_failing"] == 126, bad
    assert bad["counterexample"] == {"x": 130}, bad
    print("  wrong program rejected with correct counterexample")

    # a hallucinated instruction must be rejected as malformed, not as wrong
    mal = oracle.check("abs", "t0 = bitrev x\nret t0", 8)
    assert mal["malformed"], mal
    print("  hallucinated instruction rejected as malformed")

    # every reference must run and stay inside the width
    for target, (fn, ins, tier, desc) in sorted(refs.TARGETS.items()):
        allowed = refs.WIDTH_SPECIFIC.get(target)
        for w in (8,) if len(ins) == 2 else (8, 16):
            if allowed and w not in allowed:
                continue
            v = oracle.reference_vector(target, w)
            assert v.max() <= (1 << w) - 1, "%s overflows at w=%d" % (target, w)
            assert v.size == oracle.domain_size(len(ins), w)
    print("  all %d references run clean and stay in range" % len(refs.TARGETS))

    if failures:
        print("\nFAILURES: %r" % (failures,))
        raise SystemExit(1)
    print("PASS")


if __name__ == "__main__":
    run()
