# AI log – Raphael (BWL 1) – module matching

One entry per step with AI. Keep it short, but never skip it: Sections 2–8 and
the Declaration of aids of the report are written from this log.
Claude (chat) writes the facts and drafts "Checked how" and "Learned", marked
[DRAFT]. I check every draft against what I actually did, rewrite it in my own
words and then remove the [DRAFT] mark.

Entry template:

## YYYY-MM-DD · FR-x · Tool (model/version) · Mode (chat / inline edit / agent)
**Goal:** What should happen?
**Prompt:** (excerpt or full)
**Result:** What came back?
**Checked how:** Plan read? Diff read? Tests run?
**Correction:** What was wrong, what did I change, and why?
**Diff / error message:** (excerpt)
**Learned:**
**For report:** Section(s) this entry can be used in

---

## 2026-11-21 · Setup · Claude Opus 5.5 (chat on claude.ai) · Chat
**Goal:** Set up the working environment for my module.
**Result:** Branch bwl1-matching; virtual environment with pytest 9.2.0 and
pytest-cov 7.1.0. Claude created the scaffold: .gitignore, pytest.ini,
domain/types.py (draft from work plan 5.1), domain/matching.py (interface from
5.2 only, no logic), this log file.
**Checked how:** Opened the generated files in the Explorer. Compared
domain/types.py with Section 5.1 of the work plan (Track, Format, Profile and
Slot match). Checked in matching.py that find_partners is still empty
(NotImplementedError); I will build the logic myself. Used git status to make
sure .venv is not uploaded.
**Learned:** A new branch exists only locally and appears on GitHub only after
git push. The virtual environment (.venv) has to be activated in every new
terminal with "source .venv/bin/activate", and VS Code has to select it as the
interpreter, otherwise it shows "Invalid Python interpreter".
**For report:** 4.1 (tools and set-up), A (declaration of aids)

## 2026-11-21 · FR-6 · Claude Opus 5.5 (chat on claude.ai) · Chat
**Goal:** Write the first test before the code (test first), test M-1 from
work plan 5.2: the searching student is never in the result.
**Prompt:** Asked Claude to guide me through writing the tests for my module
step by step.
**Result:** Claude gave me tests/test_matching.py with helper functions
(profile, slot, ids, a fixed NOW) and test M-1. I created the file in VS Code
and ran it.
**Checked how:** Compared the expected value of M-1 (empty result) with
FR-6 ("never the searching student"). Ran python -m pytest: 1 failed with
NotImplementedError, as expected, because find_partners is not built yet.
**Correction:** None.
**Diff / error message:**
    FAILED tests/test_matching.py::test_m1_searcher_is_never_in_result
    - NotImplementedError: noch nicht gebaut
    1 failed in 0.05s
**Learned:** A test written before the code has to fail first. Only a
test that goes from red to green proves that it really checks something. The
expected value is taken from the requirement, not from what the code returns.
**For report:** 5 (test first, own part in the tests), 8

## 2026-11-21 · FR-5, FR-6 · Claude Opus 5.5 (chat on claude.ai) · Chat
**Goal:** Add tests M-2 and M-3 from work plan 5.2 before building the code.
**Prompt:** Asked Claude to give me the complete test code instead of writing
it myself.
**Result:** Claude wrote test_m2_only_students_with_free_future_slot (FR-6:
booked slot and past slot do not count) and
test_m3_only_students_matching_track_format_language (FR-5: search for Law
gives no result, search for Consulting gives exactly student 2).
**Checked how:** Before running, compared every assert with the FR:
M-2 expects an empty result because neither B (only a booked slot) nor C (only
a past slot) has a free future slot (FR-6). M-3 expects no result for Law and
exactly B for Consulting, because B's track, format and language only match
the Consulting search (FR-5). Ran python -m pytest: 3 failed, all with
NotImplementedError, as expected.
**Correction:** None to the tests. My first paste was not saved; Claude saw in
the file that only M-1 was there.
**Diff / error message:**
    FAILED tests/test_matching.py::test_m1_searcher_is_never_in_result
    FAILED tests/test_matching.py::test_m2_only_students_with_free_future_slot
    FAILED tests/test_matching.py::test_m3_only_students_matching_track_format_language
    3 failed in 0.04s
**Learned:** My own part in the tests is checking that every expected
value comes from a requirement, not writing the code. The tester (Claude chat)
and the builder (Claude Code) are different tools, so the code cannot simply
pass tests written for it. A dot on the editor tab means the file is not saved.
**For report:** 5 (own part in the tests: checking expected values), 8

## 2026-11-21 · FR-5, FR-6, FR-29 · Claude Opus 5.5 (chat on claude.ai) · Chat
**Goal:** Cover everything FR-5, FR-6 and FR-29 require before the code is
built, not only M-1 to M-3.
**Prompt:** Asked Claude for the complete additional tests.
**Result:** Claude wrote 11 more tests (M-4 to M-14): slot starting exactly
now, free slots per match, sorting, suspended students (FR-29), format and
language mismatch, several values per profile, and the optional filters
(major, semester, GPA, internship tier). Claude checked them against a
throwaway reference implementation outside the repo: all 14 pass, so the tests
do not contradict each other.
**Checked how:** Went through a table of all 14 tests and compared each
expected result with FR-5, FR-6 and FR-29. Found that the FRs leave four
questions open and decided them myself: (1) a slot starting exactly now is not
"future"; (2) results are sorted by earliest free slot; (3) the semester filter
means "this semester or higher"; (4) the GPA filter means "this category or
better". Ran python -m pytest: 14 failed with NotImplementedError, as expected.
**Correction:** Claude's first version assumed "exactly semester X" and
"exactly this GPA category". I changed both to "or higher / or better";
Claude rewrote M-12 and M-13 and added my four decisions to the docstring of
find_partners, so the agent builds against them.
**Open point (group):** FR-5 says each result shows the reliability score, but
the interface Match (work plan 5.2) has no score; the score is computed in
ratings_blacklist (BWL 3). Clarify with CS 1 and BWL 3. The four decisions
above also need group confirmation and a clearer FR-5/FR-6 wording.
**Diff / error message:**
    - def test_m13_filter_by_gpa_excludes_other_and_missing_gpa():  # exact category
    + def test_m13_filter_by_gpa_this_or_better():  # filter MID -> HIGH and MID
    14 failed in 0.10s
**Learned:** Writing tests before the code exposes gaps in the
requirements: FR-5 does not say whether a filter means "exactly" or "at
least". If I had not decided this, the agent would have decided it silently.
**For report:** 2.4 (gaps in FR-5/FR-6), 5 (own part in the tests), 8 (error caught by checking), 9 (reflection)

## 2026-11-21 · FR-5, FR-6, FR-29 · Claude Code in VS Code (model: Opus 5.5 Medium) · Plan only
**Goal:** Prompt experiment for Section 8: what does the agent assume if the
prompt says almost nothing?
**Prompt (vague on purpose):** "Implement the find_partners function. Do not
edit any files yet, only describe your plan."
**Result:** A complete plan that changes only domain/matching.py: a private
helper _matches_criteria, an explicit GPA rank (LOW < MID < HIGH), "strictly
after now", semester "this or higher", GPA "this or better", tier ">= 1",
sorting by earliest free slot, reliability score left out as an open point.
It named the test (M-1 to M-14) behind every condition. No file was changed
(checked with git status).
**Checked how:** Compared each step of the plan with the six decisions
in the docstring and with the tests: all six are followed. Checked that it
does not touch tests, types.py or the interface.
**Correction:** None to the plan. But the plan revealed a weakness in our own
tests: for students with the same earliest free slot (M-12: students 3 and 4
both tomorrow) the order is not defined by any FR or decision; the tests only
pass because sorted() keeps the input order of the profiles. Decision needed:
see next entry.
**Learned:** The vague prompt worked only because the precision was
already in the repository: the docstring with my decisions and 14 tests. The
agent read them on its own. Without them, it would have had to guess "exactly"
or "at least". Context in the repo matters as much as the wording of the
prompt. The agent also found a gap in the tests that I had not seen.
**For report:** 4.1 (how I worked with the agent), 5 (weak tests found),
8 (prompt experiment, best/worst prompt)

## 2026-11-21 · FR-5, FR-15 · Claude Opus 5.5 (chat on claude.ai) · Chat
**Goal:** Decide the order of students with the same earliest free slot (gap
found by Claude Code's plan in the previous entry).
**Prompt:** Claude offered three options (student_id, reliability score,
number of free slots).
**Result:** I chose the reliability score. Claude pointed out that
find_partners does not receive any score: the interface in work plan 5.2 has
none, although FR-5 requires "each with their reliability score". Claude
proposed an optional extension that does not break existing callers: a new
parameter scores (student_id -> score) and a new field Match.reliability, both
with a default value. Claude added my rules to the docstring and five tests
(M-15 to M-19) and checked all 19 tests against a throwaway reference
implementation: all pass.
**Checked how:** Decided the two details myself: students without a
score come after those with one; remaining ties by student_id. Checked that
the score only breaks ties and never beats an earlier slot (M-15) and that the
order no longer depends on the input order of the profiles (M-18).
**Correction:** I first said "student_id, i.e. alphabetical"; Claude corrected
that student_id is a number, so the order is ascending by number. Profile has
no name field at all, although FR-3 requires a name (open point for CS 1).
**Open point (group):** The interface extension (scores, Match.reliability)
must be agreed with CS 1 (web app calls find_partners) and BWL 3 (delivers the
scores). Profile has no name field (FR-3).
**Learned:** One decision about sorting touched the interface between
three modules. A choice that looks local can need agreement from other team
members; making the extension optional keeps the others' code working.
**For report:** 2.4 (FR-5 vs. interface), 3.2 (interface change), 8, 9

## 2026-11-21 · FR-5, FR-6, FR-29 · Claude Code in VS Code (model: Opus 5.5 Medium) · Agent, plan first, edits approved manually
**Goal:** Build find_partners so that all 19 tests pass.
**Prompt (precise, in a new Claude Code conversation):** Role; task "implement
find_partners so that all 19 tests pass, follow every decision in its
docstring, including the tie-break"; rules "change only domain/matching.py, do
not change the signature, Criteria, Match, the docstring, types.py or any
test; only domain.types and the standard library; never delete, skip or
weaken a test"; process "first show me your plan and wait for my OK"; check
"run python -m pytest -v, expected 19 passed".
**Result:** A plan, then one diff in domain/matching.py: the line
raise NotImplementedError was replaced by the logic, plus _GPA_RANK,
_meets_criteria and _sort_key. 19 passed in 0.02s.
**Checked how:** Read the plan against the docstring and the tests
before accepting (option "Yes, and manually approve edits", not auto mode).
In the plan the sort key was written as "-score or 0", which would crash for
students without a score (minus None); I checked this line in the diff: the
code uses "-m.reliability if has_score else 0.0", so it is correct. Read the
diff line by line against FR-5, FR-6, FR-29 and my decisions. Claude (chat)
then confirmed with git that the tests are byte-identical to before, types.py
is unchanged, the signature and docstring are unchanged, and no import was
added.
**Correction:** None needed in the code. 
**Diff / error message:**
    - raise NotImplementedError("noch nicht gebaut")
    + free_by_owner: dict[int, list[Slot]] = {}
    + for s in slots:
    +     if not s.booked and s.start > now:
    ...
    + def _sort_key(m: Match):
    +     has_score = m.reliability is not None
    +     return (m.free_slots[0].start, 0 if has_score else 1,
    +             -m.reliability if has_score else 0.0, m.profile.student_id)
    19 passed in 0.02s
**Learned:** A plan in words can be ambiguous where the code is not
("-score or 0"); the diff is what has to be checked. The tests did the main
work: because they were written first and fixed every decision, the agent's
code could be judged in seconds. Compared with the vague prompt, the precise
prompt changed little in the plan, because the decisions were already in the
repository.
**For report:** 4.1, 4.2 (diff I read), 5 (tests written before the code),
8 (precise vs. vague prompt; plan vs. diff)

## 2026-11-21 · FR-5, FR-6, FR-29 · pytest-cov 7.1.0, Claude Opus 5.5 (chat) · Coverage and mutation testing
**Outdated:** these numbers are for the code before the change to three scores;
see the re-measurement in the last entry.
**Goal:** Check whether the 19 tests are actually good, not only green.
**Prompt:** Asked Claude to guide me through coverage and mutation testing.
**Result:** Branch coverage, pasted from the tool:
    python -m pytest --cov=domain --cov-branch --cov-report=term-missing
    Name                 Stmts   Miss Branch BrPart  Cover   Missing
    domain/__init__.py       0      0      0      0   100%
    domain/matching.py      54      0     24      0   100%
    domain/types.py         63      0      0      0   100%
    TOTAL                  117      0     24      0   100%
    19 passed
Mutation test: Claude inserted 16 typical faults, one at a time, into a copy
of matching.py outside the repo (e.g. ">" -> ">=" for "future", suspended
students shown, format or language not checked, semester "exactly" instead of
"or higher", missing GPA passes, zero internships pass the tier filter,
students without a score first, no student_id tie-break). 16 of 16 were killed;
every fault made at least one test fail.
**Checked how:** Reproduced one mutant myself: changed
"s.start > now" to "s.start >= now" in matching.py line 58 and ran pytest:
1 failed (M-4, "assert [2] == []"), 18 passed. Reverted with
git restore domain/matching.py: 19 passed again.
**Correction:** None.
**Diff / error message:**
    FAILED tests/test_matching.py::test_m4_slot_starting_exactly_now_is_not_future
    - assert [2] == []   Left contains one more item: 2
    1 failed, 18 passed in 0.04s
**Learned:** 100 % coverage only shows that every line ran, not that a
test would notice a mistake in it. The mutation test answers the second
question: here every one of 16 deliberate faults was caught. git restore
brings a file back to the last commit.
**For report:** 5 (coverage pasted from the tool, mutation testing, own part)

## 2026-11-21 · FR-5, FR-15 · Claude Opus 5.5 (chat on claude.ai) · Chat
**Goal:** Understand why the reliability score needs an interface change, and
what my module may and may not know about the ratings module.
**Prompt:** Asked Claude to explain the problem behind open point 1 of my pull
request, and whether the scale of BWL 3's score matters for my tests.
**Result:** Claude explained the module boundary:
- FR-5 requires the score in the search result, but the score is computed in
  ratings_blacklist (BWL 3), and our rule says a module imports only types.py,
  never another module. So matching cannot fetch the score itself.
- Solution: the caller (web app, CS 1) gets the scores from ratings_blacklist
  and passes them into find_partners as scores (student_id -> score).
  matching only attaches them to each Match and uses them to break ties. Both
  extensions are optional, so the search also works without any score.
- The scale (1-5, 0-100) does not matter for my logic, because the code only
  compares which score is higher. What matters is the direction: my code puts
  the highest score first, which is only right if "higher = more reliable".
  ratings_blacklist also manages blacklist points (FR-10, FR-26), where lower
  is better. If the web app passed the points instead of the score, the least
  reliable students would come first, and none of my tests would notice,
  because they only test my own logic.
**Checked how:** Summarised the solution in my own words and checked it
with Claude: the partner search is based on the filters, not on the rating;
the score is only displayed and used for ties; my module never pulls data, it
only uses what it is given. Asked myself whether the scale of BWL 3 matters
for my tests, which led to the direction risk.
**Correction:** My first understanding was that the search "pulls" from
ratings_blacklist when it is available. Corrected: it never pulls; the caller
hands the scores in. I also first thought the scale was the open question;
the real question for BWL 3 is the direction.
**Open point (group):** Ask BWL 3: is the reliability score a number where
higher means more reliable, and is no score returned for students with fewer
than 3 ratings (FR-15)? Ask CS 1: does the web app fetch the scores and pass
them to find_partners?
**Learned:** Keeping modules separate makes my module testable without
BWL 3's code (the tests pass made-up scores such as {2: 4.2}) and keeps it
unaffected if BWL 3 changes how the score is computed. The price is a risk at
the boundary: my tests cannot check what other modules hand in, so the
meaning of shared data (here: higher = better) has to be agreed explicitly.
**For report:** 3.2 (interface between modules), 6 (trust boundary: data
handed in by other modules), 8, 9 (reflection on modularity and testing limits)

## 2026-11-21 · FR-5, FR-13, FR-15 · Claude Opus 5.5 (chat on claude.ai) · Chat
**Goal:** Clarify what "reliability score" means.
**Prompt:** I asked Claude: "Do you mean the blacklist points or a separate
reliability score?"
**Result:** Claude checked our report and work plan and found its own mistake:
there is no single reliability score any more. Since FR-13 and FR-15 were
changed, a student has three scores (punctuality, engagement, preparation,
averages 1-5, visible from three ratings on), and BWL 3's interface returns
them as a dict (ratings_blacklist.scores()). Blacklist points (FR-10, FR-26 to
FR-28) are something else. Our work plan even lists this as an open point
("FR-5 speaks of a reliability score that no longer exists"). Claude had built
the parameter scores and Match.reliability on the outdated wording of FR-5:
one number per student, while BWL 3 delivers three.
**Checked how:** My question came from the earlier discussion about
the direction of the score: I wanted to know which number the web app would
actually pass. Decided: (1) the search shows all three scores, exactly as BWL
3 delivers them; (2) ties are broken by the average of the three. Claude
rewrote the docstring, renamed Match.reliability to Match.scores, changed the
parameter to student_id -> dict of three scores (or None), adapted M-15 to
M-19 and added M-20, which fails if only one score (e.g. punctuality) decides
instead of the average. Checked against a reference implementation outside
the repo: 20 passed. The code in the repo still uses the old interface, so
some tests are red until Claude Code adapts it.
**Correction:** The interface from the previous entries was wrong. The AI
(Claude chat) relied on the wording of FR-5 without checking FR-13, FR-15 and
BWL 3's interface. All 19 tests were green, because they were built on the
same wrong assumption.
**Open point (group):** FR-5 must be reworded ("each with their punctuality,
engagement and preparation score"). BWL 3 and CS 1 must agree that the web
app passes the result of scores() per student.
**Learned:** Green tests only prove that the code does what the tests
assume. If the tests and the code share a wrong assumption, everything is
green and still wrong. Here the mistake was found by asking what a term in
the requirement actually means, not by any tool.
**For report:** 2.4 (outdated FR-5), 3.2 (interface), 5 (limits of tests),
8 (error of the AI found by checking), 9 (reflection)

## 2026-11-21 · FR-5, FR-15 · Claude Code in VS Code (model: Opus 5.5 Medium) · Agent, plan first, edits approved manually
**Goal:** Adapt find_partners to the corrected interface (three scores per
student, tie-break by their average) so that all 20 tests pass.
**Prompt:** Same structure as before (role, task, rules, plan first, check
"20 passed"); task: rename reliability to scores and break ties by the
average of the three FR-15 scores.
**Result:** The same prompt produced three different plans, because I closed
the Claude Code window once and misclicked once:
1. average from the three keys punctuality, engagement, preparation / 3;
2. average from all values of the dict (sum(values) / len(dict));
3. (new plan after my misclick, without any correction from me) again the
   three keys explicitly.
Accepted plan 3. Two diffs: "reliability=score" -> "scores=score"; new
_SCORE_KEYS and _average, and _sort_key uses
"-_average(m.scores) if has_scores else 0.0". 20 passed in 0.02s.
**Checked how:** Did not accept plan 2: it would have passed all 20
tests but does not follow the docstring ("average of the three scores"); an
extra value in the dict (e.g. a rating count) would distort the order, and an
empty dict would crash (division by zero). Checked in the diff that the
average is only computed when scores exist (no crash for None). Claude (chat)
confirmed with git that the tests, types.py, the signature, the docstring and
the imports are unchanged.
**Correction:** Rejected plan 2. Accepted a known edge case: has_scores is
"m.scores is not None", so an empty or incomplete dict would raise a KeyError.
BWL 3's interface returns either all three scores or None, and a loud error is
better than a silently wrong order.
**Diff / error message:**
    - matches.append(Match(profile=p, free_slots=free, reliability=score))
    + matches.append(Match(profile=p, free_slots=free, scores=score))
    + _SCORE_KEYS = ("punctuality", "engagement", "preparation")  # FR-15
    + def _average(s): return sum(s[k] for k in _SCORE_KEYS) / len(_SCORE_KEYS)
    - -m.reliability if has_score else 0.0,
    + -_average(m.scores) if has_scores else 0.0,
    20 passed in 0.02s
**Learned:** AI output is not reproducible: the same prompt gave a
plan that follows the specification and one that only passes the tests.
Which one I got was chance; only reading every plan kept the weaker one out
of the code. Passing tests are not the same as meeting the specification.
**For report:** 4.1, 4.2 (diff I read, plan I rejected), 6 (trust boundary:
KeyError on unexpected input), 8 (non-reproducible output), 9

## 2026-11-21 · FR-5, FR-6, FR-15, FR-29 · pytest-cov 7.1.0, Claude Opus 5.5 (chat) · Coverage and mutation testing, repeated
**Goal:** Measure coverage and mutation again after find_partners was changed
to three scores and a tie-break by their average.
**Prompt:** I asked Claude: "Shouldn't we run new mutation and coverage tests?
The numbers are outdated now."
**Result:** Branch coverage, pasted from the tool:
    python -m pytest --cov=domain --cov-branch --cov-report=term-missing
    Name                 Stmts   Miss Branch BrPart  Cover   Missing
    domain/__init__.py       0      0      0      0   100%
    domain/matching.py      57      0     24      0   100%
    domain/types.py         63      0      0      0   100%
    TOTAL                  120      0     24      0   100%
    20 passed
Mutation test on the current code (copy outside the repo): 20 of 20 killed.
The 13 earlier faults are still caught; 7 new faults for the score logic were
added, among them "only punctuality instead of the average" and "average of
only two scores", both caught by M-18 and M-20.
**Checked how:** Compared the new coverage table with the old one:
matching.py grew from 54 to 57 statements, still 100 % of lines and branches.
Checked that the new mutants target exactly the code that changed.
**Correction:** Claude (chat) forgot to repeat coverage and mutation testing
after the interface change and was already guiding me to the pull request
with the old numbers. I noticed that the numbers in the log were outdated and
asked for a new measurement. The old entry is now marked as outdated.
**Learned:** Test results belong to one version of the code. After
every change, the measurements have to be repeated (regression testing),
otherwise the report cites numbers for code that no longer exists. The AI
does not track this on its own; I had to.
**For report:** 5 (coverage and mutation, pasted from the tool; regression),
8 (mistake of the AI caught by me)

## 2026-11-21 · FR-5, FR-6, FR-29 · GitHub, Claude Opus 5.5 (chat) · Draft pull request
**Goal:** Hand my module to the group for review without merging it yet.
**Prompt:** Asked Claude for a step-by-step guide and a text for the pull
request.
**Result:** Draft pull request from bwl1-matching into main, reviewer CS 1.
The description lists what the branch adds, the current results (20 passed,
100 % branch coverage, 20 of 20 mutants killed) and four points the group must
settle before merging: the interface extension for the three scores, the
draft types.py, my decisions on FR-5/FR-6, and the missing name field in
Profile. GitHub reports "Able to merge". The same points are noted for the
group meeting on Tuesday, 24.11.2026, and go to the group chat.
**Checked how:** Before creating the pull request, I asked Claude
whether point 1 of the description still matched the code; Claude compared
it with the current signature. In "Files changed" the pull request contains
exactly the expected eight files (.gitignore, pytest.ini, domain/ x3,
tests/ x2, docs/ai-log/bwl1.md), no .venv.
**Correction:** The first version of the description still had the old
interface (one reliability number) and the old mutation result (16 of 16);
both were updated before creating the pull request.
**Learned:** A draft pull request lets the group see and discuss the
code before it reaches main. Open questions belong in the pull request itself,
next to the code they concern.
**For report:** 4.1 (workflow: branch, pull request, review), B (contributions)



## 2026-11-27 · FR-5, FR-6, FR-15 · Claude Code (Opus 5.5) + Claude chat · Review of CS 1 merged in
**Goal:** Work in CS 1's review of PR #1 before the weekend (merge main, adapt to Session 2
decisions, move tests, delete pytest.ini, commit the AI log, enable the hook).
**Prompt:** One precise prompt to Claude Code (role, context: follow rules.py, tasks 1-5, rules,
plan first, no commit), written with Claude chat after it had read main.
**Result:** Merge with main's interface; format filtered on the slot; languages/programmes "at
least one"; firm via firm_key; _average without KeyError; tests moved to tests/domain and
adapted, plus M-21 (other format), M-22 (firm spelling variants), M-23 (missing score keys).
23 passed, coverage 100 % line and branch, ruff clean.
**Checked how:** Read the plan against CS 1's comment and rules.py. Rejected the diff of
matching.py because firm_key was used but not imported (NameError only with a firm filter).
Added ruff to the plan because the CI checks style. Claude chat verified in the repo that
types.py, app/, pyproject.toml and all other tests equal main, and that no conflict is left.
**Correction:** Missing import (rejected diff); agent stopped before adapting the tests
(TypeError at collection, asked it to continue); SIM103 rewritten by hand.
**Open point:** "mck" does not find McKinsey via firm_key alone; ask CS 1.
**Learned:** A correct plan does not guarantee correct code: the plan named the
import, the diff did not have it. A reviewer's checklist of 6 points was done in about 30
minutes because the decisions from 21.11. were already written down.
**For report:** 4.1, 4.2 (rejected diff), 5 (new tests M-21 to M-23), 8, B

## 2026-11-27 · FR-15 · GitHub Actions, Claude Code (Opus 5.5), Claude chat · CI failure fixed
**Goal:** Make the CI green after pushing the merge (commit 4156795).
**Result:** CI "backend" failed: tests/api/test_search.py::test_fr15_scores_order_students_with_the_same_first_slot,
"assert [2, 3, 4, 5] == [5, 3, 2, 4]"; 1 failed, 293 passed; total coverage 92.79 % (>= 85 %).
Cause found by Claude chat in the test: CS 1 passes scores with keys "a" and "b" and expects the
average over all values, like the stand-in in rules.py. My _average used only the three FR-15
keys (my decision of 21.11.), so for that test nobody had scores and the order fell back to
student_id. Since my module no longer raises NotImplementedError, the API tests check my code.
**Decision:** I followed CS 1's rule (behave exactly like rules.py), not my stricter one.
Claude Code changed _average to sum(s.values()) / len(s), None or {} = no scores, removed
_SCORE_KEYS (commit 6124fbd).
**Checked how:** Read the CI log and the failing test myself; Claude chat recomputed
M-15 to M-23 with the new rule (all unchanged); read the diff before accepting.
**Correction:** This reverses part of the decision from 21.11. (average of exactly three keys).
**Learned:** My own tests were green, the group's tests were not: a shared rule must be
the same in both modules, and only the full test suite in the CI showed the difference. On
21.11. the "three keys only" version was the more correct one by the specification; on 27.11.
the group's reference implementation decided otherwise.
**For report:** 5 (CI, regression, test of another module), 8 (decision reversed), 9
**Result after fix (22:49):** CI green on PR #1: backend, frontend, secrets all passed. PR is
"Ready for review"; merging waits for one approving review (branch rule).

## 2026-11-29 · FR-15 · Claude Code (Opus 5.5) + Claude chat · Second review round (CS 1 approved, CS 2)
**Goal:** Work in the non-blocking points of the second review before the merge.
**Result:** CS 1 approved PR #1; CS 2 and CS 1 confirmed that find_partners decides exactly like
rules.py; CS 1 ran his own mutation test (18 faults, all caught) and merged main locally without
conflict (290 tests, total coverage 93 %, matching.py 100 %). "mck" is answered: the app
normalises firm names with normalize_firm() before calling my module.
Three fixes, commit 0cb649e:
1. Docstring of find_partners and two test comments still described the old score rule ("three
   FR-15 scores"); Claude Code changed the text only. I asked for two wording fixes in its plan
   (no double brackets; "None or an empty dict = no scores" instead of "none present").
2. Public AI log (raphael.md, entry 21.11.): it claimed M-20 catches the rejected "all values"
   plan. Wrong: M-20 only checks that the average, not one score, decides. The wrong sentence was
   written by Claude chat and I had not caught it; CS 1 found it in the review. Corrected, with a
   note that the correction came from the review.
3. PR description still showed the state of 21.11. (updated on GitHub).
**Checked how:** Checked that the diff of 0cb649e changes only comments and the
docstring, no code.
**Learned:** Documentation drifts when code changes: after the rule changed on 27.11.,
the docstring, the test comments and even my AI log still described the old rule. Reviewers who
read code and log together find such contradictions; my own green tests cannot.
**For report:** 4.1 (review workflow), 8 (error of the AI in my own log, found by a reviewer), B

## 2026-12-03 · FR-5, #56 · Claude Opus 5.5 (chat) · New task: track and languages per slot
**Goal:** Issue #56 (assigned by CS 1, from the weekly of 2.12.): the search must check the
track and languages of the slot, not of the profile. Old slots (before #49) fall back to the
profile.
**Prompt:** Asked Claude to guide me step by step.
**Result:**
- Before coding, I answered the issue on GitHub. The issue did not say what happens if only one
  of the two new fields is set. Proposed and asked CS 1 to confirm: the fallback applies per field.
  While discussing it, I asked which track/language of a multi-track profile an old slot would
  use; answer: none in particular, an old slot fits every combination of the profile's tracks and
  languages (as today). I asked to make clear in the comment that this is about old slots.
- Claude checked CS 1's branch for #49 (cs1/publish-slots): it does not change Slot in types.py,
  so the two fields are my task; his stand-in slot_fits in rules.py already treats the fields
  separately, consistent with my comment.
- PR #1 is merged into main. New branch bwl1/slot-track-languages from the current main.
- Tests first: helper slot(...) passes track/languages only when a test sets them, so the 23
  existing tests keep running and now also cover old slots. New tests M-24 to M-29: track of the
  slot decides; languages of the slot decide; only fitting slots count and the earliest fitting
  slot decides the order; old slot as before; the two mixed cases (per field).
  6 failed (TypeError, Slot has no track yet), 23 passed, ruff clean. A throwaway reference
  version outside the repo passes all 29, so the tests do not contradict each other.
**Checked how:** Compared every expected value with issue #56 and my comment.
**Open point:** Not tested on purpose: a new slot whose track is not in the profile (the app
prevents it, #49). By #56 the slot decides; CS 1's stand-in would still check the profile.
**Learned:** Asking about a gap before coding is cheaper than fixing it after a review.
**For report:** 2.4 (requirement gap), 5 (tests first), 8

## 2026-12-03 · FR-5, #56 · Claude Code (Opus 5.5 Medium) + Claude chat · Track and languages per slot built
**Goal:** Make M-24 to M-29 green: two new fields in Slot, track and languages checked on the slot.
**Prompt:** Role; context #56; tasks: types.py two fields with defaults, find_partners checks
track and languages on the slot per field (fallback to the profile for old slots), remove both
checks from _meets_criteria, update the docstring; run tests, coverage, ruff, and the whole
project with "uv run --locked pytest -q"; plan first; no commit.
**Result:** Plan with a helper _slot_fits; the agent also counted all existing Slot(...) calls in
the project to show that the defaults keep them working, and found on its own that
app/repositories.py builds the domain Slot from the database without track and languages.
Diffs in five steps (types.py, Match comment, docstring, loop, _slot_fits + _meets_criteria).
29 passed, coverage of matching.py 100 % lines and branches, ruff clean; whole project:
993 passed, 31 skipped (database tests without TEST_DATABASE_URL).
**Checked how:** Read every diff before accepting. Rejected the first diff of types.py:
the comment on languages was 105 characters (limit 100, ruff E501). The too-long comment came
from Claude chat's prompt, not from the agent. Recognised that the loop diff used _slot_fits
before it existed and still had the old profile checks; waited for the next diffs, which added
both. Claude chat verified in the repo: only the two files changed, tests unchanged since the
red commit, 29 passed, no line over 100. Mutation test by Claude chat on the new logic:
8 of 8 faults caught (e.g. slot track ignored, old slot fits every track, slot and profile
languages merged, order by all slots instead of fitting ones).
**Correction:** types.py comment shortened.
**Finding for CS 1:** app/repositories.py:99 (to_domain_slot) does not map the new database
columns track/languages, and PR #59 does not change it. While CS 1's stand-in filter in
rules.py (slot_fits) runs, nothing shows; once he removes it after my PR, every slot from the
database counts as old and the original bug returns. Reported in my PR.
**Process note:** The group's pre-commit hook now stops without uv and runs all tests, so a
commit with deliberately red tests needs --no-verify (offered by the hook itself). I committed
the red tests with --no-verify (f28b943), did not push them, and installed uv for the next commits.
**Learned:** The agent found a gap outside its task (repositories.py) and reported it
instead of changing code it was not allowed to touch: the boundary rule in the prompt worked.
Small diffs in steps can look broken in between (_slot_fits used before defined); judge the
whole change, not one step.
**For report:** 3.2 (interface app/domain), 4.1, 4.2 (rejected diff), 5 (tests first, mutation),
6 (hook, --no-verify), 8
**PR (14:20):** PR #65 "#56: track and languages of the slot in find_partners (FR-5)", closes #56,
reviewers CS 1 (thierrysuhner) and Luggias, self-assigned. CI green (backend, frontend, secrets).
4 files: types.py, matching.py, test_matching.py, raphael.md. Waiting for review.

**The gap at the interface, explained (14:25):** A slot travels from the database through a
translator (app/repositories.py, to_domain_slot, CS 1) into my search (matching.py). The
translator still copies only the old fields (time, duration, format, online, booked) and drops
track and languages, because they did not exist when it was written; PR #59 stores the new
fields in the database but does not change the translator. So every slot reaches my search
without track and languages, and my search treats it as an old slot: the profile decides
again, which is exactly the bug of #56.
- Why nothing shows today: CS 1's stand-in in rules.py filters the slots with the data from
  the database before calling my search, so my search only gets fitting slots.
- When it breaks: CS 1 announced he will remove the stand-in once my version is on main. Then
  the filter is gone, the translator still drops the fields, and the bug returns.
- Fix: one line per field in the translator; it is CS 1's code, so I reported it in PR #65
  instead of changing it.
**Learned:** Both parts were correct and tested on their own; the fault sat at the
interface between them, where the tests of each module do not look. The agent found it because
the prompt made it check every place that builds a Slot.
**For report:** 3.2 (interface app/domain), 6 (trust boundary), 8, 9 (limits of module tests)

## 2026-12-03 · FR-5, #56 · Review CS 1 of PR #65 (/code-review xhigh + own counter-checks)
**Result:** No bug, no security problem; four small points:
1. "The slot decides, not the profile" was decided by CS 1 but no test held it: CS 1 put the old
   profile checks back into _meets_criteria and all 29 tests stayed green; that mutant was not
   among my 8. This is the case I had noted as "not tested on purpose" in this log on 3.12. but
   had not reported to CS 1. Claude chat added M-30 (slot track IB, profile only Consulting:
   found) and M-31 (slot language en, profile only de: found); 31 passed; counter-check: with
   CS 1's mutant exactly M-30 and M-31 fail.
2. repositories.py mapping belongs to #59; CS 1 confirmed and added details (Track enum, frozenset).
3. The red commit f28b943 would land on main with a normal merge, against the group's rule
   "regression before every commit and merge" (test-plan.md). My public log said "not pushed",
   which was misleading: it was not pushed alone, but it is part of the PR. Decision: ask CS 1 to
   squash-merge #65 (main stays green, the PR still shows both commits as evidence for tests
   first). Log sentence corrected.
4. docs/test-plan.md updated: M-1 to M-31, #56, done.
**Checked how:** Ran CS 1's mutant (profile checks back in `_meets_criteria`): exactly
M-30 and M-31 fail, everything else stays green. Full suite via pre-commit hook before commit
c988fcc: 995 passed, 31 skipped (DB tests run in CI only). Pushed; reply posted on PR #65 and
review re-requested.
**Learned:** A gap I noticed but only wrote into my private log was found by the reviewer
anyway; open points belong where the others read them (issue or PR), not only in my log. My
mutation test only tried faults I thought of; the reviewer's mutant targeted exactly the decision
I had left open.
**For report:** 5 (mutation testing and its limits), 8 (mistake caught by a reviewer), 4.1 (review)

### 2026-12-03 – PR #65 approved and merged; merge conflict with #59 found in review
**Task:** Close #56 after the review fixes (M-30, M-31, test plan, log correction, commit c988fcc).
**What happened:** CS 1 (Thierry) checked all four points of his review against the PR with
`/code-review` (level xhigh) plus his own counter-checks, approved, and squash-merged #65 as one
commit 579829e into main ("merged 3 commits", 3 checks passed). Not an automatic merge: the checks
run automatically, but in our group a person presses merge after an approval.
In the same comment he flagged a new, small problem: #65 changes the FR-5, 6 line of
docs/test-plan.md (line 43), and his own PR #59 inserts its FR-4, FR-5 line directly below it.
Git treats neighbouring changes as one block, so whichever PR merges second gets a merge conflict.
He confirmed this before it happened with `git merge-tree` and wrote down the resolution: keep
both lines, #65's line first, #59's below. Nothing to do for me; #59 resolves it when it merges.
**Checked how:** Read the merge entry on the PR page (approval, then merge commit 579829e,
3 checks passed, "merged 3 commits" = f28b943, 2f4c141, c988fcc, so M-30/M-31 are included).
Locally on main after `git pull` (up to date with origin/main):
`grep -n "def test_m3" tests/domain/test_matching.py` shows test_m30 (line 466) and test_m31
(line 473), so the review tests are on main.
**Learned:** Parallel work on a shared file (the test plan) creates conflicts even when the
contents don't disagree at all; Git can only merge changes automatically if they are apart. The
reviewer looked one step ahead (what happens to the *next* merge), not only at my diff, and
checked it with a tool before it became a problem. Squash merge kept main green: the red
test-first commit is visible in the PR but not on main.
**For report:** 4.1 (collaboration, review, merge conflicts in parallel work), 4.2 (Git workflow:
squash merge), 5 (test-first evidence)
