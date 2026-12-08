"""Rating checks, scores, points, suspension (owner: BWL 3).
FR-14, FR-15, FR-26, FR-28, FR-30, part of FR-29.

Signatures as decided in Session 1; point_from_rating also takes the booking since the
review of PR #12 (CS 1, 25.11.2026). Built by BWL 3 with the agent, tests first
(tests/domain/test_ratings_blacklist.py). Choices the specification leaves open are
marked [assumption].

Notes for the integration (CS 2):
- Only bookings that were NOT cancelled may be rated (cancelled under FR-10, FR-12 or
  FR-29). Booking has no status, so validate_rating cannot see a cancellation; without
  this check a no-show could give 2 points for a session that never took place. Load
  active bookings only (review of PR #12, CS 1).
- validate_rating: `booking.agreed` holds only the agreements to the CURRENT setup (cleared
  when the setup changes, as app/api/setup.py does); a stale agreement would let a no-show
  through (issue #29).
- validate_rating: `existing` holds only the ratings stored so far, not the one being
  checked, otherwise it is reported as a duplicate.
- scores: pass only the ratings the student RECEIVED (rated_id = the student), each
  once; ratings the student gave would distort the public averages.
- Call point_from_rating only after validate_rating has accepted the rating ([]).
- status: pass the points of ONE student only, otherwise ValueError. Exact duplicates
  count once; storing the same rating twice with a different time stamp must be
  prevented by the database (one rating per rater and booking).
- status: `mutual_no_show_bookings` is required (keyword); pass
  mutual_no_shows(ratings of the student's bookings), or an empty set. That list needs
  the ratings of BOTH participants (given and received), unlike scores(); with only
  the received ones mutual reports are missed.
- status recomputes everything from the stored points, and a no-show point is dated at
  the slot start although it may be reported up to 7 days after the session. A late
  report can therefore change the result afterwards: points that looked expired count
  again, a different mutual no-show becomes the free one, or a suspension starts earlier
  (and ends earlier). Intended (CS 1, BWL 3): the misconduct happened in that period.
  Show the status as provisional until 7 days after the student's last session.
- validate_sub_feedback: pass `slot_format` from the booked slot, never from the request,
  otherwise criteria of another format could be sent; check in the app that the track is
  one of the rated student's tracks; before the check, turn Windows line breaks (CRLF) into LF in
  the comments and strip blanks, and store them like that (the check counts CRLF as one
  character); the
  sub-feedback is shown only to the rated student (FR-16), like performance. Serve labels,
  anchors and the meaning of the scale from SUB_CRITERIA and SUB_SCALE to the rating page
  (an API endpoint; the page cannot import Python), so the page and the check cannot drift
  apart. Show SUB_SCALE once as a legend and the anchors of each criterion next to its
  scores. A session in personal fit needs no track: its criteria are the same for all.
- performance (issue #58, done in #53 by CS 2): set it with performance_of(sub_feedback),
  never from the request; validate_rating cannot check that it is the mean (Rating has
  no sheet). First change the column to a decimal with one place (it is a SmallInteger
  today, the database would round or cut off the decimal without an error), the model
  (Mapped) and the output schema (ReceivedRatingOut) to float, and read it back as a
  float (domain/ takes int or float, not Decimal). In the same step drop the performance
  field of the form and pass require_score=True to validate_sub_feedback: only then does
  [] guarantee a score, so that performance_of never gives None for a rating without a
  no-show. The switch is off by default only so that main stays green until #53;
  afterwards it can go.
- Points are de-duplicated as exact copies only; the database should allow one point
  per (student_id, reason, booking_id), so that the point history (FR-27) matches.
"""

import unicodedata
from dataclasses import dataclass
from datetime import datetime, timedelta

from domain.types import POINTS, Booking, Format, Point, Rating, Reason, Track

RATING_WINDOW = timedelta(days=7)  # FR-14: until 7 days after the scheduled end
NO_SHOW_DELAY = timedelta(minutes=15)  # no-show only from 15 min after the start (PR #12)
SCORE_FIELDS = ("punctuality", "engagement", "preparation", "performance")
PUBLIC_SCORES = ("punctuality", "engagement", "preparation")  # FR-15, FR-16
MIN_RATINGS_FOR_SCORES = 3  # FR-15
MAX_POINTS = 3  # FR-28: suspended when a student has MORE than this
SUSPENSION = timedelta(days=120)  # FR-28 (Session 2)
# Issue #29: the app shows this text as it is (also used by app/api/ratings.py)
NO_SHOW_NEEDS_AGREED_SETUP = (
    "A no-show can only be reported when you both agreed on the setup. "
    "You can still rate the session."
)
# Issue #58: the performance is the mean of the feedback sheet, so the sheet needs a score
SUB_SCORE_REQUIRED = "Give at least one point of the feedback sheet a score."
# #53 (review of #70 by CS 1): exported, so the app can say it for three scores without matching
# the wording; the text is unchanged
SCORES_INVALID = "All four scores must be whole numbers from 1 to 5."
PERFORMANCE_INVALID = "The performance is a number from 1.0 to 5.0 with at most one decimal."
MUTUAL_FREE_WINDOW = timedelta(days=120)  # option D: one free mutual no-show per 120 days
POINTS_EXPIRY = timedelta(days=120)  # FR-30: points expire after 120 days without a new one


# FR-13, issue #36: sub-feedback on the interview performance, laid out like a feedback sheet
# of a mock interview (Lukas, CS 2, 01.12.2026; still to be approved by the group): per
# criterion a score from 1 to 5 and a comment, both optional, then the written feedback of the
# rating (Rating.feedback) as the summary. The criteria depend on the FORMAT of the session and
# the TRACK the rater chose: a session has exactly one format (Session 2, point 4), and cases
# differ per track (consulting: business problem, IB: build and explain a model, PE: thesis,
# law: legal case without maths). Every list ends with the general impression, the same for
# all. The labels and anchors are written for this app; the app shows them as they are.
SUB_SCORES = range(1, 6)
SUB_SCALE = {  # what 1, 3 and 5 mean for every criterion
    1: "below the level needed for an offer",
    3: "meets the level needed for an offer",
    5: "clearly above the level needed for an offer (top 10 %)",
}
SUB_COMMENT_MAX = 500  # characters per comment; the summary has its own limit in the app
SUB_GENERAL = ("presence", "communication")  # the general impression, last in every list


@dataclass(frozen=True)
class Criterion:
    label: str
    low: str  # what a 1 looks like
    mid: str  # a 3
    high: str  # a 5


SUB_CRITERIA: dict[str, Criterion] = {
    # case study, consulting (and parts of the other tracks)
    "structuring": Criterion(
        "Structuring",
        "No recognisable structure",
        "Complete structure without overlaps, fitting the question",
        "Prioritised the structure; showed early where to look first",
    ),
    "math": Criterion(
        "Math",
        "Mistakes, needed help",
        "Correct and calm; checked the result for plausibility",
        "Smart shortcut, fast and without mistakes",
    ),
    "judgement": Criterion(
        "Judgement and insights",
        "Overlooked what mattered",
        "Drew sound conclusions from the findings",
        "Saw the key point fast and went beyond it",
    ),
    "creativity": Criterion(
        "Creativity",
        "Few or unrealistic ideas",
        "Several sensible, varied ideas",
        "Original ideas, still well organised",
    ),
    "synthesis": Criterion(
        "Synthesis",
        "No clear answer at the end",
        "Clear recommendation with reasons and next steps",
        "Convincing and to the point, ready for a client",
    ),
    "case_leadership": Criterion(
        "Case leadership",
        "Waited to be guided",
        "Drove the case forward; asked for missing information",
        "Led the case confidently; adapted to new information",
    ),
    # case study, investment banking
    "model_setup": Criterion(
        "Model setup",
        "Model unclear or incomplete",
        "Sound model with the right drivers",
        "Clean, flexible model, explained step by step",
    ),
    "accuracy": Criterion(
        "Accuracy",
        "Several calculation errors",
        "Calculations correct",
        "Correct, fast and checked for plausibility",
    ),
    "interpretation": Criterion(
        "Interpretation",
        "Could not explain the results",
        "Explained what the results mean",
        "Linked the results to the deal and its risks",
    ),
    "commercial_judgement": Criterion(
        "Commercial judgement",
        "No view on the business",
        "Sensible view on the business and its market",
        "Sharp view; saw what drives value",
    ),
    # case study, private equity
    "investment_thesis": Criterion(
        "Investment thesis",
        "No clear thesis",
        "Clear thesis with reasons",
        "Compelling thesis, tested against the data",
    ),
    "value_drivers": Criterion(
        "Value drivers",
        "Missed the main drivers",
        "Named the main value drivers",
        "Ranked the drivers and sized their effect",
    ),
    "risks": Criterion(
        "Risks",
        "Overlooked the risks",
        "Named the main risks",
        "Weighed the risks and how to reduce them",
    ),
    "returns_math": Criterion(
        "Returns math",
        "Returns missing or wrong",
        "Returns calculated correctly",
        "Fast and correct, with sensitivities",
    ),
    # case study, law
    "issue_spotting": Criterion(
        "Issue spotting",
        "Missed the main legal issues",
        "Found the main issues",
        "Found all issues and ranked them",
    ),
    "legal_method": Criterion(
        "Legal method",
        "No method recognisable",
        "Applied the method correctly",
        "Applied the method precisely and efficiently",
    ),
    "legal_assessment": Criterion(
        "Legal assessment",
        "Wrong or unsupported conclusions",
        "Sound reasoning to a tenable result",
        "Convincing reasoning; dealt with counterarguments",
    ),
    "client_advice": Criterion(
        "Client advice",
        "No practical advice",
        "Practical advice for the client",
        "Clear advice with options and their risks",
    ),
    # case study, other
    "problem_definition": Criterion(
        "Problem definition",
        "Question left unclear",
        "Clarified the question and the goal",
        "Sharpened the question and what success means",
    ),
    "analysis": Criterion(
        "Analysis",
        "Superficial",
        "Sound analysis of the main points",
        "Thorough, and focused on what matters",
    ),
    # technical
    "mental_math": Criterion(
        "Mental math",
        "Slow, with mistakes",
        "Correct at a good pace",
        "Fast and correct, with shortcuts",
    ),
    "market_sizing": Criterion(
        "Market sizing",
        "No logical approach",
        "Logical approach with sensible assumptions",
        "Elegant approach; checked the assumptions",
    ),
    "chart_reading": Criterion(
        "Reading charts",
        "Misread the charts",
        "Read the charts correctly",
        "Found the key message at once",
    ),
    "business_knowledge": Criterion(
        "Business knowledge",
        "Little business knowledge",
        "Solid grasp of business concepts",
        "Deep knowledge, applied to the case at hand",
    ),
    "accounting": Criterion(
        "Accounting",
        "Mixed up the statements",
        "Statements and their links correct",
        "Explained complex effects with ease",
    ),
    "valuation": Criterion(
        "Valuation",
        "Methods unclear",
        "Applied the usual methods correctly",
        "Knew the limits and pitfalls of each method",
    ),
    "ma_lbo": Criterion(
        "M&A and LBO",
        "Could not explain how a deal works",
        "Explained deals and LBOs correctly",
        "Explained the effects on every side of a deal",
    ),
    "market_knowledge": Criterion(
        "Market knowledge",
        "No idea of current markets",
        "Knew current deals and trends",
        "Own, well-founded views on the market",
    ),
    "lbo_mechanics": Criterion(
        "LBO mechanics",
        "Could not explain how an LBO works",
        "Explained debt, cash flow and returns correctly",
        "Explained every lever of the returns with ease",
    ),
    "returns_valuation": Criterion(
        "Returns and valuation",
        "IRR and multiples unclear",
        "Calculated IRR and multiples correctly",
        "Quick estimates; explained the drivers",
    ),
    "deal_process": Criterion(
        "Deal process",
        "Process unclear",
        "Knew the steps from sourcing to exit",
        "Knew the details, including the fund structure",
    ),
    "industry_knowledge": Criterion(
        "Industry knowledge",
        "Little knowledge of the industry",
        "Solid knowledge of the industry",
        "Deep insight and own views",
    ),
    "legal_knowledge": Criterion(
        "Legal knowledge",
        "Gaps in the basics of the relevant law",
        "Solid knowledge of the relevant law",
        "Deep knowledge, including recent cases",
    ),
    "legal_language": Criterion(
        "Legal language",
        "Imprecise",
        "Precise legal language",
        "Precise and still easy to understand",
    ),
    "commercial_awareness": Criterion(
        "Commercial awareness",
        "No sense of the business side",
        "Understood the client's business",
        "Linked law and business with ease",
    ),
    "domain_knowledge": Criterion(
        "Knowledge of the field",
        "Gaps in the basics of the field",
        "Solid knowledge of the field",
        "Deep knowledge, also beyond the basics",
    ),
    "problem_solving": Criterion(
        "Problem solving",
        "Got stuck",
        "Solved the problems step by step",
        "Solved them fast and elegantly",
    ),
    "analytical_thinking": Criterion(
        "Analytical thinking",
        "Jumped to conclusions",
        "Reasoned logically",
        "Reasoned logically and saw the consequences",
    ),
    "application": Criterion(
        "Applying knowledge",
        "Could not apply it to the question",
        "Applied the knowledge to the question",
        "Transferred it to new, unfamiliar questions",
    ),
    # personal fit
    "motivation": Criterion(
        "Motivation",
        "Unclear why this field and firm",
        "Convincing reasons for the field and the firm",
        "Personal, specific and memorable",
    ),
    "story": Criterion(
        "Own story",
        "Unclear or too long",
        "Clear story of the right length",
        "Compelling story that sticks",
    ),
    "behavioural": Criterion(
        "Behavioural examples",
        "Vague examples",
        "Concrete examples with own role and result",
        "Strong examples, with what was learned",
    ),
    "firm_knowledge": Criterion(
        "Knowledge of the firm",
        "Little knowledge of the firm",
        "Knew the firm and its work",
        "Specific insights and good questions",
    ),
    # general impression, every format and track
    "presence": Criterion(
        "Presence",
        "Unprofessional or very nervous",
        "Professional, engaged and confident",
        "Built rapport; came across like a colleague",
    ),
    "communication": Criterion(
        "Communication",
        "Hard to follow",
        "Clear and concise; listened well",
        "Answer first, then details; very easy to follow",
    ),
}

SUB_FEEDBACK: dict[Format, dict[Track, tuple[str, ...]]] = {
    Format.CASE: {
        Track.CONSULTING: (
            "structuring",
            "math",
            "judgement",
            "creativity",
            "synthesis",
            "case_leadership",
        ),
        Track.IB: (
            "model_setup",
            "accuracy",
            "interpretation",
            "commercial_judgement",
            "synthesis",
            "case_leadership",
        ),
        Track.PE: (
            "investment_thesis",
            "value_drivers",
            "risks",
            "returns_math",
            "synthesis",
            "case_leadership",
        ),
        Track.LAW: (
            "issue_spotting",
            "legal_method",
            "legal_assessment",
            "client_advice",
            "synthesis",
            "case_leadership",
        ),
        Track.OTHER: (
            "problem_definition",
            "structuring",
            "analysis",
            "creativity",
            "synthesis",
            "case_leadership",
        ),
    },
    Format.TECHNICAL: {
        Track.CONSULTING: ("mental_math", "market_sizing", "chart_reading", "business_knowledge"),
        Track.IB: ("accounting", "valuation", "ma_lbo", "market_knowledge"),
        Track.PE: ("lbo_mechanics", "returns_valuation", "deal_process", "industry_knowledge"),
        Track.LAW: ("legal_knowledge", "legal_method", "legal_language", "commercial_awareness"),
        Track.OTHER: ("domain_knowledge", "problem_solving", "analytical_thinking", "application"),
    },
    Format.FIT: dict.fromkeys(Track, ("motivation", "story", "behavioural", "firm_knowledge")),
}
# the general impression closes every list
SUB_FEEDBACK = {
    fmt: {track: criteria + SUB_GENERAL for track, criteria in tracks.items()}
    for fmt, tracks in SUB_FEEDBACK.items()
}


@dataclass(frozen=True)
class Status:
    points: int  # FR-27: since the last reset
    suspended_until: datetime | None  # FR-28


def validate_rating(rating: Rating, booking: Booking, existing: list[Rating]) -> list[str]:
    """FR-13, FR-14, FR-26: error messages, [] if valid. Only the two
    participants, one rating per rater and booking, from the start of the
    session until 7 days after its scheduled end; no_show -> all scores None
    and no written feedback, and only if both participants agreed to the
    setup (issue #29); otherwise punctuality, engagement and preparation whole numbers 1-5
    and performance 1.0-5.0 with at most one decimal (issue #58, mean of the sheet)."""
    errors = []
    owner, booker = booking.slot.owner_id, booking.booker_id

    if rating.booking_id != booking.booking_id:
        errors.append("Rating does not belong to this booking.")

    # A broken booking (owner = booker) would allow a self-rating
    if owner == booker:
        errors.append("Invalid booking: owner and booker are the same student.")

    # FR-14: only the two participants, and only about each other [assumption]
    if rating.rater_id not in (owner, booker):
        errors.append("Only the two participants may rate this session.")
    elif rating.rated_id != (booker if rating.rater_id == owner else owner):
        errors.append("A participant may only rate the other participant.")

    # From the start of the session, because mock interviews often end early
    # (CS 1, 25.11.2026); until 7 days after the scheduled end, boundary
    # included [assumption]
    end = booking.slot.start + booking.slot.duration
    if rating.submitted < booking.slot.start:
        errors.append("The session can only be rated once it has started.")
    elif rating.no_show and rating.submitted < booking.slot.start + NO_SHOW_DELAY:
        # Someone who is a few minutes late is not a no-show (review of PR #12)
        errors.append("A no-show can only be reported 15 minutes after the start.")
    elif rating.submitted > end + RATING_WINDOW:
        errors.append("The rating period of 7 days has expired.")

    # FR-14: one rating per rater and booking
    if any(r.booking_id == booking.booking_id and r.rater_id == rating.rater_id for r in existing):
        errors.append("This session has already been rated by this student.")

    # FR-26: no-show -> no scores and no written feedback (decided by BWL 3;
    # whitespace only counts as empty); FR-13: otherwise punctuality, engagement and
    # preparation whole numbers 1-5, performance 1.0-5.0 with one decimal (issue #58)
    values = [getattr(rating, f) for f in SCORE_FIELDS]
    if rating.no_show:
        # feedback may be None when mapped from a NULL column; counts as empty
        if any(v is not None for v in values) or (rating.feedback or "").strip():
            errors.append("A no-show rating must not contain scores or written feedback.")
        # Issue #29 (A12 in the threat model): without a setup both agreed to,
        # someone could book shortly before the start, agree to nothing and
        # report the other as a no-show. The video-call part of this rule needs
        # the app's settings and stays in the app (ratings.no_show_allowed).
        if not {owner, booker} <= set(booking.agreed):
            errors.append(NO_SHOW_NEEDS_AGREED_SETUP)
    # Issue #58: performance is the mean of the feedback sheet (performance_of), a number
    # 1.0-5.0 with one decimal; old ratings have whole numbers. The three public scores
    # stay whole numbers. Until #53 (CS 2) the app takes a whole number only, so a missing
    # or whole performance outside 1-5 keeps the old message; the new one would promise
    # decimals the form does not have yet (review of #64 by CS 1).
    elif (
        rating.performance is None
        or (isinstance(rating.performance, int) and not _is_score(rating.performance))
        or not all(_is_score(getattr(rating, f)) for f in PUBLIC_SCORES)
    ):
        errors.append(SCORES_INVALID)
    elif not _is_performance(rating.performance):
        errors.append(PERFORMANCE_INVALID)

    return errors


def _is_score(value) -> bool:
    # bool is a subclass of int in Python; True must not count as 1.
    return isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= 5


def _is_performance(value) -> bool:
    # Issue #58: 1.0-5.0 with at most one decimal, as performance_of gives it; also a whole
    # number (old ratings). One decimal: ten times the value is a whole number; for every
    # value 1.0-5.0 that performance_of can give (tenths / 10), this holds exactly as a float.
    if isinstance(value, bool) or not isinstance(value, int | float):
        return False
    # the range first: it also refuses NaN, +-inf and a huge int without converting it to a
    # float (math.isfinite(10**400) raised OverflowError, a 500; review of #64 by CS 1)
    if not 1 <= value <= 5:
        return False
    return value * 10 == round(value * 10)


def performance_of(points: dict[str, dict] | None) -> float | None:
    """FR-13, FR-16, issue #58: the performance of a rating, the mean of the scores given in
    the feedback sheet, rounded half up to one decimal (3.25 -> 3.3); None if no criterion
    has a score or a score is broken. Every score counts the same, the general impression
    too. `points` has the form of validate_sub_feedback; call it after that check returned
    []. A sheet or an entry that is not a dict gives None too (review of #64 by CS 1)."""
    if points is None:
        return None
    if not isinstance(points, dict) or not all(isinstance(e, dict) for e in points.values()):
        return None
    given = [e.get("score") for e in points.values() if e.get("score") is not None]
    # a broken score (True, text, outside 1-5) gives no performance, not a wrong mean of the
    # rest; validate_sub_feedback reports it
    if not given or not all(_is_score(s) for s in given):
        return None
    # Not round(): round(3.25, 1) is 3.2 in Python (half to even, binary floats). The scores
    # are whole numbers, so half up works exactly in whole tenths: 13 / 4 -> 33 -> 3.3.
    total, n = sum(given), len(given)
    tenths = (20 * total + n) // (2 * n)
    return tenths / 10


def scores(received: list[Rating]) -> dict[str, float] | None:
    """FR-15: averages of punctuality, engagement and preparation;
    None while fewer than 3 ratings with scores exist."""
    with_scores = [r for r in received if _has_scores(r)]
    if len(with_scores) < MIN_RATINGS_FOR_SCORES:
        return None
    # performance stays private (FR-16) and is not part of the public scores
    return {
        field: sum(getattr(r, field) for r in with_scores) / len(with_scores)
        for field in PUBLIC_SCORES
    }


def ratings_with_scores(received: list[Rating]) -> int:
    """FR-15, issue #29: how many of the received ratings scores() averages,
    for «from N ratings» next to the scores. Same rule as scores(), so the
    number always matches the averages; scores() shows them from
    MIN_RATINGS_FOR_SCORES on."""
    return sum(1 for r in received if _has_scores(r))


def _has_scores(rating: Rating) -> bool:
    # "Rating with scores" = not a no-show AND all three public scores are
    # whole numbers 1-5 (same check as validate_rating); an incomplete or
    # unchecked rating (e.g. from a migration) is skipped instead of crashing
    # or distorting the average. The one rule for scores() and
    # ratings_with_scores(), so «from N ratings» cannot drift (issue #29).
    return not rating.no_show and all(_is_score(getattr(rating, f)) for f in PUBLIC_SCORES)


def validate_sub_feedback(
    no_show: bool,
    track: Track | str | None,
    points: dict[str, dict] | None,
    *,
    slot_format: Format | str,
    require_score: bool = False,
) -> list[str]:
    """FR-13, issue #36: error messages for the sub-feedback of a rating, [] if valid.
    `points` maps criteria of SUB_FEEDBACK[slot_format][track] to {"score": 1-5, "comment":
    text}; each part is optional (missing or None), but a criterion that is sent has a score or
    a visible comment; a comment has at most SUB_COMMENT_MAX characters (the app strips blanks
    and turns CRLF into LF first, a CRLF counts as one) and no control characters except line
    breaks and tabs (a lone CR is refused). Personal fit needs no track,
    its criteria are the same for all. A no-show
    has no sub-feedback; points need a track; every criterion must belong to the chosen track
    and to the format of the session. Whether the track is one of the rated student's is the
    app's check (domain/ does not know the profiles). Like performance, it is shown only to the
    rated student (FR-16) and is not part of the public scores.

    `slot_format` (the slot's format) is required: without it criteria of all formats could
    be mixed (review of PR #42 by CS 2). Format and track may also come as their text values.

    `require_score` (issue #58): without a no-show at least one criterion needs a score, since
    the performance is their mean (performance_of). Off by default only for the transition:
    the app's form and tests still send ratings without a sheet; CS 2 turns it on in #53, and
    then it can become the rule (switch removed)."""
    if points is None:
        points = {}
    if not isinstance(points, dict):
        return ["The feedback per track could not be read."]
    if no_show:
        return ["A no-show rating has no feedback per track."] if track or points else []
    if not points:  # nothing to check, before track and format are read (review of PR #42)
        return [SUB_SCORE_REQUIRED] if require_score else []
    if not track and slot_format in (Format.FIT, Format.FIT.value):
        track = Track.OTHER  # personal fit: the same criteria for every track (review)
    if not track:  # None, or "" from a form without a choice
        return ["Choose the track the feedback is for."]
    try:
        allowed = SUB_FEEDBACK[Format(slot_format)][Track(track)]
    except ValueError:  # an unknown track or format: its own message, not a crash
        return ["The track or the format of this session is unknown."]
    errors = []
    if any(key not in allowed for key in points):
        # same text as the app's stand-in (rules.sub_feedback_errors), so it is shown once
        errors.append("This feedback point does not belong to the chosen track.")
    entries = points.values()
    if not all(isinstance(e, dict) and set(e) <= {"score", "comment"} for e in entries):
        errors.append("The feedback per point could not be read.")
        return errors
    # same 1-5 rule as the four scores; None means "no score", e.g. only a comment
    if any(not _is_score(e["score"]) for e in entries if e.get("score") is not None):
        errors.append("Each feedback point has a score from 1 to 5.")
    # None means "no comment", like a score of None (a form may always send both keys)
    comments = [e["comment"] for e in entries if e.get("comment") is not None]
    if any(not isinstance(c, str) for c in comments):
        errors.append("The feedback per point could not be read.")
        return errors
    # a Windows line break (\r\n) is one line break, as in the text field of the page
    comments = [c.replace("\r\n", "\n") for c in comments]
    if any(len(c) > SUB_COMMENT_MAX for c in comments):
        errors.append(f"A comment has at most {SUB_COMMENT_MAX} characters.")
    if any(_hidden_control(c) for c in comments):
        errors.append("A comment may not contain control characters.")
    if any(e.get("score") is None and not _visible(e.get("comment") or "") for e in entries):
        errors.append("Give a score or a comment for each feedback point you send.")
    if require_score and all(e.get("score") is None for e in entries):
        errors.append(SUB_SCORE_REQUIRED)  # only comments: no performance (issue #58)
    return errors


# Security review of #42: NUL breaks Postgres JSON, other control characters and bidi
# overrides can hide or turn text around; line breaks and tabs are fine in a comment. \r\n
# (Windows) is turned into \n before; a lone \r stays refused, it can overwrite the line.
_BIDI = set("\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069")


def _hidden_control(text: str) -> bool:
    return any(
        (unicodedata.category(ch) == "Cc" and ch not in "\n\t") or ch in _BIDI for ch in text
    )


def _visible(text: str) -> bool:
    # a comment of only blanks or invisible characters (zero-width space, Hangul filler, ...)
    # counts as empty; emoji with a zero-width joiner still have visible characters
    return any(
        not ch.isspace() and unicodedata.category(ch) != "Cf" and ch != "\u3164" for ch in text
    )


def point_from_rating(rating: Rating, booking: Booking) -> Point | None:
    """FR-26: no_show -> a NO_SHOW point for the rated student, dated at the
    start of the slot (CS 1, 25.11.2026), not at the time of the rating."""
    if rating.booking_id != booking.booking_id:
        # Otherwise the point would get the booking of one session and the
        # date of another one (code review, 28.11.2026).
        raise ValueError("point_from_rating() expects the booking of the rating.")
    if not rating.no_show:
        return None
    # A late rating must not shift the point and with it a suspension.
    return Point(
        student_id=rating.rated_id,
        reason=Reason.NO_SHOW,
        booking_id=rating.booking_id,
        at=booking.slot.start,
    )


def mutual_no_shows(ratings: list[Rating]) -> set[int]:
    """Bookings in which both participants reported each other as a no-show.
    This can happen honestly (e.g. they missed each other at an in-person
    meeting without an exact meeting point), or one of them is lying; the
    system cannot tell. Pass the result to status(), which applies option D
    (PR #12). Needs the ratings of BOTH participants of each booking.
    A no-show report against a student who rated the session normally is not
    treated as mutual: the reported student gets the 2 points (residual risk,
    decided by BWL 3; a free case there would let a real no-show escape by
    rating normally afterwards)."""
    # Mutual means: A reported B AND B reported A in the same booking. Two
    # reporters alone are not enough, an invalid report of an outsider would
    # otherwise turn a real no-show into a free case (code review, 29.11.2026).
    reports: dict[int, set[tuple[int, int]]] = {}  # booking -> {(rater, rated)}
    for r in ratings:
        if r.no_show and r.rater_id != r.rated_id:
            reports.setdefault(r.booking_id, set()).add((r.rater_id, r.rated_id))
    return {
        booking_id
        for booking_id, pairs in reports.items()
        if any((rated, rater) in pairs for rater, rated in pairs)
    }


def status(
    points: list[Point],
    now: datetime,
    *,
    mutual_no_show_bookings: set[int] | frozenset[int],
) -> Status:
    """FR-28, FR-30: add up the points in time order; more than 3 ->
    suspended for 120 days from that moment (Session 2); when the
    suspension ends, or after 120 days without a new point, the points go
    back to 0 (expiry proposed by CS 1 in PR #12, built by BWL 3; the FR-30
    wording needs the group's OK). Exactly 120 days after the last point the
    points are gone, like at the end of a suspension. A free mutual no-show
    and a point during a suspension are not a new point.

    Mutual no-shows (option D, decided after consultation in the group,
    PR #12): a no-show point of a booking in `mutual_no_show_bookings`
    (see mutual_no_shows) is free if it is the student's first mutual
    no-show within 120 days; every further one within these 120 days counts
    normally (2 points). Both participants use up their free case, also the
    honest one, because the system cannot tell who is lying. The 120 days are
    measured from the start of the slot (Point.at) and start again more
    than 120 days after the last free case. `mutual_no_show_bookings` is
    required, so a forgotten argument fails instead of counting wrongly."""
    # The caller must pass the points of ONE student only; mixing two students
    # would add up their points and suspend someone wrongly.
    if len({p.student_id for p in points}) > 1:
        raise ValueError("status() expects the points of one student only.")

    total = 0
    suspended_until = None
    last_free = None  # start of the slot of the last free mutual no-show
    last_point = None  # Point.at of the last point that counted (FR-30 expiry)

    # The same point stored twice (e.g. double submit) counts once; only exact
    # duplicates are removed, two real points always differ. Sorting by booking
    # and reason as well keeps the result deterministic for equal time stamps.
    # [assumption] points after `now` do not count yet. Free mutual no-shows
    # are skipped here instead of deleting the stored points (no hard delete,
    # ADR-0003), so a later second report lifts a suspension on the next call.
    counted = {p for p in points if p.at <= now}
    for point in sorted(counted, key=lambda p: (p.at, p.booking_id, p.reason.value)):
        if suspended_until is not None:
            if point.at < suspended_until:
                # Decided by BWL 3: points during a suspension are ignored;
                # they neither count nor extend the suspension.
                continue
            # FR-30: the suspension ended before this point -> start at 0
            total, suspended_until = 0, None

        # Option D: a mutual no-show is free if there was no free case within
        # the last 120 days ([assumption] exactly 120 days later still counts;
        # the window runs on independently of the reset after a suspension).
        if (
            point.reason is Reason.NO_SHOW
            and point.booking_id in mutual_no_show_bookings
            and (last_free is None or point.at - last_free > MUTUAL_FREE_WINDOW)
        ):
            last_free = point.at
            continue

        # FR-30: 120 days or more without a new point -> the old ones expire
        if last_point is not None and point.at - last_point >= POINTS_EXPIRY:
            total = 0

        total += POINTS[point.reason]
        last_point = point.at
        if total > MAX_POINTS:
            # FR-28: 120 days from the moment the limit is exceeded
            suspended_until = point.at + SUSPENSION

    # FR-30: [assumption] the suspension is over exactly at its end date
    if suspended_until is not None and now >= suspended_until:
        total, suspended_until = 0, None

    # FR-30: no running suspension and 120 days without a new point -> 0
    if suspended_until is None and last_point is not None and now - last_point >= POINTS_EXPIRY:
        total = 0

    return Status(points=total, suspended_until=suspended_until)
