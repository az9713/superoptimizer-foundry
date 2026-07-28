export const meta = {
  name: 'superopt-phase2',
  description: 'Search for shorter instruction sequences; every candidate verified exhaustively by a local oracle',
  phases: [
    { title: 'Search', detail: 'one agent per target x strategy, each running its own verify loop' },
    { title: 'Harvest', detail: 're-verify every returned sequence from scratch' },
  ],
}

// args can arrive as a JSON STRING rather than an object. Known failure mode --
// it is problem #1 in the previous project's notes, where it killed a run
// silently. Handle both shapes and fail loudly if the result is unusable.
const A = typeof args === 'string' ? JSON.parse(args) : args
const DIR = A.dir
const WORK = A.work               // [{target, tag, desc, floor, best, hint}]
if (!Array.isArray(WORK)) throw new Error('args.work is not an array: ' + typeof WORK)

const RESULT_SCHEMA = {
  type: 'object',
  additionalProperties: false,
  required: ['target', 'found', 'attempts'],
  properties: {
    target: { type: 'string' },
    found: { type: 'boolean', description: 'true only if verify.py printed PASS' },
    program: { type: 'string', description: 'the winning program text, newline separated' },
    instructions: { type: 'integer' },
    attempts: { type: 'integer', description: 'how many candidates you actually ran through verify.py' },
    notes: { type: 'string', description: 'what worked, what the counterexamples taught you' },
  },
}

function prompt(w) {
  return `You are searching for the SHORTEST correct instruction sequence for one target.

WORKING DIRECTORY: ${DIR}
Run every command from there.

STEP 1 — read the rules. \`cat SPEC.md\`. The instruction set is PINNED. Do not
invent instructions; anything not in SPEC.md is rejected as malformed.

STEP 2 — read the target spec:
  python verify.py --spec ${w.target}

TARGET      : ${w.target}
DESCRIPTION : ${w.desc}
WIDTH       : 8 bits
${w.floor}
${w.best}

STEP 3 — search. This is the important part and it is a LOOP, not one guess.
Check a candidate like this (use \\n between instructions, all on one line):

  python verify.py ${w.target} --text "t0 = sar x, 7\\nt1 = xor x, t0\\nt2 = sub t1, t0\\nret t2"

The checker is exhaustive: it tries EVERY possible input, so PASS means proved
correct, not probably correct. On failure it prints a specific input where your
sequence goes wrong, like:

  FAIL  abs w=8  126 of 256 inputs disagree
        first divergence at x=0x82   got 0x82   expected 0x7e

USE THAT COUNTEREXAMPLE. Work out by hand what your sequence does on that exact
input, compare with what was expected, and fix the specific defect. Do not throw
the sequence away and guess again — repair it. This loop is the whole method.

STRATEGY FOR THIS AGENT: ${w.hint}

Run AT LEAST 15 candidates through verify.py before you stop. Try genuinely
different shapes, not variations on one idea. If you find a correct sequence,
keep going and try to find a shorter one — stop only when you have failed to
improve several times in a row.

STEP 4 — report. Return the SHORTEST sequence that actually printed PASS. If
nothing passed, say so honestly with found=false; a truthful failure is useful
and a fabricated success poisons the whole project. Never report a program you
did not personally see PASS.`
}

phase('Search')
const found = await pipeline(
  WORK,
  (w) => agent(prompt(w), {
    label: `search:${w.target}:${w.tag}`,
    phase: 'Search',
    schema: RESULT_SCHEMA,
    agentType: 'general-purpose',
  }),
)

const claims = found.filter(Boolean).filter((r) => r.found && r.program)
log(`${claims.length} claimed passes from ${WORK.length} agents`)
return { claims, all: found.filter(Boolean) }
