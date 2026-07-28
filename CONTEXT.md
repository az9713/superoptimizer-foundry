# Superoptimizer Foundry — Project Context

**Purpose of this document.** This is a single, self-contained record of the whole
project: what it set out to do, how it was built, what it produced, what those
results actually mean, and what is still unresolved. Read this instead of
re-deriving the project from the code. For day-to-day "what do I do next," see
`HANDOFF.md`; for the pinned rules, see `SPEC.md`; for the run-it-yourself
commands, see `README.md`. This file exists so a fresh reader — human or agent —
does not have to reconstruct any of that from scratch.

Repository: `C:\Users\simon\Downloads\claude_credit\superopt` (local git repo,
**no remote**, branch `main`, HEAD at commit `0cb96fe` "Add HANDOFF.md resume
point", working tree clean). The absence of a remote is deliberate, not an
oversight — see Outstanding Issues.

---

## 1. Objective

**In one sentence:** find the shortest possible instruction sequence for small,
well-defined integer operations (like absolute value or "is this a power of
two"), and — separately — *prove* when no shorter sequence can exist.

A superoptimizer is different from an ordinary compiler optimizer. A compiler
optimizer applies known patterns and stops. A superoptimizer searches the space
of possible short programs directly, checking each candidate for correctness,
until it either finds something better or exhausts the search. The word
"super" refers to exhaustiveness, not cleverness.

The project pairs two search methods that fail in opposite, complementary
ways:

- **Exhaustive enumeration** (`bruteforce.py`, driven by `phase1.py`) tries
  every possible program up to a short length. When it finishes, it has
  established a fact, not a guess: either it found the shortest program, or it
  has proved that nothing that short exists. Think of this as a librarian who
  has genuinely read every book on a small shelf — slow, but whatever they say
  about that shelf is certain.
- **Language-model agents** (`phase2_workflow.js`, one agent per target)
  propose candidate programs far beyond the length where enumeration becomes
  computationally impossible, and repair each failure using the *specific*
  counterexample the checker hands back. Think of this as an explorer who can
  cover huge distances but can't prove a locked door has no key behind it —
  only that they personally didn't find one.

Enumeration proves things but can't reach far (the search space explodes
combinatorially with length). Agents reach far but prove nothing on their own.
Running both against the same referee means the project cannot come back
empty-handed: if agents never beat a known-good sequence, but enumeration has
already proved nothing shorter exists, then the known-good sequence has been
**proved optimal** — which is a stronger, more publishable result than merely
"we found something a bit better," and was true even before either search
started (see the pre-committed prediction in
`superoptimizer-foundry-plan.html` §8).

**The trust boundary that makes any of this credible:** nothing is taken on an
agent's word. A candidate program is correct only if it agrees with a
hand-written, deliberately-slow-and-obvious reference implementation
(`refs.py`) on **every possible input** — all 256 combinations at 8 bits with
one input, all 65,536 with two — never a sample. `oracle.py` is the only code
that gets to say "yes, this program is correct." Agents' own claims are
re-verified from scratch, in a clean process, by `harvest.py` before they count
for anything. This single rule — verify, never trust — is the spine of the
whole project and is referenced repeatedly below.

**What the project is explicitly *not* trying to do (yet):** it is not
claiming to have beaten any published/textbook sequence. That requires a
baseline audit (Phase 3) that has not been run — see Outstanding Issues.

---

## 2. Implementation

### 2.1 The pinned instruction set (`SPEC.md`)

Every claim the project makes is relative to this one document, and it is
fixed *before* any search runs — changing it afterward to make results look
better would invalidate everything, so the project treats it as frozen.

- Values are **w-bit unsigned integers** (default `w = 8`); every operation
  wraps modulo 2^w — there is no overflow trap.
- Programs are straight-line only: no branches, no loops, no memory. Each line
  assigns exactly one new temporary (`t0`, `t1`, …), and each temporary may be
  assigned once. Inputs are named `x` and, for two-input targets, `y`. Exactly
  one `ret` ends the program, and `ret` itself is free (not counted as an
  instruction).
- 15 operations: `add sub mul and or xor shl shr sar slt ult eq not neg mov`
  (12 binary, 3 unary — `bruteforce.py`'s own accounting calls this the
  "14 ops" it searches over, excluding `mov` because it can never shorten
  anything).
- **Rule 1 — shift counts must be literal constants in [0, w−1].** Shifting by
  more than the word width is genuinely ambiguous on real hardware — x86
  wraps the count, ARM does not, C calls it undefined — so rather than picking
  one behavior and hoping it doesn't matter, variable and out-of-range shifts
  are removed from the language entirely. A sequence that would need one
  simply cannot be expressed here, so it can't "win" by exploiting an
  evaluator quirk. The stated cost of this guarantee: a few real assembly
  tricks that rely on variable shifts are unreachable in this model.
- **Rule 2 — immediates (literal constants) are free, but only as the
  *second* operand, and only if they fit in w bits.** `add x, 200` costs one
  instruction. This models a machine with a w-bit immediate field, realistic
  at w=8 and w=16. This is the rule most likely to be challenged: at wider
  widths a large constant would need to be materialized first, so any result
  promoted to w=32 must be re-examined under that assumption. **Important
  caveat found during the project and not yet fixed — see Outstanding
  Issues §5.3: the actual code does not enforce the "second operand only"
  half of this rule for non-shift operations.**
- **Cost is reported as three separate numbers, never collapsed to one:**
  `instructions` (line count, excluding `ret`), `depth` (the longest chain of
  operations that must run strictly in order — i.e., how much of the sequence
  is unavoidably serial even on a chip that can run independent instructions
  in parallel), and `weighted` (instruction count where `mul` counts 3 and
  everything else counts 1, because multiply is the one operation that is
  genuinely slower on real hardware at these widths). A sequence that wins on
  one measure and loses on another is reported as a trade-off, never silently
  scored by whichever number flatters it.

### 2.2 The harness (`isa.py`, `refs.py`, `oracle.py`)

- **`isa.py`** — parser, vectorized evaluator (NumPy, so all 256 or 65,536
  inputs are evaluated in one shot rather than one at a time), and the cost
  model. `ISAError` is raised for anything malformed (unknown op, wrong
  arity, temp reused, shift count not a literal or out of range, etc.) —
  this is how a hallucinated instruction from an agent gets rejected before it
  ever reaches the oracle, rather than silently doing something undefined.
- **`refs.py`** — 29 reference implementations, one per target, each written
  in the most obviously-correct way possible (a bit-by-bit loop beats a clever
  trick here) precisely so a human reader can see it's right without having to
  think hard. This file is the trust root: everything downstream is only as
  correct as these functions are.
- **`oracle.py`** — exhaustive equivalence checking. `oracle.check(target,
  program_text, w)` runs a candidate against the matching reference on the
  *entire* input domain and returns a JSON-safe verdict: `ok=True` only if
  every single input matches; otherwise it names the first input where they
  disagree, what the candidate produced, and what was expected. There is no
  sampling anywhere in this file.

### 2.3 Phase 1 — exhaustive enumeration (`bruteforce.py`, driven by `phase1.py`)

Bottom-up search with **observational-equivalence pruning**: build the set of
every distinct output vector reachable by a program of length 0, then 1, then
2, and so on. If two different programs produce the exact same output on
every input, they're interchangeable everywhere, so only the cheapest one is
kept. This pruning is the only thing that makes the search finish at all —
without it the space of programs explodes far faster than the space of
distinct *behaviors*.

Two subtleties the project's own README calls out as costly to get right:

1. **Level accounting.** A program of length L ends in one final operation
   whose two operand subexpressions cost `i` and `j` instructions where
   `i + j + 1 == L`. Level L must be built from the cross product of level
   pairs summing to `L−1` — not from "combine the newest level with
   everything," which silently produces much longer programs mislabelled as
   short.
2. **Shift counts must resolve through a literal-position map, never through
   a value lookup.** A derived expression can happen to *equal* a constant
   without *being* one; if the enumerator looked such a value up by value, it
   could emit it as a register operand where the spec requires a literal.
   `bruteforce.py` keeps a separate `imm_pos` map specifically to avoid this.

`small_consts(w)` restricts the constant set to `range(w)` plus `{w, 2^w−1,
2^(w−1), (2^w−1) xor 1}` — at w=8 this is exactly the 12 values
`[0, 1, 2, 3, 4, 5, 6, 7, 8, 128, 254, 255]` (recorded in
`results/phase1_w8.json`). This is deliberately small so that deeper search can
finish; every impossibility claim is stated relative to this exact set and
says so.

**Two-input targets are enumerated at w=4, not w=8.** A two-input domain is
`(2^w)^2` entries; at w=8 that's 65,536 values *per stored vector*, and the
pool needs hundreds of thousands of vectors — tens of gigabytes, more than
fits in memory. So `min`, `max`, `umin`, `umax`, `avg_floor`, `avg_ceil`,
`sat_add_u` and `sat_sub_u` are enumerated at w=4 (domain 256, matching
one-input w=8), and the optimality claim is stated **for w=4 only** — it is
never silently promoted to w=8. Any program actually found is separately
re-checked against the oracle at w=8 (`phase1.py`, lines 56–60).

**What an empty result at length L actually proves — read this before quoting
any impossibility claim.** Each pool entry is stored as a **tree**:
`cost(parent) = cost(a) + cost(b) + 1`. That formula charges a parent twice
for a subexpression it uses twice. A real program is a **DAG** — a value
computed once can be reused by multiple later instructions for free — so a
DAG-shaped program can be strictly cheaper than its tree expansion. Therefore
an empty search at level L proves only:

> No program of length ≤ L exists **in which every intermediate value is used
> at most once**, over the stated op set and constant set.

It does **not** rule out a shorter program that reuses a value. This is not a
hypothetical caveat — it is exactly what happened with `is_pow2` (see §4.2),
and every claim string in `bruteforce.py`, `results/phase1_w8.json`, and
`results/index.html` now says "tree-shaped" for precisely this reason.

`HarnessBug` is raised — never silently swallowed — if the enumerator's own
program disagrees with the oracle, or claims a length that doesn't match the
oracle's count. The enumerator is never allowed to be its own final authority.

### 2.4 Phase 2 — agent search (`phase2_workflow.js`, harvested by `harvest.py`)

Fourteen agents were launched, one per (target, strategy) pair, each given:
the pinned spec, the target's description, the current known floor/best from
Phase 1, a strategy hint, and instructions to run the checker in a loop — try
a candidate, read the specific counterexample on failure, repair *that*
defect rather than throwing the sequence away and re-guessing, and keep going
until several consecutive attempts fail to improve. Each agent was required
to run **at least 15 candidates** before stopping and to report `found=false`
honestly if nothing passed, on the stated principle that "a truthful failure
is useful and a fabricated success poisons the whole project."

Twelve agents returned; two stalled at roughly 23 minutes of workflow-journal
silence and were stopped (not force-completed — their partial work was
harvested from the journal rather than treated as a result). Each returning
agent tested between 15 and 33 candidates (`results/phase2_claims.json`
records the exact counts per target).

**`harvest.py` is the trust boundary, verbatim from its own docstring: "An
agent's claim that its sequence passed is NEVER accepted."** Every returned
program is re-verified from scratch, in a clean process, against the same
oracle used everywhere else. It also cross-checks the agent's own claimed
instruction count against what the oracle actually measures
(`claim_matched_reality`). Results: **all 12 returned sequences survived
re-verification; 0 were rejected; none misreported its own instruction
count** (`results/phase2_verified_w8.json`).

### 2.5 Phase 4 — assembly (`assemble.py`)

Builds `results/index.html`, a single self-contained page combining the
Phase 1 floors/optima and the Phase 2 verified sequences into one scoreboard,
with the tree-vs-DAG caveat reproduced prominently. Before writing, it runs a
**sanitation gate**: regex checks for local Windows paths, `AppData`,
`scratchpad`, API-key-shaped strings, and the literal username, refusing to
write the file at all if any hit. This is a hedge against the project's own
scratch-directory conventions leaking into a page meant to be shareable.

### 2.6 Self-checks (`test_isa.py`, `test_oracle.py`)

`test_isa.py` checks **every operation** against an independent, plainly-written
pure-Python re-implementation across the **entire** input domain at both w=4
and w=8, confirms the parser rejects all 8 categories of malformed program
(bad shift count, variable shift count, hallucinated op, wrong arity,
undefined temp, oversized literal, missing `ret`, double-assigned temp), and
replays the hand-traced sequences from the planning document to make sure
they still hold. `test_oracle.py` checks the oracle against known-good
sequences for 8 targets, confirms a wrong program gets rejected with a
specific, correct counterexample, confirms a hallucinated instruction is
flagged as malformed rather than merely wrong, and confirms every one of the
29 references runs cleanly and stays inside its declared width. **Both must
print PASS before anything else in the project means anything** — this is
stated explicitly in the README and in both files' docstrings.

---

## 3. Results

### 3.1 Phase 1 — exhaustive enumeration (`results/phase1_w8.json`)

29 targets processed in ~370 seconds. **7 minimal among tree-shaped programs,
22 impossibility floors at length ≤ 3, 0 hit the pool cap.**

| Target | Status | Length | Program (as found) |
|---|---|---|---|
| `abs` | optimal | 3 (w=8) | `t0 = sar x, 6 / t1 = or 1, t0 / t2 = mul x, t1` |
| `clear_lowest` | optimal | 2 (w=8) | `t0 = add x, 255 / t1 = and x, t0` |
| `gray_encode` | optimal | 2 (w=8) | `t0 = shr x, 1 / t1 = xor x, t0` |
| `isolate_lowest` | optimal | 2 (w=8) | `t0 = sub 0, x / t1 = and x, t0` |
| `sat_sub_u` | optimal | 3 (**w=4**) | `t0 = sub x, y / t1 = ult y, x / t2 = mul t0, t1` |
| `sign` | optimal | 3 (w=8) | `t0 = slt 0, x / t1 = sar x, 7 / t2 = add t0, t1` |
| `swap_halves` | optimal | 3 (w=8) | `t0 = shl x, 4 / t1 = shr x, 4 / t2 = add t0, t1` |

The other 22 targets (`avg_ceil, avg_floor, clamp_to_15, clz, ctz, div3, div5,
exactly_one_of_low3, gray_decode, is_mult_of_5, is_pow2, max, min, mod3, mod5,
nibble_max, parity, popcount, reverse_bits, sat_add_u, umax, umin`) returned
`proved_none`: no tree-shaped program of length ≤ 3 computes them, over the
12-element constant set `[0,1,2,3,4,5,6,7,8,128,254,255]` (4-bit equivalents
for the two-input ones). **Every one of these floors was superseded by a
working Phase 2 sequence for the targets Phase 2 attempted** — a floor is a
"nothing found this short," not a ceiling on what's true.

Note the three flagged programs above (`abs`, `isolate_lowest`, `sign`) place
an immediate constant as the *first* operand (`or 1, t0`, `sub 0, x`,
`slt 0, x`) — this is a live SPEC.md violation baked into the harness's own
headline "optimal" results, discussed in §5.3.

### 3.2 Phase 2 — agent search, independently re-verified (`results/phase2_verified_w8.json`)

All 12 rows below survived a from-scratch re-check by `harvest.py`; none was
rejected. **These are upper bounds — found and verified, not proved
minimal**, except where noted.

| Target | Instr | Depth | Weighted | Candidates tried | Notes |
|---|---|---|---|---|---|
| `is_mult_of_5` | 2 | 2 | 4 | 33 | Proved unique minimal 2-instr program (agent's own exhaustive check) |
| `gray_encode` | 2 | 2 | 2 | 27 | Matches Phase 1's tree-shaped floor of 2 |
| `is_pow2` | 3 | 3 | 3 | 27 | The headline finding — see §4.2 |
| `exactly_one_of_low3` | 3 | 3 | 5 | 20 | Agent claims proved floor of 3 (own search) |
| `clamp_to_15` | 4 | 4 | 4 | 21 | Equal-length depth/weighted trade-off also found |
| `mod3` | 5 | 4 | 7 | 26 | |
| `mod5` | 5 | 4 | 7 | 17 | |
| `gray_decode` | 6 | 6 | 6 | 27 | Agent ran a z3-based lower-bound search — see §5.4 |
| `div3` | 7 | 6 | 11 | 17 | Floor proved only ≥ 4 by the agent's own account |
| `div5` | 9 | 6 | 13 | 15 | |
| `clz` | 12 | 7 | 14 | 18 | Target is not textbook clz — see below |
| `ctz` | 12 | 10 | 14 | 18 | |

**A finding worth preserving on its own: `clz` is not what its name suggests.**
The agent discovered that `refs.py`'s `r_clz` (line 95) loops over bit
positions low-to-high and *overwrites* its running answer on every set bit —
so the *last* match, i.e. the **lowest** set bit, wins, not the highest. The
pinned reference therefore actually computes `7 − ctz(x)` (with 8 for x=0),
not textbook count-leading-zeros. The agent confirmed this against the oracle
itself (`reference(3)=7`, true clz would be 6; `reference(255)=7`, true clz
would be 0) and solved for the function that is actually pinned, not the one
the name implies. This is a pre-existing property of `refs.py` as written, not
a bug introduced during Phase 2 — but it means anyone reading "clz" in this
project's results should mentally substitute "clz as this specific reference
happens to define it," not the textbook operation.

Every Phase 2 program's derivation (why it works, what each failed candidate's
counterexample revealed, what was tried and rejected) is preserved verbatim
in `results/phase2_verified_w8.json` and `results/phase2_claims.json` — this
context doc summarizes the headline numbers only; the reasoning traces are
long (each target's notes run several paragraphs) and are the primary record
of *how* each answer was found, not just what it is.

### 3.3 Assembled output

`results/index.html` was built and passed the sanitation gate. It presents
both phases together, states the tree-vs-DAG restriction prominently, and
says explicitly that **no claim of beating any published sequence is made**.

---

## 4. Interpretation

### 4.1 What "optimal" and "floor" are allowed to mean here

Every number in §3 is relative to a stated, narrow set of assumptions: a
12-constant set at w=8 (4-bit equivalents for two-input targets), the pinned
15-operation ISA, and — critically — **tree-shaped programs only** for
anything enumeration produced. Two claims that sound absolute ("optimal," "no
program exists") are both conditional on that scope, and the project's own
documentation is careful to say so every time rather than let the qualifier
quietly drop out in a summary.

### 4.2 The most important thing that happened in this project

Phase 1 enumeration reported that **no `is_pow2` program of length ≤ 3
existed.** A Phase 2 agent then found one:

```
t0 = sub x, 1
t1 = xor x, t0
t2 = ult t0, t1
```

Three instructions, verified correct on all 256 inputs, using only operations
and constants **inside** the space enumeration had already searched. The
impossibility claim was **false as originally stated**.

The cause is exactly the tree/DAG distinction from §2.3: `t0` is used twice
in this program (once directly, once inside `t1`'s xor). Written without
reuse, the same computation needs four instructions, so the enumerator filed
it at level 4 and never considered it at level 3 — while simultaneously
reporting level 3 as empty. The bug is not a coding mistake; it's a structural
limitation of bottom-up observational-equivalence enumeration over trees, and
it was completely invisible from inside that method alone.

**This is the whole argument for running both methods, made concrete rather
than theoretical.** Enumeration alone would have published a false
impossibility claim with total, unearned confidence. Agent search alone would
have found a good sequence with no way to know whether it was optimal. Each
method caught exactly the failure mode the other could not see. Every
"proved_none" / "floor" claim in the project has since been re-labeled
"tree-shaped only" specifically because of this one discovery — it is not a
footnote, it is the reason the impossibility claims are qualified at all.

### 4.3 Cost is reported honestly, on purpose

The project treats "instructions, depth, weighted" as three separate,
un-collapsible numbers rather than a single score, and several results in §3
are reported as genuine trade-offs rather than a single winner (e.g.
`clamp_to_15`'s 4-instruction depth-4/weighted-4 program versus its
4-instruction depth-3/weighted-6 alternative; `clz`'s 12-instruction
weighted-14 program versus a 13-instruction weighted-13 mul-free one). This
is a stated pre-commitment (`superoptimizer-foundry-plan.html` §8): *"if
nothing beats the baselines, do not loosen the cost model until something
does"* — making constants free or dropping the multiply penalty would
manufacture wins out of nothing, and the plan calls this out by name as "the
move that will feel reasonable at 3am on day two."

### 4.4 What has *not* been claimed

Nothing here has been compared against a real, published/textbook baseline
sequence. That is Phase 3 in the original plan and it never ran. So while
Phase 1 has proved several sequences optimal *relative to this project's own
model*, no sentence in this project currently reads "we beat GCC" or "we beat
Hacker's Delight" — and the plan is explicit that such a sentence, if it ever
appears, is the single highest-risk claim the project could make (see §5.2
and the "sandbagged baseline" risk in `superoptimizer-foundry-plan.html` §4).

---

## 5. Outstanding issues

These are listed in roughly the order they matter, not the order they were
found.

### 5.1 Enumeration cannot see DAGs — the substantive open problem

Every impossibility ("proved_none") claim in `results/phase1_w8.json` is
weaker than it sounds, for the structural reason in §2.3/§4.2: bottom-up
observational-equivalence enumeration over vectors has no way to represent a
value being reused, so it can only ever prove things about tree-shaped
programs. `is_pow2` at length 3 is proof this isn't hypothetical. Rebuilding
enumeration to handle DAGs (shared intermediates) is real, un-started work —
not a parameter tweak — because the entire pruning strategy (`Pool`,
observational equivalence keyed on output vectors) is built around the
assumption that costs simply add. Until this is done, no "nothing shorter
exists" claim from this project should be treated as unqualified. This is
flagged in `HANDOFF.md` as the first of two open decisions, and it is the
user's call whether/when to take it on.

### 5.2 The baseline audit (Phase 3) has never run

Nothing in this project has been compared against retrieved, quoted published
sequences. `results/index.html` says this explicitly. The plan
(`superoptimizer-foundry-plan.html` §4, "Risk 3 — a sandbagged baseline")
calls this the most damaging realistic failure mode: if a "beats the
published sequence" claim were made from a model's own memory of what the
textbook says, and that memory is one instruction worse than the real thing,
the claim would be false. The plan's own stated defense is three-layered —
retrieve real published text with citations, let enumeration independently
bound any claim, spend a rationed Opus budget auditing "we won" claims — and
notes a real limitation of the third layer: one model auditing another isn't
fully independent, since both can share the same wrong memory and agree with
each other while being wrong together. **This makes layer one (retrieval,
not recall) load-bearing, and it hasn't been done at all yet.**

### 5.3 A pinned SPEC rule is not actually enforced by the code — and the harness's own results violate it

**This is new since `HANDOFF.md` was written and is not mentioned there; it
surfaces only in the Phase 2 agents' verbose notes and in a direct check of
`results/phase1_w8.json` performed while writing this document.**

SPEC.md Rule 2 states immediates are legal *only as the second operand*. But
`isa.py`'s `_parse_operand` (and by extension `bruteforce.py`'s pair
generation, which crosses pool entries without regard to which side of a
binary op they land on) enforces no such restriction for non-shift
operations — only shift counts are checked for being literal (`isa.py`
`parse()`, the `SHIFTS` branch). A program like `sub 100, x` parses and
evaluates without complaint.

Concretely, **three of the seven programs Phase 1 reports as "optimal" put an
immediate first**, in direct violation of the pinned spec:

- `abs`: `t1 = or 1, t0` (should be `or t0, 1`)
- `isolate_lowest`: `t0 = sub 0, x` (should be `sub x, 0`, though note that's
  a different — wrong — computation; the honest fix is a different program)
- `sign`: `t0 = slt 0, x` (comparison direction also flips if reordered
  naively — `slt 0, x` and `slt x, 0` are not the same predicate)

Several Phase 2 agents independently noticed this gap in their own work (their
notes for `mod3`, `exactly_one_of_low3`, `is_mult_of_5`, and `clz` all flag
it explicitly) and deliberately re-ran their own searches under a
"no-immediate-first" restriction so their *reported* winners are
spec-compliant even though the tools would have let them cheat. **Phase 1's
own enumerator was never given the same restriction**, so three of its seven
"optimal" tree-shaped results are not actually legal programs under the
spec they're supposed to be certifying against. This needs either (a) a fix
to `isa.py`'s parser to reject immediate-first operands outright, or (b) a
re-run of the three affected Phase 1 searches under that restriction, or (c)
an explicit, documented acknowledgment that the current results allow it.
None of these has been decided.

### 5.4 An unverified z3 claim inside `gray_decode`'s Phase 2 notes

`HANDOFF.md`'s session-transient scratch section states plainly: *"Agents also
wrote many search tools into the session scratch dir (a STOKE-style random
search, a z3 attempt — **z3 is not installed**)."*

But the `gray_decode` agent's notes in `results/phase2_verified_w8.json`
describe a detailed CEGIS (counterexample-guided inductive synthesis)
lower-bound search built with z3 — an UNSAT result at length 4 in 359 seconds,
an UNSAT result at length 5 restricted to bitwise/shift ops in 307 seconds, an
inconclusive (timed-out) attempt at length 5 over the full ISA, plus a
sanity-check run that positively found a length-6 program matching a known
solution — all with specific, plausible-sounding timings.

These two statements are hard to reconcile at face value. Checked directly
while writing this document: **z3 (version 5.0.0) imports successfully in the
current environment** (`python -c "import z3"` succeeds). So either z3 became
available after `HANDOFF.md` was written, or it was available in whatever
sandbox that particular agent ran in even though a *different* agent's z3
attempt in the same phase reportedly failed for lack of it, or the detailed
UNSAT timings in the agent's notes are prose that was never actually run and
should not be trusted at face value. **Nothing about this affects the
`gray_decode` *program* itself** — that 6-instruction sequence was
independently re-verified correct by `harvest.py`, which is the only thing
the trust boundary actually checks. What's unverified is the *surrounding
impossibility narrative* (the claimed "4 instructions is provably impossible,
5 is impossible for bitwise-only programs" lower bounds), because
`harvest.py` re-checks a submitted program's correctness, never the prose
reasoning an agent attaches to it. If those lower bounds matter to a future
claim, they should be independently reproduced now that z3 is confirmed
available, rather than cited on the strength of an agent's own unverified
account.

### 5.5 Two Phase 2 agents stalled and were stopped, not re-run

Of 14 launched agents, 2 stalled at roughly 23 minutes of workflow-journal
silence and were stopped; their partial work was harvested from the journal
rather than treated as a completed result. `HANDOFF.md` records the resume
command: `Workflow({scriptPath: 'phase2_workflow.js', resumeFromRunId:
'wf_34ba7243-f52'})` — the 12 already-finished agents will return cached
results, so only the 2 dead ones would actually re-run. This has not been
done. It is unclear from the current records which 2 of the (implicitly) 14
target/strategy pairs these were, since only 12 appear in
`results/phase2_claims.json` and `results/phase2_verified_w8.json` — a future
session picking this up should identify the missing 2 before deciding whether
they're worth re-running.

### 5.6 No git remote — by design, not an oversight

The repository has no configured remote. `HANDOFF.md` is explicit that this
is deliberate: the plan's Phase 4 is meant to end at a staged, unpushed
commit, because "we beat the published sequence" is an outward-facing claim
that's hard to walk back once shared, and no such claim can honestly be made
yet (§5.2). Do not add a remote or push without the user explicitly deciding
to — and the usual handoff hygiene check ("does the remote hash match
local") does not apply here and should not be treated as a missed step.

### 5.7 The free-immediate cost rule's defensibility is unresolved

SPEC.md Rule 2 (immediates free as a second operand, within w bits) is
flagged in the spec itself as "the rule most likely to be challenged." It's
realistic at w=8 and w=16 but would need re-examination at w=32, where a
large constant would need to be materialized in a separate instruction on
real hardware. No decision has been made about whether, or how, this matters
for whatever claim is eventually published. `HANDOFF.md` lists this as a
smaller open item alongside the two headline decisions in §5.1–§5.2.

### 5.8 Standing rules that still apply to anyone picking this up

- **The oracle is the only authority.** Anything an agent returns — including
  every number in this document's tables — is only true because
  `harvest.py`/`oracle.py` re-checked it from scratch. Never accept an agent's
  self-report as a result.
- **Never loosen the cost model to manufacture a win** (§4.3). This is
  pre-committed against explicitly in the plan.
- **Never delete any file** — a standing user rule, called out in
  `HANDOFF.md` specifically regarding `az_chain2.py`, a broken one-line
  leftover an agent wrote into the project directory that is not part of the
  project and must nonetheless be left in place.
- **Windows-specific traps** (from `superoptimizer-foundry-plan.html` §12 and
  `HANDOFF.md`): run Python from script files, not `python -c` with an inline
  Windows path (a backslash-U sequence is read as a unicode escape and throws
  a syntax error); set `PYTHONIOENCODING=utf-8` before printing non-ASCII
  output; PowerShell has no heredoc, so commit messages need `git commit -F
  <file>`; process startup under Git Bash is roughly 100× slower than on
  Linux, so verification must happen inside long-lived Python processes, never
  one process per candidate.

---

## 6. File map

| File | Role |
|---|---|
| `SPEC.md` | The pinned instruction set. Every claim in this document is relative to it. |
| `README.md` | Quick-start commands and the project's own list of hard-won gotchas. |
| `HANDOFF.md` | Live "what to do next" resume pointer — read this alongside this file, not instead of it. |
| `isa.py` | Parser, vectorized evaluator, cost model. |
| `refs.py` | 29 reference implementations — the trust root for correctness. |
| `oracle.py` | Exhaustive equivalence checking against the whole input domain. |
| `bruteforce.py` | Phase 1 enumerator with observational-equivalence pruning; contains the tree-vs-DAG limitation discussed at length above. |
| `phase1.py` | Phase 1 driver; writes `results/phase1_w8.json`. |
| `phase2_workflow.js` | Phase 2 agent-search workflow definition (the prompt each agent receives). |
| `harvest.py` | Re-verifies every agent claim from scratch; writes `results/phase2_verified_w8.json`. |
| `assemble.py` | Builds `results/index.html`, with the sanitation gate that can refuse to write. |
| `verify.py` | The agent-facing / human-facing CLI for checking one candidate program. |
| `test_isa.py`, `test_oracle.py` | Self-checks. If either fails, nothing else in this document means anything. |
| `results/phase1_w8.json` | Full Phase 1 output: all 29 targets, status, program, cost, claim string. |
| `results/phase2_claims.json` | Raw agent claims before harvesting (12 entries). |
| `results/phase2_verified_w8.json` | Post-harvest verified results, all 12 survived, 0 rejected — includes full per-target derivation notes. |
| `results/index.html` | The assembled, sanitation-checked public results page. |
| `superoptimizer-foundry-plan.html` | The original plan: the objective, the three ways to fake a result (§4), the honest-cost-measurement rationale (§5), the pre-committed prediction (§8), budget/model routing (§9), the autonomy analysis (§10), the parallel-agent-fleet analysis (§11), and machine-specific traps (§12). |
