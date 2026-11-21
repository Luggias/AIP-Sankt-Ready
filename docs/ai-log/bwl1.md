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
**Checked how:** [DRAFT] Summarised the solution in my own words and checked it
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
**Learned:** [DRAFT] Keeping modules separate makes my module testable without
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
**Checked how:** [DRAFT] My question came from the earlier discussion about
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
**Learned:** [DRAFT] Green tests only prove that the code does what the tests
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
**Checked how:** [DRAFT] Did not accept plan 2: it would have passed all 20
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
**Learned:** [DRAFT] AI output is not reproducible: the same prompt gave a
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
**Checked how:** [DRAFT] Compared the new coverage table with the old one:
matching.py grew from 54 to 57 statements, still 100 % of lines and branches.
Checked that the new mutants target exactly the code that changed.
**Correction:** Claude (chat) forgot to repeat coverage and mutation testing
after the interface change and was already guiding me to the pull request
with the old numbers. I noticed that the numbers in the log were outdated and
asked for a new measurement. The old entry is now marked as outdated.
**Learned:** [DRAFT] Test results belong to one version of the code. After
every change, the measurements have to be repeated (regression testing),
otherwise the report cites numbers for code that no longer exists. The AI
does not track this on its own; I had to.
**For report:** 5 (coverage and mutation, pasted from the tool; regression),
8 (mistake of the AI caught by me)
