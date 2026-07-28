"""The oracle: exhaustive equivalence checking over the WHOLE input domain.

No sampling. A candidate either agrees with the reference on every possible
input, or the oracle reports a specific input where it does not.
"""
import numpy as np
import isa
import refs


def domain(n_inputs, w):
    """Every possible input tuple, as named arrays."""
    dom = np.arange(1 << w, dtype=np.uint64)
    if n_inputs == 1:
        return {"x": dom}
    if n_inputs == 2:
        A, B = np.meshgrid(dom, dom, indexing="ij")
        return {"x": A.ravel(), "y": B.ravel()}
    raise ValueError("only 1 or 2 inputs supported")


def domain_size(n_inputs, w):
    return (1 << w) ** n_inputs


def reference_vector(target, w):
    fn, ins, _tier, _desc = refs.TARGETS[target]
    return fn(domain(len(ins), w), w).astype(np.uint64)


def check(target, program_text, w, want=None):
    """Verify a candidate. Returns a plain dict, JSON-safe.

    ok=True means: agrees with the reference on all domain_size inputs.
    """
    fn, ins, tier, desc = refs.TARGETS[target]
    dom = domain(len(ins), w)
    if want is None:
        want = fn(dom, w).astype(np.uint64)

    try:
        got = isa.evaluate(program_text, dom, w).astype(np.uint64)
    except isa.ISAError as e:
        return {"ok": False, "malformed": True, "error": str(e),
                "target": target, "width": w}

    bad = np.nonzero(got != want)[0]
    n_checked = int(want.size)
    res = {"target": target, "width": w, "tier": tier, "description": desc,
           "inputs_checked": n_checked, "malformed": False,
           "n_failing": int(bad.size), "ok": bool(bad.size == 0)}
    if bad.size:
        i = int(bad[0])
        res["counterexample"] = {
            name: int(dom[name][i]) for name in ins
        }
        res["got"] = int(got[i])
        res["expected"] = int(want[i])
    else:
        n, d, wt = isa.cost(program_text, set(ins), w)
        res["cost"] = {"instructions": n, "depth": d, "weighted": wt}
    return res


def check_widths(target, program_text, widths=(8, 16)):
    """Verify at several widths. A sequence that only works at one width is
    real, but must be reported as width-specific rather than general."""
    out = {}
    for w in widths:
        allowed = refs.WIDTH_SPECIFIC.get(target)
        if allowed is not None and w not in allowed:
            out[w] = {"skipped": "target is only defined at widths %s" % (allowed,)}
            continue
        fn, ins, _t, _d = refs.TARGETS[target]
        if len(ins) == 2 and w > 8:
            out[w] = {"skipped": "2-input domain at w=%d is 2**%d; use check_wide"
                                 % (w, 2 * w)}
            continue
        out[w] = check(target, program_text, w)
    return out


def format_result(res):
    if res.get("malformed"):
        return "MALFORMED  %s" % res["error"]
    if res["ok"]:
        c = res["cost"]
        return ("PASS  %s w=%d  all %d inputs agree  |  %d instructions, "
                "depth %d, weighted %d"
                % (res["target"], res["width"], res["inputs_checked"],
                   c["instructions"], c["depth"], c["weighted"]))
    ce = ", ".join("%s=%#x" % (k, v) for k, v in res["counterexample"].items())
    return ("FAIL  %s w=%d  %d of %d inputs disagree\n"
            "      first divergence at %s   got %#x   expected %#x"
            % (res["target"], res["width"], res["n_failing"],
               res["inputs_checked"], ce, res["got"], res["expected"]))
