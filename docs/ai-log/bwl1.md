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
