# HANDOFF — resume point for the Superoptimizer Foundry

**Read this first each new session, then `README.md` for how the harness works
and `SPEC.md` for the pinned instruction set.** This file is the live "what to
do next". Don't re-derive what's in those — open them.

Date of this handoff: **2026-07-28**.

## Current state

Commit **`159fa07`** on `master`, 20 files, working tree clean.

**There is deliberately NO git remote.** The plan's Phase 4 ends at a staged,
unpushed commit because publishing a "we beat the published sequence" claim is
outward-facing and hard to reverse. Do not add a remote or push without the
user explicitly deciding to. The usual handoff step of verifying the remote
hash matches local does not apply here and is not an oversight.

Phases 0, 1 and 2 are complete:

- **Phase 0 (harness).** Evaluator, exhaustive oracle, enumerator, 29 reference
  implementations, two self-check suites. `test_isa.py` verifies every operation
  against an independent pure-Python definition across the whole input domain at
  w=4 and w=8, and confirms the parser rejects all 8 malformed-program cases.
  `test_oracle.py` checks known-good sequences and all 29 references. Both PASS.
- **Phase 1 (enumeration).** 29 targets in 370 s: **7 minimal among tree-shaped
  programs, 22 impossibility floors at length 3, 0 capped.** Results in
  `results/phase1_w8.json`.
- **Phase 2 (agent search).** 14 agents launched, **12 returned**, 2 stalled at
  ~23 min of journal silence and were stopped; their work was harvested from the
  workflow journal rather than re-run. Each agent tested 15–33 candidates.
  **All 12 sequences survived independent re-verification in a clean process;
  0 rejected; none misreported its own instruction count.** Results in
  `results/phase2_verified_w8.json`.
- **Phase 4 (assembly).** `results/index.html` built and sanitation-checked.

## The finding that constrains everything downstream

Enumeration claimed no `is_pow2` program of length ≤ 3 existed. An agent found
one — `sub x,1` / `xor x,t0` / `ult t0,t1` — correct on all 256 inputs, using
only operations and constants **inside the searched space**. The claim was false.

Cause: pool entries in `bruteforce.py` are **trees**, so a parent is charged
`cost(a) + cost(b) + 1`, which pays twice for a reused intermediate. `t0` is
used twice; the DAG costs 3 but its tree form costs 4, so it was filed at level
4 and never considered at level 3.

Every impossibility claim is therefore now stated as covering **tree-shaped
programs only** (no reused intermediates). This is corrected in `bruteforce.py`
claim strings, `results/index.html`, and `README.md`. `_contradiction.py`
reproduces the whole thing in one run.

## Next task

Two open decisions, both the user's, and neither started:

1. **Rebuild enumeration to handle DAGs (reused intermediates).** This is the
   substantive one. The current floors are weaker than the project's premise
   wants, and this is real work, not a tweak — bottom-up observational-
   equivalence enumeration over vectors cannot represent sharing, so it needs a
   different formulation. Until then, no "nothing shorter exists" claim is
   unqualified.
2. **Run the baseline audit** (Phase 3, never started). Nothing here may be
   described as beating any published sequence until published sequences have
   been retrieved as quoted documents and compared. `results/index.html` states
   this explicitly. Note the trap recorded in the plan: one model auditing
   another is not independent — both can share the same wrong memory of what
   the textbook says, so baselines must come from retrieved text, not recall.

Smaller, if either of the above is chosen:

- Re-run the 2 stalled agents via `Workflow({scriptPath: 'phase2_workflow.js',
  resumeFromRunId: 'wf_34ba7243-f52'})` — the 12 finished agents return cached
  results, only the dead ones re-run.
- Decide whether the free-immediate cost rule (`SPEC.md`) is defensible for
  whatever claim is eventually made.

If the user asks for something else, that takes precedence.

## Where to read things

- `README.md` — what the project is, how to run it, the four hard-won gotchas.
- `SPEC.md` — the **pinned** instruction set. Every claim is relative to it.
- `../superoptimizer-foundry-plan.html` — the full plan: phases, the three ways
  to fake a result, the autonomy analysis (Section 10), and the analysis of
  which phases benefit from parallel agent fleets (Section 11).
- `results/index.html` — the results page, including the tree-vs-DAG section.

## Session-transient scratch (regenerate; the durable record is committed)

Gitignored via `_*.py` / `az_chain*.py`, present on disk, **not** committed:

- `_bf_smoke.py` — enumerator smoke test: rediscovers known sequences and
  proves impossibility below their known length. Useful after any
  `bruteforce.py` change.
- `_contradiction.py` — reproduces the tree-vs-DAG finding end to end.
- `_check_broken.py` — establishes the true failure count (126, not 128) for the
  deliberately broken `abs` variant.
- `_scrub.py` — strips local paths from result JSON before commit. **Its bug is
  instructive**: inside JSON a Windows separator is a *doubled* backslash, so a
  `[\\/]` separator class silently matches nothing and the scrubber reports
  "scrubbed" while leaving every path in place. It uses `[\\/]+` now.
- `az_chain2.py` — a broken one-line leftover written by an agent into the
  project directory. Not mine, not committed, left in place (never delete).

Agents also wrote many search tools into the session scratch dir (a STOKE-style
random search, a z3 attempt — z3 is not installed). Those are gone after clear
and were exploratory only; the durable record is the verified sequences in
`results/`.

## How to work (essentials)

- **The oracle is the authority, never an agent's word.** Anything an agent
  returns is re-verified from scratch by `harvest.py` before it counts. Keep
  that boundary.
- **Never loosen the cost model to manufacture a win.** Making constants free or
  dropping the multiply penalty would invent results out of nothing. This is
  pre-committed against in the plan.
- **Never delete any file** (standing user rule).
- Windows: run Python from script files, not `python -c` with a Windows path
  (`\U` is a unicode-escape error); set `PYTHONIOENCODING=utf-8`. PowerShell has
  **no heredoc** — use `git commit -F <file>`.
- Long runs go in background tasks; intervene at ~30 min of journal silence, not
  on flat progress counters.
