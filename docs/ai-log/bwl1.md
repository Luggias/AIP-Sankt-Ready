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



def test_m2_only_students_with_free_future_slot():  # FR-6
    # Arrange: B (2) matches, but her only slot is booked;
    #          C (3) matches, but her slot was yesterday
    b = profile(2)
    c = profile(3)
    slots = [slot(20, owner_id=2, booked=True),
             slot(30, owner_id=3, start=YESTERDAY)]
    # Act: Anna (1) searches
    result = find_partners(searcher_id=1, criteria=CONSULTING_CASE_DE,
                           profiles=[b, c], slots=slots,
                           suspended=set(), now=NOW)
    # Assert: FR-6 says "only students who have at least one free future slot"
    assert ids(result) == []


def test_m3_only_students_matching_track_format_language():  # FR-5
    # Arrange: B (2) offers Consulting, Case, German and has a free slot tomorrow
    b = profile(2)
    slots = [slot(20, owner_id=2)]
    law_case_de = Criteria(track=Track.LAW, format=Format.CASE, language="de")
    # Act + Assert 1: Anna searches for Law -> B's track does not match
    result = find_partners(searcher_id=1, criteria=law_case_de,
                           profiles=[b], slots=slots,
                           suspended=set(), now=NOW)
    assert ids(result) == []
    # Act + Assert 2: Anna searches for Consulting -> exactly B
    result = find_partners(searcher_id=1, criteria=CONSULTING_CASE_DE,
                           profiles=[b], slots=slots,
                           suspended=set(), now=NOW)
    assert ids(result) == [2]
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
