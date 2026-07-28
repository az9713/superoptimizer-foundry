"""Phase 1 driver: run exhaustive enumeration over every target and record what
was proved. Writes results/phase1_w<N>.json.

Usage:  python phase1.py [width] [max_len]
"""
import json
import os
import sys
import time
import bruteforce as bf
import oracle
import refs

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")


def run(w=8, max_len=3, time_cap=180.0):
    os.makedirs(OUT, exist_ok=True)
    consts = bf.small_consts(w)
    results, t_all = {}, time.time()
    print("width %d, max_len %d, %d constants: %s\n" % (w, max_len, len(consts), consts))

    for target in sorted(refs.TARGETS):
        fn, ins, tier, desc = refs.TARGETS[target]
        allowed = refs.WIDTH_SPECIFIC.get(target)
        if allowed and w not in allowed:
            print("%-22s skipped (defined only at widths %s)" % (target, allowed))
            continue

        # A two-input domain is (2**w)**2 wide. At w=8 that is 65,536 entries
        # per pooled vector, and the pool needs hundreds of thousands of them --
        # tens of gigabytes. So two-input targets are enumerated at w=4, whose
        # domain (256) matches one-input at w=8. The optimality claim is then
        # stated FOR w=4 and must not be silently promoted to w=8; any program
        # found is separately re-verified at w=8 by the oracle.
        two = len(ins) == 2
        ew = 4 if two else w
        econsts = bf.small_consts(ew)

        t = time.time()
        try:
            r = bf.search(target, ew, max_len=max_len, consts=econsts,
                          pool_cap=1_500_000, chunk=50_000)
        except bf.HarnessBug as e:
            print("%-22s HARNESS BUG: %s" % (target, e))
            raise
        r["seconds"] = round(time.time() - t, 2)
        r["n_inputs"] = len(ins)
        r["enumerated_at_width"] = ew
        if ew != w:
            r["width_caveat"] = ("enumerated at w=%d (a two-input domain at w=%d "
                                 "does not fit in memory); the optimality claim "
                                 "is for w=%d only" % (ew, w, ew))
        # a program found by enumeration must also survive the oracle at the
        # headline width, or it is width-specific and gets labelled as such
        if r["status"] == "optimal" and ew != w:
            chk = oracle.check(target, r["program"], w)
            r["holds_at_w%d" % w] = bool(chk["ok"])
            if not chk["ok"]:
                r["width_specific"] = True
        results[target] = r

        status = r["status"]
        extra = ""
        if status == "optimal":
            extra = "  len=%d  %s" % (r["length"], r["program"].replace("\n", " | "))
        elif status == "proved_none":
            extra = "  nothing at length <= %d" % r["max_len_searched"]
        elif status == "capped":
            extra = "  pool cap at level %d" % r["level_reached"]
        print("%-22s %-12s %6.1fs%s" % (target, status, r["seconds"], extra))

    path = os.path.join(OUT, "phase1_w%d.json" % w)
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"width": w, "max_len": max_len, "consts": consts,
                   "ops": list(bf.ALL_BINOPS + bf.SHIFT_OPS + bf.UNARY),
                   "results": results}, f, indent=1)

    n_opt = sum(1 for r in results.values() if r["status"] == "optimal")
    n_none = sum(1 for r in results.values() if r["status"] == "proved_none")
    n_cap = sum(1 for r in results.values() if r["status"] == "capped")
    print("\n%d targets in %.0fs -- %d proved optimal, %d proved-none, %d capped"
          % (len(results), time.time() - t_all, n_opt, n_none, n_cap))
    print("written: %s" % path)
    return results


if __name__ == "__main__":
    w = int(sys.argv[1]) if len(sys.argv) > 1 else 8
    ml = int(sys.argv[2]) if len(sys.argv) > 2 else 3
    run(w, ml)
