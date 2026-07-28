"""Phase 2 harvest -- the trust boundary.

An agent's claim that its sequence passed is NEVER accepted. Every returned
program is re-verified here, from scratch, in a clean process. This file is the
only thing standing between "an agent said PASS" and "it is true".

Usage:  python harvest.py <claims.json> [--width 8]
"""
import json
import os
import sys

import oracle
import refs

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")


def harvest(claims, w=8):
    kept, rejected = [], []
    for c in claims:
        t = c.get("target")
        prog = (c.get("program") or "").replace("\\n", "\n").strip()
        if t not in refs.TARGETS or not prog:
            rejected.append({**c, "reason": "no target or no program"})
            continue
        res = oracle.check(t, prog, w)
        if not res["ok"]:
            rejected.append({**c, "reason": oracle.format_result(res)})
            continue
        rec = {"target": t, "program": prog, "width": w,
               "cost": res["cost"], "tier": res["tier"],
               "inputs_checked": res["inputs_checked"],
               "agent_claimed_instructions": c.get("instructions"),
               "attempts": c.get("attempts"), "notes": c.get("notes", "")}
        # a claim about its own length is also a claim, so check it
        rec["claim_matched_reality"] = (
            c.get("instructions") == res["cost"]["instructions"])
        kept.append(rec)

    # keep only the shortest verified program per target
    best = {}
    for r in kept:
        cur = best.get(r["target"])
        key = (r["cost"]["instructions"], r["cost"]["weighted"], r["cost"]["depth"])
        if cur is None or key < (cur["cost"]["instructions"],
                                 cur["cost"]["weighted"], cur["cost"]["depth"]):
            best[r["target"]] = r
    return best, kept, rejected


def main():
    path = sys.argv[1]
    w = 8
    if "--width" in sys.argv:
        w = int(sys.argv[sys.argv.index("--width") + 1])
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    claims = data["claims"] if isinstance(data, dict) and "claims" in data else data

    best, kept, rejected = harvest(claims, w)
    print("re-verified %d claims: %d survived, %d REJECTED"
          % (len(claims), len(kept), len(rejected)))
    for r in rejected:
        print("  REJECTED %-22s %s" % (r.get("target"), r["reason"].splitlines()[0]))
    liars = [r for r in kept if not r["claim_matched_reality"]]
    if liars:
        print("  (%d survived but misreported their own instruction count)" % len(liars))
    print()
    for t in sorted(best):
        r = best[t]
        print("%-22s %d instr (depth %d, weighted %d)  %s"
              % (t, r["cost"]["instructions"], r["cost"]["depth"],
                 r["cost"]["weighted"], r["program"].replace("\n", " | ")))

    os.makedirs(OUT, exist_ok=True)
    dest = os.path.join(OUT, "phase2_verified_w%d.json" % w)
    with open(dest, "w", encoding="utf-8") as f:
        json.dump({"width": w, "best": best, "all_verified": kept,
                   "rejected": rejected}, f, indent=1)
    print("\nwritten: %s" % dest)


if __name__ == "__main__":
    main()
