"""Phase 1 -- exhaustive enumeration, bottom up, with observational-equivalence
pruning.

Build the set of all output vectors reachable by programs of length 0, then 1,
then 2 ... If two programs produce the same output on every input they are
interchangeable everywhere, so only the first is kept. That single pruning is
what makes the search finish at all.

LEVEL ACCOUNTING (this is easy to get wrong): a program of length L ends in one
operation whose two operands are subexpressions costing i and j instructions,
where i + j + 1 == L. So level L is built from the CROSS PRODUCT OF LEVEL PAIRS
summing to L-1 -- not from "the newest level combined with everything", which
silently produces much longer programs mislabelled as short ones.

WHAT THIS PROVES, EXACTLY -- read this before quoting any result.

Each pool entry is a TREE: cost(parent) = cost(a) + cost(b) + 1. That formula
charges a shared subexpression twice. A real program is a DAG, where an
intermediate computed once can be used many times, so a DAG can be strictly
cheaper than its tree expansion.

Therefore an empty result at level L proves only:

    no program of length <= L exists IN WHICH EVERY INTERMEDIATE IS USED AT
    MOST ONCE, over the stated op set and constant set.

It does NOT rule out a shorter program that reuses a value. This is not
hypothetical -- Phase 2 found a 3-instruction is_pow2

    t0 = sub x, 1 ; t1 = xor x, t0 ; t2 = ult t0, t1

using only ops and constants inside the searched space. Its tree expansion
costs 4 (t0 recomputed), so this enumerator filed it at level 4 and never saw
it at level 3, while claiming level 3 was empty. Every claim string below says
"tree-shaped" for that reason.
"""
import numpy as np
import isa
import oracle
import refs

ALL_BINOPS = ("add", "sub", "mul", "and", "or", "xor", "slt", "ult", "eq")
SHIFT_OPS = ("shl", "shr", "sar")
UNARY = ("not", "neg")
N_OPS = len(ALL_BINOPS) + len(SHIFT_OPS) + len(UNARY)


def small_consts(w):
    """A deliberately small constant set, so deeper search can finish.
    Every claim is relative to this set and says so.

    Shift counts 0..w-1 MUST be present: the ISA requires a shift count to be a
    literal, so a count missing from this set makes that shift unreachable.
    """
    c = set(range(w))
    c |= {w, (1 << w) - 1, 1 << (w - 1), ((1 << w) - 1) ^ 1}
    return sorted(v for v in c if 0 <= v <= (1 << w) - 1)


def all_consts(w):
    return list(range(1 << w))


def _pack_dtype(w):
    return np.uint8 if w <= 8 else (np.uint16 if w <= 16 else np.uint32)


class Pool:
    """Distinct output vectors, each with the cheapest program producing it."""

    def __init__(self, dom, w):
        self.dom, self.w = dom, w
        self.names = list(dom)
        self.D = len(next(iter(dom.values())))
        self.pdt = _pack_dtype(w)
        self.vecs, self.prov, self.level = [], [], []
        self.index = {}
        self.by_level = {}

    def add(self, vec, prov, level):
        p = vec.astype(self.pdt)
        k = p.tobytes()
        if k in self.index:
            return False
        self.index[k] = len(self.vecs)
        # store packed: at w=8 this is 8x smaller than uint64, which is the
        # difference between the pool fitting in memory and not
        self.vecs.append(p)
        self.prov.append(prov)
        self.level.append(level)
        self.by_level.setdefault(level, []).append(len(self.vecs) - 1)
        return True

    def find(self, vec):
        return self.index.get(vec.astype(self.pdt).tobytes())

    def seed(self, consts):
        for n in self.names:
            self.add(self.dom[n], ("in", n), 0)
        self.n_inputs = len(self.names)
        # imm_pos maps a value to the position of its LITERAL entry. Shift
        # counts must resolve through this, never through find(), because a
        # derived expression can evaluate to the same constant and would then
        # be emitted as a register operand -- which the ISA forbids.
        self.imm_pos = {}
        for c in consts:
            self.add(np.full(self.D, c, dtype=np.uint64), ("imm", c), 0)
            self.imm_pos[c] = self.index[
                np.full(self.D, c, dtype=np.uint64).astype(self.pdt).tobytes()]

    def is_const(self, i):
        return self.prov[i][0] == "imm"

    def render(self, i):
        lines, counter, memo = [], [0], {}

        def emit(j):
            if j in memo:
                return memo[j]
            p = self.prov[j]
            if p[0] == "in":
                memo[j] = p[1]
            elif p[0] == "imm":
                memo[j] = str(p[1])
            elif p[0] == "un":
                sa = emit(p[2])
                t = "t%d" % counter[0]; counter[0] += 1
                lines.append("%s = %s %s" % (t, p[1], sa))
                memo[j] = t
            else:
                sa, sb = emit(p[2]), emit(p[3])
                t = "t%d" % counter[0]; counter[0] += 1
                lines.append("%s = %s %s, %s" % (t, p[1], sa, sb))
                memo[j] = t
            return memo[j]

        out = emit(i)
        lines.append("ret %s" % out)
        return "\n".join(lines)


def _chunks(n, size):
    for s in range(0, n, size):
        yield s, min(s + size, n)


def search(target, w, max_len=3, consts=None, pool_cap=1_500_000,
           chunk=50_000, verbose=False, log=None):
    fn, ins, tier, desc = refs.TARGETS[target]
    dom = oracle.domain(len(ins), w)
    want = fn(dom, w).astype(np.uint64)
    consts = small_consts(w) if consts is None else consts
    say = log or (print if verbose else (lambda *a: None))

    P = Pool(dom, w)
    P.seed(consts)
    say("  seed %d vectors (%d input(s) + %d constants)"
        % (len(P.vecs), len(ins), len(consts)))

    hit = P.find(want)
    if hit is not None:
        return _found(P, hit, target, w, 0, consts, tier, desc, max_len)

    for lvl in range(1, max_len + 1):
        # operand pairs whose costs sum to lvl-1
        pairs = []
        for i in range(lvl):
            j = lvl - 1 - i
            for a in P.by_level.get(i, ()):
                for b in P.by_level.get(j, ()):
                    if P.is_const(a) and P.is_const(b):
                        continue      # constant folding only makes constants
                    pairs.append((a, b))
        say("  level %d: %d operand pairs" % (lvl, len(pairs)))

        V = np.array(P.vecs) if P.vecs else None
        if pairs:
            ia = np.fromiter((p[0] for p in pairs), np.int64, len(pairs))
            ib = np.fromiter((p[1] for p in pairs), np.int64, len(pairs))
            for op in ALL_BINOPS:
                for s, e in _chunks(len(pairs), chunk):
                    A, B = V[ia[s:e]], V[ib[s:e]]
                    R = isa.apply_op(op, A, B, w)
                    m = np.nonzero((R == want).all(axis=1))[0]
                    if m.size:
                        r = int(m[0])
                        P.add(R[r], ("bin", op, int(ia[s + r]), int(ib[s + r])), lvl)
                        return _found(P, P.find(R[r]), target, w, lvl,
                                      consts, tier, desc, max_len)
                    for r in range(R.shape[0]):
                        P.add(R[r], ("bin", op, int(ia[s + r]), int(ib[s + r])), lvl)
                    if len(P.vecs) > pool_cap:
                        return _capped(target, w, lvl, consts, len(P.vecs), tier, desc)

        # shifts: count must be an immediate, so cost is cost(operand) + 1
        prev = list(P.by_level.get(lvl - 1, ()))
        for op in SHIFT_OPS:
            for k in range(w):
                kpos = P.imm_pos.get(k)
                if kpos is None:
                    continue          # k is not a declared literal constant
                kk = np.full(P.D, k, dtype=np.uint64)
                for a in prev:
                    R = isa.apply_op(op, P.vecs[a], kk, w)
                    if np.array_equal(R, want):
                        P.add(R, ("bin", op, a, kpos), lvl)
                        return _found(P, P.find(R), target, w, lvl,
                                      consts, tier, desc, max_len)
                    P.add(R, ("bin", op, a, kpos), lvl)

        for op in UNARY:
            for a in prev:
                R = isa.apply_op(op, P.vecs[a], None, w)
                if np.array_equal(R, want):
                    P.add(R, ("un", op, a), lvl)
                    return _found(P, P.find(R), target, w, lvl,
                                  consts, tier, desc, max_len)
                P.add(R, ("un", op, a), lvl)

        say("     -> %d new, pool %d" % (len(P.by_level.get(lvl, ())), len(P.vecs)))
        if not P.by_level.get(lvl):
            break

    return {"target": target, "width": w, "tier": tier, "description": desc,
            "status": "proved_none", "max_len_searched": max_len,
            "n_consts": len(consts), "consts": consts, "pool": len(P.vecs),
            "shape_restriction": "tree-shaped only (no reused intermediates)",
            "claim": ("no TREE-SHAPED program of length <= %d computes %s at "
                      "w=%d, over %d ops and the %d-element constant set %s. "
                      "Programs that reuse an intermediate value are NOT ruled "
                      "out." % (max_len, target, w, N_OPS, len(consts), consts))}


class HarnessBug(Exception):
    """The enumerator produced something the oracle rejects. Never a result --
    always a bug in the enumerator, and it must stop the run loudly."""


def _found(P, i, target, w, lvl, consts, tier, desc, max_len):
    text = P.render(i)
    res = oracle.check(target, text, w)
    # The enumerator claims a length; the oracle is the authority on whether
    # the program is legal and correct. If they disagree, the enumerator is
    # wrong -- refuse to return a result.
    if not res["ok"]:
        raise HarnessBug(
            "enumerator produced a program the oracle rejects for %s w=%d:\n%s\n%s"
            % (target, w, text, oracle.format_result(res)))
    if res["cost"]["instructions"] != lvl:
        raise HarnessBug(
            "enumerator claims length %d but the program has %d instructions "
            "for %s w=%d:\n%s" % (lvl, res["cost"]["instructions"], target, w, text))
    return {"target": target, "width": w, "tier": tier, "description": desc,
            "status": "optimal", "length": lvl, "program": text,
            "n_consts": len(consts), "consts": consts,
            "verified": res["ok"], "cost": res.get("cost"),
            "max_len_searched": max_len,
            "shape_restriction": "tree-shaped only (no reused intermediates)",
            "claim": ("%d instructions, minimal among TREE-SHAPED programs for "
                      "%s at w=%d (exhaustive over %d ops and %d constants). A "
                      "shorter program that reuses an intermediate is not ruled "
                      "out." % (lvl, target, w, N_OPS, len(consts)))}


def _capped(target, w, lvl, consts, pool, tier, desc):
    return {"target": target, "width": w, "tier": tier, "description": desc,
            "status": "capped", "level_reached": lvl, "pool": pool,
            "n_consts": len(consts), "consts": consts,
            "claim": ("hit the pool cap during level %d -- exhaustive only "
                      "through length %d" % (lvl, lvl - 1))}
