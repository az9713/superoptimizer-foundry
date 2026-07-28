# Instruction set — PINNED. Do not improvise.

Every claim this project makes is relative to this document. If a rule here is
wrong, every downstream result is wrong, so the rules are fixed before any
search runs and are not adjusted afterwards to make results look better.

## Values

* All values are **w-bit unsigned integers**. Default `w = 8`.
* Every operation **wraps modulo 2^w**. There is no overflow trap.
* Signed operations (`sar`, `slt`) interpret the same bits as two's complement.

## Program form

Straight-line only. No branches, no loops, no memory.

```
t0 = sar x, 7      ; each line defines exactly one new temporary
t1 = xor x, t0
t2 = sub t1, t0
ret t2             ; exactly one ret, and it must be last
```

* Inputs are named `x` and (for two-input targets) `y`.
* Temporaries are `t0`, `t1`, … and may be assigned **once** each.
* A `;` starts a comment.
* `ret` is free — it does not count as an instruction.

## Operations

| Op | Arity | Meaning |
|---|---|---|
| `add a, b` | 2 | (a + b) mod 2^w |
| `sub a, b` | 2 | (a − b) mod 2^w |
| `mul a, b` | 2 | (a × b) mod 2^w |
| `and`/`or`/`xor a, b` | 2 | bitwise |
| `shl a, k` | 2 | shift left, **k must be a literal in [0, w−1]** |
| `shr a, k` | 2 | shift right, zero-filled, same restriction on k |
| `sar a, k` | 2 | shift right, sign-filled, same restriction on k |
| `slt a, b` | 2 | 1 if a < b **signed**, else 0 |
| `ult a, b` | 2 | 1 if a < b **unsigned**, else 0 |
| `eq a, b` | 2 | 1 if a == b, else 0 |
| `not a` | 1 | bitwise complement |
| `neg a` | 1 | (−a) mod 2^w |
| `mov a` | 1 | copy |

## The two rules that stop results being fake

**1. Shift counts must be literal constants in [0, w−1].**

Shifting by more than the word width is genuinely ambiguous on real hardware:
x86 wraps the count, ARM does not, and C calls it undefined. Rather than pick
one and hope, variable and out-of-range shifts are **removed from the language
entirely**. A sequence that would rely on them cannot be expressed, so it cannot
win by exploiting an accident of this evaluator.

Cost: a few real tricks need variable shifts and are unreachable here. That is
the stated price of the guarantee.

**2. Immediates are free, but only as the second operand, and only if they fit
in w bits.**

`add x, 200` is one instruction. This models a machine with a w-bit immediate
field, which at w = 8 and w = 16 is realistic — every constant fits.

This is the rule most likely to be challenged, so note what it does *not* allow:
at wider widths a large constant would need materialising first, and any result
promoted to w = 32 must be re-examined under that assumption. The results page
reports instruction counts under this model and says so.

## Cost

Three numbers are reported for every sequence, because instruction count alone
is a poor proxy for speed:

| Measure | Definition |
|---|---|
| `instructions` | number of lines, excluding `ret` |
| `depth` | longest chain of operations that must run in order |
| `weighted` | instructions, with `mul` counting 3 and everything else 1 |

A sequence that wins on one and loses on another is reported as a trade-off,
never silently scored by whichever measure flatters it.

## Verification

`python verify.py <target> --text "<program>"` checks a candidate against the
reference on **every possible input** — 256 at w=8 with one input, 65,536 at
w=16 with one input or w=8 with two. Not a sample. Exit code 0 means correct
everywhere; otherwise the output names an input where it goes wrong.

`python verify.py --list` lists targets. `--spec <target>` describes one.
