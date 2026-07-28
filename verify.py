"""Agent-facing verification tool.

    python verify.py <target> <program-file> [--width 8] [--json]
    python verify.py --list
    python verify.py --spec <target>

Exit code 0 means the program is correct on EVERY possible input. Anything else
means it is not, and the output names an input where it goes wrong.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle          # noqa: E402
import refs            # noqa: E402
import isa             # noqa: E402


def spec_text(target, w):
    fn, ins, tier, desc = refs.TARGETS[target]
    return (
        "target      : %s\n"
        "description : %s\n"
        "tier        : %s\n"
        "inputs      : %s   (width %d bits, values 0..%d)\n"
        "domain      : %d input combinations, all of them checked\n"
        % (target, desc, tier, ", ".join(ins), w, (1 << w) - 1,
           oracle.domain_size(len(ins), w)))


def main(argv=None):
    ap = argparse.ArgumentParser(add_help=True)
    ap.add_argument("target", nargs="?")
    ap.add_argument("program", nargs="?")
    ap.add_argument("--width", type=int, default=8)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--spec", action="store_true")
    ap.add_argument("--text", help="program source inline instead of a file")
    a = ap.parse_args(argv)

    if a.list:
        for t in sorted(refs.TARGETS):
            fn, ins, tier, desc = refs.TARGETS[t]
            print("%-22s %-12s %-6s %s" % (t, tier, ",".join(ins), desc))
        return 0

    if not a.target or a.target not in refs.TARGETS:
        print("unknown target %r -- use --list" % (a.target,))
        return 2

    if a.spec:
        print(spec_text(a.target, a.width))
        return 0

    if a.text is not None:
        src = a.text.replace("\\n", "\n")
    elif a.program:
        with open(a.program, "r", encoding="utf-8") as f:
            src = f.read()
    else:
        src = sys.stdin.read()

    res = oracle.check(a.target, src, a.width)
    if a.json:
        print(json.dumps(res, indent=1))
    else:
        print(oracle.format_result(res))
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
