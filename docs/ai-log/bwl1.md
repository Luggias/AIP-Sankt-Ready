# AI log – BWL 1 – module matching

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
**Checked how:** [DRAFT] Before running, compared every assert with the FR:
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
**Learned:** [DRAFT] My own part in the tests is checking that every expected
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
**Checked how:** [DRAFT] Went through a table of all 14 tests and compared each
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
**Learned:** [DRAFT] Writing tests before the code exposes gaps in the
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
**Checked how:** [DRAFT] Compared each step of the plan with the six decisions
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
