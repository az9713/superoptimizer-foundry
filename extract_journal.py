"""Pull agent results out of a workflow journal.

Used when a workflow is stopped before completion: the finished agents' results
are already in the journal, so their work is not lost.
"""
import json
import os
import sys


def extract(journal_path):
    claims, targets_seen = [], set()
    with open(journal_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            if rec.get("type") != "result":
                continue
            r = rec.get("result")
            if isinstance(r, str):
                try:
                    r = json.loads(r)
                except json.JSONDecodeError:
                    continue
            if isinstance(r, dict) and "target" in r:
                claims.append(r)
                targets_seen.add(r["target"])
    return claims, targets_seen


if __name__ == "__main__":
    jp = sys.argv[1]
    out = sys.argv[2] if len(sys.argv) > 2 else "results/phase2_claims.json"
    claims, seen = extract(jp)
    print("extracted %d agent results covering %d targets" % (len(claims), len(seen)))
    for c in claims:
        print("  %-22s found=%-5s instr=%-4s attempts=%s"
              % (c.get("target"), c.get("found"), c.get("instructions"),
                 c.get("attempts")))
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"claims": claims}, f, indent=1)
    print("written: %s" % out)
