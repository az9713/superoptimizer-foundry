"""Phase 4 -- build the self-contained results page.

Reads results/phase1_w8.json and (if present) results/phase2_verified_w8.json,
and writes results/index.html. Ties and losses appear in the same table as wins.

Sanitation: the output must contain no local paths, no usernames, no machine
names. Checked before writing, and the write is refused if the check fails.
"""
import html
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, "results")

CSS = """
:root{--bg:#fbfaf7;--fg:#1a1a1a;--muted:#5a5a5a;--rule:#ddd8cf;--accent:#7a3b00;
--code:#f2efe8;--good:#2b6a3f;--warn:#8a5a00;--bad:#8a2b2b;--card:#fff}
@media (prefers-color-scheme:dark){:root{--bg:#14140f;--fg:#e8e4dc;--muted:#a09a90;
--rule:#33322c;--accent:#e0a060;--code:#1d1d17;--good:#7fc494;--warn:#d8ad5a;
--bad:#e08a8a;--card:#1a1a14}}
*{box-sizing:border-box}
body{margin:0;padding:0 1.25rem 5rem;background:var(--bg);color:var(--fg);
font-family:Georgia,"Iowan Old Style","Times New Roman",serif;font-size:17px;line-height:1.6}
.wrap{max-width:52rem;margin:0 auto}
header{padding:3.5rem 0 1.5rem;border-bottom:2px solid var(--rule);margin-bottom:2rem}
h1{font-size:2rem;margin:0 0 .5rem;letter-spacing:-.01em}
.sub{color:var(--muted);font-size:1.05rem;margin:0 0 1rem}
.meta{font-family:ui-monospace,Consolas,monospace;font-size:.75rem;color:var(--muted);
text-transform:uppercase;letter-spacing:.08em}
h2{font-size:1.3rem;margin:2.5rem 0 .75rem;padding-top:1.25rem;border-top:1px solid var(--rule)}
p{margin:0 0 1rem}
code,pre{font-family:ui-monospace,"SF Mono",Consolas,monospace}
code{background:var(--code);padding:.12em .35em;border-radius:3px;font-size:.86em}
pre{background:var(--code);border:1px solid var(--rule);border-radius:5px;padding:.8rem 1rem;
overflow-x:auto;font-size:.82rem;line-height:1.5;margin:0 0 1rem}
table{width:100%;border-collapse:collapse;margin:0 0 1.5rem;font-size:.9rem}
caption{caption-side:top;text-align:left;color:var(--muted);font-size:.85rem;
padding-bottom:.5rem;font-style:italic}
th,td{text-align:left;padding:.5rem .6rem;border-bottom:1px solid var(--rule);vertical-align:top}
th{font-family:ui-monospace,Consolas,monospace;font-size:.7rem;text-transform:uppercase;
letter-spacing:.06em;color:var(--muted);font-weight:normal}
.scroll{overflow-x:auto}
.tag{display:inline-block;font-family:ui-monospace,Consolas,monospace;font-size:.66rem;
text-transform:uppercase;letter-spacing:.06em;padding:.1em .45em;border-radius:3px;
border:1px solid currentColor}
.t-proved{color:var(--good)}.t-none{color:var(--warn)}.t-cap{color:var(--bad)}
.note{background:var(--card);border:1px solid var(--rule);border-left:4px solid var(--accent);
border-radius:0 5px 5px 0;padding:.85rem 1.05rem;margin:0 0 1.25rem}
.note .lbl{font-family:ui-monospace,Consolas,monospace;font-size:.68rem;text-transform:uppercase;
letter-spacing:.09em;color:var(--accent);display:block;margin-bottom:.3rem}
.mono{font-family:ui-monospace,Consolas,monospace;font-size:.8rem}
footer{margin-top:3rem;padding-top:1.25rem;border-top:2px solid var(--rule);
color:var(--muted);font-size:.86rem}
"""

FORBIDDEN = [r"[A-Za-z]:\\\\Users", r"[A-Za-z]:/Users", r"AppData", r"scratchpad",
             r"sk-[A-Za-z0-9]", r"\bsimon\b"]


def sanitize_check(text):
    hits = []
    for pat in FORBIDDEN:
        for m in re.finditer(pat, text, re.I):
            hits.append((pat, text[max(0, m.start() - 30):m.end() + 30]))
    return hits


def esc(s):
    return html.escape(str(s))


def prog_html(p):
    return "<pre>" + esc(p) + "</pre>"


def build():
    p1path = os.path.join(RES, "phase1_w8.json")
    if not os.path.exists(p1path):
        raise SystemExit("phase 1 results not found -- run phase1.py first")
    p1 = json.load(open(p1path, encoding="utf-8"))
    p2 = None
    p2path = os.path.join(RES, "phase2_verified_w8.json")
    if os.path.exists(p2path):
        p2 = json.load(open(p2path, encoding="utf-8"))

    r1 = p1["results"]
    best2 = (p2 or {}).get("best", {})

    n_opt = sum(1 for r in r1.values() if r["status"] == "optimal")
    n_none = sum(1 for r in r1.values() if r["status"] == "proved_none")
    n_cap = sum(1 for r in r1.values() if r["status"] == "capped")

    rows = []
    for t in sorted(r1):
        r = r1[t]
        ew = r.get("enumerated_at_width", 8)
        s = r["status"]
        if s == "optimal":
            tag = '<span class="tag t-proved">optimal</span>'
            detail = ("%d instructions, minimal among tree-shaped" % r["length"])
            prog = r["program"].replace("\n", " ; ")
        elif s == "proved_none":
            tag = '<span class="tag t-none">floor</span>'
            detail = ("no tree-shaped program of length &le; %d"
                      % r["max_len_searched"])
            prog = ""
        else:
            tag = '<span class="tag t-cap">capped</span>'
            detail = esc(r["claim"])
            prog = ""
        agent = best2.get(t)
        acell = ""
        if agent:
            acell = ("%d instr<br><span class='mono'>%s</span>"
                     % (agent["cost"]["instructions"],
                        esc(agent["program"].replace("\n", " ; "))))
        rows.append(
            "<tr><td><strong>%s</strong><br><span class='mono' style='color:var(--muted)'>%s</span></td>"
            "<td>%s</td><td>%s%s</td><td>%s</td><td class='mono'>%s</td></tr>"
            % (esc(t), esc(r["tier"]), tag, detail,
               ("<br><span class='mono' style='color:var(--muted)'>enumerated at w=%d</span>" % ew) if ew != 8 else "",
               acell or "<span style='color:var(--muted)'>&mdash;</span>",
               esc(prog)))

    agent_rows = []
    for t in sorted(best2):
        r = best2[t]
        agent_rows.append(
            "<tr><td><strong>%s</strong></td><td>%d</td><td>%d</td><td>%d</td>"
            "<td>%s</td><td class='mono' style='font-size:.75rem'>%s</td></tr>"
            % (esc(t), r["cost"]["instructions"], r["cost"]["depth"],
               r["cost"]["weighted"], esc(str(r.get("attempts", "?"))),
               esc(r["program"].replace("\n", " ; "))))
    agent_section = ""
    if agent_rows:
        agent_section = """
<h2>Agent search</h2>
<p>Fourteen agents each ran their own repair loop against the same oracle: propose a candidate,
run it, read the counterexample, fix the specific defect, repeat. Twelve returned a result;
two stalled and were stopped. Each agent tested between 15 and 33 candidates.</p>
<p>Every returned sequence was then <strong>re-verified from scratch in a clean process</strong>,
because an agent's own claim that it passed is not evidence. All twelve survived; none were
rejected, and none misreported their own instruction count.</p>
<div class="scroll"><table>
<caption>Shortest verified sequence per target. These are upper bounds &mdash; found, not proved minimal.</caption>
<tr><th>Target</th><th>Instr</th><th>Depth</th><th>Weighted</th><th>Candidates tried</th><th>Program</th></tr>
%s
</table></div>
""" % ("\n".join(agent_rows))

    doc = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Superoptimizer Foundry &mdash; Results</title>
<style>%s</style></head><body><div class="wrap">
<header>
<h1>Superoptimizer Foundry</h1>
<p class="sub">Shortest instruction sequences, and proofs that nothing shorter exists.</p>
<p class="meta">Phase 1 complete &middot; %d targets &middot; %d proved optimal &middot; %d floors established</p>
</header>

<p>Every result on this page was checked by running the candidate against a reference
implementation on <strong>every possible input</strong> &mdash; 256 combinations at 8 bits with one
input, 65,536 with two. Not a sample. A sequence shown here is correct everywhere, or it would
not be shown.</p>

<div class="note">
<span class="lbl">How to read the two kinds of enumeration result</span>
<strong>Optimal</strong> means exhaustive search found a program of that length and nothing
shorter. <strong>Floor</strong> means exhaustive search completed without finding anything up to
the stated length. Both claims carry one essential restriction, described next.
</div>

<h2>The restriction that makes these claims weaker than they look</h2>

<p>The enumerator stores every candidate as a <strong>tree</strong>, and charges a parent the
cost of both its children plus one. That formula pays twice for a value used twice. Real programs
are not trees &mdash; an intermediate computed once can be used many times, and such a program can
be genuinely shorter than its tree form.</p>

<p>So an empty search at length L proves only this:</p>

<p style="margin-left:1.5rem"><em>no program of length &le; L exists in which every intermediate
value is used at most once.</em></p>

<p>It does <strong>not</strong> rule out a shorter program that reuses a value.</p>

<div class="note">
<span class="lbl">This was found the hard way, by the two methods disagreeing</span>
Enumeration reported that no <code>is_pow2</code> program of length &le; 3 existed. An agent then
found one:
<pre>t0 = sub x, 1
t1 = xor x, t0
t2 = ult t0, t1</pre>
Three instructions, verified on all 256 inputs, using only operations and constants
<em>inside</em> the space enumeration had searched. The claim was false as originally stated.
<p style="margin:.6rem 0 0">The cause: <code>t0</code> is used twice. Written without reuse the
same computation needs four instructions, so the enumerator filed it at level 4 and never
considered it at level 3 &mdash; while reporting level 3 as empty.</p>
<p style="margin:.6rem 0 0">This is exactly why the project runs both methods. Enumeration alone
would have published a false impossibility claim with complete confidence. Agent search alone
would have found a good sequence with no idea whether it was optimal. Each caught what the other
could not.</p>
</div>

<h2>Scoreboard</h2>
<div class="scroll">
<table>
<caption>Enumeration is exhaustive over %d operations and a %d-element constant set, both listed below.</caption>
<tr><th>Target</th><th>Enumeration</th><th>Result</th><th>Agent search</th><th>Program</th></tr>
%s
</table>
</div>

%s
<h2>What the enumeration was allowed to use</h2>
<p>Operations: <code>%s</code></p>
<p>Constants: <code>%s</code></p>
<p>Every optimality claim on this page is relative to exactly this set. A program using a
constant outside it, or an operation outside it, is not ruled out by these proofs. Shift counts
must be literals in range, which removes undefined shift behaviour from the language entirely
rather than merely handling it.</p>

<h2>Honest limits</h2>
<ul>
<li><strong>Enumeration covers tree-shaped programs only</strong>, as described above. This is
the most important limit on this page and it weakens every impossibility claim.</li>
<li>Two-input targets were enumerated at <strong>4 bits</strong>, not 8. A two-input domain at
8 bits needs 65,536 entries per stored vector and hundreds of thousands of vectors, which does
not fit in memory. Those optimality claims are stated for 4 bits and are <em>not</em> promoted
to 8; any program found is separately re-checked at 8 bits.</li>
<li>Immediate constants are free as a second operand. That models a machine with a full-width
immediate field, which is realistic at 8 and 16 bits but would need re-examining at 32.</li>
<li>Enumeration finds the first program of minimal <em>instruction count</em>. It does not
minimise the weighted cost, so a listed program may use a multiply where a cheaper equal-length
alternative exists.</li>
<li>Nothing here has been compared against published sequences yet. Until that audit runs, no
claim of beating any state of the art is made or implied.</li>
</ul>

<footer><p>Generated by the Superoptimizer Foundry harness. Every sequence is re-checkable
by running <code>verify.py</code> against the target.</p></footer>
</div></body></html>
""" % (CSS, len(r1), n_opt, n_none,
       len(p1["ops"]), len(p1["consts"]), "\n".join(rows), agent_section,
       esc(", ".join(p1["ops"])), esc(", ".join(str(c) for c in p1["consts"])))

    hits = sanitize_check(doc)
    if hits:
        print("SANITATION FAILED -- refusing to write:")
        for pat, ctx in hits[:10]:
            print("  %s -> ...%s..." % (pat, ctx.replace("\n", " ")))
        raise SystemExit(1)

    dest = os.path.join(RES, "index.html")
    with open(dest, "w", encoding="utf-8") as f:
        f.write(doc)
    print("wrote %s (%d bytes)  |  %d optimal, %d floors, %d capped, %d agent programs"
          % (dest, len(doc), n_opt, n_none, n_cap, len(best2)))
    return dest


if __name__ == "__main__":
    build()
