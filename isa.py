"""Instruction set, evaluator and cost model for the Superoptimizer Foundry.

PINNED SEMANTICS -- see SPEC.md. Summary:
  * values are w-bit unsigned; every op wraps mod 2**w
  * shift counts MUST be immediate literals in [0, w-1]  (no variable shifts,
    no out-of-range shifts -- the ambiguity is removed by construction)
  * immediates may appear as the SECOND operand of any binary op, free
  * cost = (instruction count, dependency depth, weighted count)
"""
import re
import numpy as np

BINOPS = ("add", "sub", "mul", "and", "or", "xor",
          "shl", "shr", "sar", "slt", "ult", "eq")
UNOPS = ("not", "neg", "mov")
SHIFTS = ("shl", "shr", "sar")
OPS = BINOPS + UNOPS

# weighted cost: multiply is the only op that is meaningfully slower on real
# hardware at these widths. Everything else is a single cheap ALU operation.
WEIGHT = {"mul": 3}
DEFAULT_WEIGHT = 1


class ISAError(Exception):
    """Raised for any malformed program. Never raised for a merely wrong one."""


def mask_of(w):
    return (1 << w) - 1


def to_signed(a, w):
    """Reinterpret w-bit unsigned values as two's-complement signed."""
    sb = 1 << (w - 1)
    s = a.astype(np.int64)
    return np.where(s >= sb, s - (1 << w), s)


def apply_op(op, a, b, w):
    """Apply one operation to numpy arrays. Returns a uint64 array, masked."""
    m = np.uint64(mask_of(w))
    a = a.astype(np.uint64)
    if b is not None:
        b = b.astype(np.uint64)

    if op == "add":
        r = a + b
    elif op == "sub":
        r = a - b
    elif op == "mul":
        r = a * b
    elif op == "and":
        r = a & b
    elif op == "or":
        r = a | b
    elif op == "xor":
        r = a ^ b
    elif op == "shl":
        r = a << b
    elif op == "shr":
        r = a >> b
    elif op == "sar":
        s = to_signed(a, w)
        r = (s >> b.astype(np.int64)).astype(np.int64)
        return (r & np.int64(mask_of(w))).astype(np.uint64)
    elif op == "slt":
        r = (to_signed(a, w) < to_signed(b, w)).astype(np.uint64)
        return r
    elif op == "ult":
        return (a < b).astype(np.uint64)
    elif op == "eq":
        return (a == b).astype(np.uint64)
    elif op == "not":
        r = ~a
    elif op == "neg":
        r = np.uint64(0) - a
    elif op == "mov":
        r = a
    else:
        raise ISAError("unknown op %r" % (op,))
    return r & m


_LINE = re.compile(r"^\s*(?:(t\d+)\s*=\s*(\w+)\s+(.+)|ret\s+(\S+))\s*$")


def _parse_operand(tok, inputs, temps, w):
    tok = tok.strip()
    if tok in inputs:
        return ("in", tok)
    if tok in temps:
        return ("tmp", tok)
    try:
        v = int(tok, 0)
    except ValueError:
        raise ISAError("unknown operand %r (not an input, temp or literal)" % (tok,))
    if not (0 <= v <= mask_of(w)):
        raise ISAError("literal %s does not fit in %d bits" % (tok, w))
    return ("imm", v)


def parse(text, inputs, w):
    """Parse a program. Returns (instrs, ret_name).

    instrs: list of (dst, op, operand, operand_or_None)
    Raises ISAError on anything malformed -- this is how hallucinated
    instructions are rejected before they ever reach the oracle.
    """
    instrs, temps, ret = [], set(), None
    for raw in text.splitlines():
        line = raw.split(";")[0].strip()
        if not line:
            continue
        m = _LINE.match(line)
        if not m:
            raise ISAError("cannot parse line: %r" % (raw.strip(),))
        if m.group(4) is not None:
            if ret is not None:
                raise ISAError("more than one ret")
            ret = _parse_operand(m.group(4), inputs, temps, w)
            continue
        if ret is not None:
            raise ISAError("instruction after ret")
        dst, op, rest = m.group(1), m.group(2), m.group(3)
        if dst in temps:
            raise ISAError("temp %s assigned twice" % dst)
        if op not in OPS:
            raise ISAError("unknown op %r" % op)
        args = [a for a in rest.split(",")]
        if op in UNOPS:
            if len(args) != 1:
                raise ISAError("%s takes 1 operand, got %d" % (op, len(args)))
            a = _parse_operand(args[0], inputs, temps, w)
            b = None
        else:
            if len(args) != 2:
                raise ISAError("%s takes 2 operands, got %d" % (op, len(args)))
            a = _parse_operand(args[0], inputs, temps, w)
            b = _parse_operand(args[1], inputs, temps, w)
            if op in SHIFTS:
                if b[0] != "imm":
                    raise ISAError(
                        "%s: shift count must be an immediate literal "
                        "(pinned ISA rule, see SPEC.md)" % op)
                if not (0 <= b[1] <= w - 1):
                    raise ISAError(
                        "%s: shift count %d outside [0,%d] (pinned ISA rule)"
                        % (op, b[1], w - 1))
        instrs.append((dst, op, a, b))
        temps.add(dst)
    if ret is None:
        raise ISAError("program has no ret")
    return instrs, ret


def evaluate(text, input_arrays, w):
    """Run a program over whole input arrays. Returns a uint64 array."""
    inputs = set(input_arrays)
    instrs, ret = parse(text, inputs, w)
    env = {k: v.astype(np.uint64) for k, v in input_arrays.items()}
    n = len(next(iter(env.values())))

    def val(o):
        kind, x = o
        if kind == "imm":
            return np.full(n, x, dtype=np.uint64)
        return env[x]

    for dst, op, a, b in instrs:
        env[dst] = apply_op(op, val(a), val(b) if b is not None else None, w)
    return val(ret)


def cost(text, inputs, w):
    """Return (n_instrs, depth, weighted). `ret` is free; it is not an instruction."""
    instrs, ret = parse(text, inputs, w)
    depth = {}
    for name in inputs:
        depth[name] = 0
    weighted = 0
    for dst, op, a, b in instrs:
        d = 0
        for o in (a, b):
            if o is not None and o[0] in ("in", "tmp"):
                d = max(d, depth.get(o[1], 0))
        depth[dst] = d + 1
        weighted += WEIGHT.get(op, DEFAULT_WEIGHT)
    out_depth = depth.get(ret[1], 0) if ret[0] in ("in", "tmp") else 0
    return len(instrs), out_depth, weighted
