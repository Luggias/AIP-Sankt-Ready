"""Tests für domain/ratings_blacklist.py (BWL 3).

Die erwarteten Werte kommen aus den FRs, den Testfällen R-1 bis R-4
(Aufteilung, Abschnitt 5.4), den Entscheiden aus Session 2 und der Review von
PR #12, nicht aus dem Code. Annahmen sind mit [assumption] markiert.
Alle Zeiten sind aware UTC (domain.testing.utc), Beschluss aus Session 1.
"""

from datetime import timedelta

import pytest

from domain.ratings_blacklist import (
    NO_SHOW_NEEDS_AGREED_SETUP,
    PERFORMANCE_INVALID,
    SUB_COMMENT_MAX,
    SUB_CRITERIA,
    SUB_FEEDBACK,
    SUB_GENERAL,
    SUB_SCALE,
    SUB_SCORE_REQUIRED,
    SUB_SCORES,
    Status,
    _is_performance,
    mutual_no_shows,
    performance_of,
    point_from_rating,
    ratings_with_scores,
    scores,
    status,
    validate_rating,
    validate_sub_feedback,
)
from domain.testing import utc
from domain.types import POINTS, Booking, Format, Point, Rating, Reason, Slot, Track

# Gemeinsame Testdaten: Student 1 besitzt den Slot, Student 2 hat ihn gebucht,
# Student 3 ist unbeteiligt. Session 10.12.2026 13:00-14:00 UTC (14:00 in St. Gallen).
OWNER, BOOKER, OUTSIDER = 1, 2, 3
START = utc(2026, 12, 10, 13)
END = START + timedelta(hours=1)
SLOT = Slot(
    slot_id=10,
    owner_id=OWNER,
    start=START,
    duration=timedelta(hours=1),
    format=Format.TECHNICAL,
    online=True,
    booked=True,
)
BOOKING = Booking(
    booking_id=100,
    slot=SLOT,
    booker_id=BOOKER,
    agreed=frozenset({OWNER, BOOKER}),
    booked_at=utc(2026, 12, 1, 9),
)


def rating(
    rater=BOOKER,
    rated=OWNER,
    submitted=END + timedelta(days=1),
    booking_id=100,
    no_show=False,
    p=4,
    e=4,
    pr=4,
    perf=4,
):
    """Bewertung mit vier Scores; bei no_show=True ohne Scores."""
    if no_show:
        return Rating(booking_id, rater, rated, submitted, no_show=True)
    return Rating(
        booking_id,
        rater,
        rated,
        submitted,
        punctuality=p,
        engagement=e,
        preparation=pr,
        performance=perf,
    )


# --- validate_rating: FR-13, FR-14, FR-26 ----------------------------------


def test_fr14_valid_rating_has_no_errors():
    assert validate_rating(rating(), BOOKING, []) == []


def test_fr14_owner_may_rate_booker():
    assert validate_rating(rating(rater=OWNER, rated=BOOKER), BOOKING, []) == []


def test_r4_fr14_rating_8_days_after_end():
    """R-4: Bewertung 8 Tage nach Ende -> genau eine Fehlermeldung."""
    late = rating(submitted=END + timedelta(days=8))
    assert len(validate_rating(late, BOOKING, [])) == 1


def test_r4_fr14_second_rating_same_rater_same_booking():
    """R-4: zweite Bewertung derselben Person für dieselbe Buchung ->
    genau eine Fehlermeldung."""
    first = rating()
    second = rating(submitted=END + timedelta(days=2))
    assert len(validate_rating(second, BOOKING, [first])) == 1


def test_fr14_exactly_7_days_after_end_is_valid():
    """[assumption] "within 7 days" schliesst die Grenze ein."""
    assert validate_rating(rating(submitted=END + timedelta(days=7)), BOOKING, []) == []


def test_fr14_one_minute_after_7_days_is_invalid():
    late = rating(submitted=END + timedelta(days=7, minutes=1))
    assert validate_rating(late, BOOKING, []) != []


def test_fr13_rating_exactly_at_start_is_valid():
    """Entscheid CS 1 (Review PR #12): Bewerten ab dem Beginn der Session,
    weil Mock-Interviews oft früher fertig sind."""
    assert validate_rating(rating(submitted=START), BOOKING, []) == []


def test_fr13_rating_one_minute_before_start_is_invalid():
    early = rating(submitted=START - timedelta(minutes=1))
    assert validate_rating(early, BOOKING, []) != []


def test_fr13_rating_during_session_is_valid():
    assert validate_rating(rating(submitted=START + timedelta(minutes=30)), BOOKING, []) == []


def test_fr13_rating_exactly_at_end_is_valid():
    assert validate_rating(rating(submitted=END), BOOKING, []) == []


def test_fr14_outsider_may_not_rate():
    assert validate_rating(rating(rater=OUTSIDER, rated=OWNER), BOOKING, []) != []


def test_fr14_rated_must_be_the_other_participant():
    """[assumption] Selbstbewertung und Bewertung Dritter sind ungültig."""
    assert validate_rating(rating(rater=BOOKER, rated=BOOKER), BOOKING, []) != []
    assert validate_rating(rating(rater=BOOKER, rated=OUTSIDER), BOOKING, []) != []


def test_fr14_rating_for_other_booking_is_invalid():
    assert validate_rating(rating(booking_id=999), BOOKING, []) != []


def test_fr14_other_participants_rating_does_not_block():
    """Die andere Person hat schon bewertet: das zählt nicht als Duplikat."""
    other = rating(rater=OWNER, rated=BOOKER)
    assert validate_rating(rating(), BOOKING, [other]) == []


def test_fr14_same_rater_other_booking_does_not_block():
    other_booking = rating(booking_id=200)
    assert validate_rating(rating(), BOOKING, [other_booking]) == []


def test_fr26_no_show_without_scores_is_valid():
    assert validate_rating(rating(no_show=True), BOOKING, []) == []


def test_fr26_no_show_with_a_score_is_invalid():
    bad = Rating(100, BOOKER, OWNER, END + timedelta(days=1), no_show=True, punctuality=3)
    assert validate_rating(bad, BOOKING, []) != []


def test_fr13_missing_score_is_invalid():
    assert validate_rating(rating(perf=None), BOOKING, []) != []


@pytest.mark.parametrize("value", [0, 6, -1])
def test_fr13_score_outside_1_to_5_is_invalid(value):
    assert validate_rating(rating(p=value), BOOKING, []) != []


@pytest.mark.parametrize("value", [True, 3.5, "4"])
def test_fr13_score_must_be_a_whole_number(value):
    """Kaputte Eingabe: True wäre in Python sonst gleich 1."""
    assert validate_rating(rating(p=value), BOOKING, []) != []


@pytest.mark.parametrize("value", [1, 5])
def test_fr13_score_boundaries_1_and_5_are_valid(value):
    assert validate_rating(rating(p=value, e=value, pr=value, perf=value), BOOKING, []) == []


# --- scores: FR-15 ---------------------------------------------------------


def test_r3_fr15_no_show_does_not_count():
    """R-3: 3 erhaltene Bewertungen, davon 1 No-Show -> None."""
    received = [rating(p=5), rating(p=4), rating(no_show=True)]
    assert scores(received) is None


def test_r3_fr15_punctuality_average():
    """R-3: 3 Bewertungen mit Pünktlichkeit 5, 4, 3 -> 4.0."""
    received = [rating(p=5), rating(p=4), rating(p=3)]
    assert scores(received)["punctuality"] == 4.0


def test_fr15_no_ratings_gives_none():
    assert scores([]) is None


def test_fr15_only_three_public_scores():
    """FR-15/FR-16: Performance ist privat und erscheint nicht."""
    received = [rating(), rating(), rating()]
    assert set(scores(received)) == {"punctuality", "engagement", "preparation"}


def test_fr15_averages_all_three_criteria():
    received = [
        rating(p=5, e=2, pr=1),
        rating(p=5, e=3, pr=1),
        rating(p=4, e=4, pr=2),
        rating(no_show=True),
    ]
    result = scores(received)
    assert result["punctuality"] == pytest.approx(14 / 3)
    assert result["engagement"] == pytest.approx(3.0)
    assert result["preparation"] == pytest.approx(4 / 3)


# --- point_from_rating: FR-26 ----------------------------------------------


def test_fr26_no_show_gives_point_for_rated_student():
    """Entscheid CS 1 (Review PR #12): der Punkt zählt ab dem Beginn des
    Slots, nicht ab dem Zeitpunkt der Bewertung."""
    assert point_from_rating(rating(no_show=True), BOOKING) == Point(
        student_id=OWNER, reason=Reason.NO_SHOW, booking_id=100, at=START
    )


def test_fr26_late_rating_does_not_shift_the_point():
    """Wer erst nach 6 Tagen bewertet, verschiebt weder Punkt noch Sperre."""
    late = rating(no_show=True, submitted=END + timedelta(days=6))
    assert point_from_rating(late, BOOKING).at == START


def test_fr26_no_show_is_worth_2_points():
    assert POINTS[point_from_rating(rating(no_show=True), BOOKING).reason] == 2


def test_fr26_normal_rating_gives_no_point():
    assert point_from_rating(rating(), BOOKING) is None


# --- status: FR-28, FR-29, FR-30 -------------------------------------------


def at(day, month, year=2026):
    return utc(year, month, day, 12)


def late(when, booking_id=1):
    return Point(OWNER, Reason.LATE_CANCELLATION, booking_id, when)


def no_show(when, booking_id=2):
    return Point(OWNER, Reason.NO_SHOW, booking_id, when)


R1_POINTS = [late(at(1, 11)), no_show(at(5, 11))]
R1_FOURTH = late(at(10, 11), booking_id=3)
SUSPENDED_UNTIL = at(10, 3, 2027)  # 10.11.2026 + 120 Tage
NONE = frozenset()  # keine gegenseitigen No-Shows


def test_fr28_no_points():
    assert status([], at(1, 11), mutual_no_show_bookings=NONE) == Status(0, None)


def test_r1_fr28_three_points_not_suspended():
    """R-1: späte Absage 1.11. (1), No-Show 5.11. (2), now 6.11.
    -> 3 Punkte, nicht gesperrt."""
    assert status(R1_POINTS, at(6, 11), mutual_no_show_bookings=NONE) == Status(3, None)


def test_r1_fr28_fourth_point_suspends_120_days():
    """R-1: zusätzlich späte Absage 10.11., now 10.11.
    -> 4 Punkte, gesperrt bis 10.3.2027 (120 Tage, Session 2)."""
    assert status(R1_POINTS + [R1_FOURTH], at(10, 11), mutual_no_show_bookings=NONE) == Status(
        4, SUSPENDED_UNTIL
    )


def test_r2_fr30_points_reset_after_suspension():
    """R-2: Punkte wie R-1, now 11.3.2027 -> 0 Punkte, nicht gesperrt."""
    assert status(R1_POINTS + [R1_FOURTH], at(11, 3, 2027), mutual_no_show_bookings=NONE) == Status(
        0, None
    )


def test_fr28_order_of_input_does_not_matter():
    shuffled = [R1_FOURTH, R1_POINTS[1], R1_POINTS[0]]
    assert status(shuffled, at(10, 11), mutual_no_show_bookings=NONE) == Status(4, SUSPENDED_UNTIL)


def test_fr28_future_points_are_ignored():
    """[assumption] Punkte nach `now` zählen noch nicht."""
    assert status(R1_POINTS + [R1_FOURTH], at(9, 11), mutual_no_show_bookings=NONE) == Status(
        3, None
    )


def test_fr28_still_suspended_one_minute_before_end():
    now = SUSPENDED_UNTIL - timedelta(minutes=1)
    assert status(R1_POINTS + [R1_FOURTH], now, mutual_no_show_bookings=NONE) == Status(
        4, SUSPENDED_UNTIL
    )


def test_fr30_suspension_ends_exactly_at_end_date():
    """[assumption] Genau am Enddatum ist die Sperre vorbei."""
    assert status(R1_POINTS + [R1_FOURTH], SUSPENDED_UNTIL, mutual_no_show_bookings=NONE) == Status(
        0, None
    )


def test_fr30_point_exactly_at_the_end_of_a_suspension_counts_again():
    """Review CS 1, zweite Runde: Wie am Ende von status ist die Sperre genau
    am Enddatum vorbei; ein Punkt in diesem Moment zählt schon nach dem Reset
    (fängt `<=` statt `<` bei der Prüfung der Sperre)."""
    points = R1_POINTS + [R1_FOURTH, late(SUSPENDED_UNTIL, booking_id=5)]
    assert status(
        points, SUSPENDED_UNTIL + timedelta(days=1), mutual_no_show_bookings=NONE
    ) == Status(1, None)


def test_fr28_point_during_suspension_is_ignored():
    """Entscheid BWL 3: massgeblich ist der Moment, in dem 3 Punkte
    überschritten werden; ab dort 120 Tage Sperre, danach 0. Punkte, die
    während der Sperre dazukommen, zählen nicht und verlängern nichts."""
    points = R1_POINTS + [R1_FOURTH, no_show(at(1, 12), booking_id=4)]
    assert status(points, at(2, 12), mutual_no_show_bookings=NONE) == Status(4, SUSPENDED_UNTIL)
    assert status(points, at(11, 3, 2027), mutual_no_show_bookings=NONE) == Status(0, None)


def test_fr30_points_count_again_after_reset():
    points = R1_POINTS + [R1_FOURTH, no_show(at(1, 4, 2027), booking_id=4)]
    assert status(points, at(2, 4, 2027), mutual_no_show_bookings=NONE) == Status(2, None)


def test_fr28_second_suspension_after_reset():
    points = R1_POINTS + [
        R1_FOURTH,
        no_show(at(1, 4, 2027), booking_id=4),
        no_show(at(5, 4, 2027), booking_id=5),
    ]
    assert status(points, at(5, 4, 2027), mutual_no_show_bookings=NONE) == Status(4, at(3, 8, 2027))


def test_fr28_suspension_is_120_days_not_4_months():
    """Session 2: 120 Tage. Ab 1.12.2026 endet die Sperre am 31.3.2027;
    mit 4 Kalendermonaten wäre es der 1.4.2027."""
    points = [no_show(at(30, 11)), no_show(at(1, 12), booking_id=3)]
    assert status(points, at(1, 12), mutual_no_show_bookings=NONE) == Status(4, at(31, 3, 2027))


# --- Sonderfälle aus der eigenen Prüfung (D1, D2, B1, A3, A6) --------------


def test_fr28_d1_duplicate_point_counts_once():
    """D1: derselbe No-Show doppelt gespeichert (z.B. Doppelklick) ->
    nur einmal zählen: 1 + 2 = 3 Punkte, nicht gesperrt."""
    dup = no_show(at(5, 11))
    assert status([late(at(1, 11)), dup, dup], at(6, 11), mutual_no_show_bookings=NONE) == Status(
        3, None
    )


def test_fr28_d2_points_of_two_students_raise():
    """D2: Punkte zweier Studierender in einer Liste -> klarer Fehler
    statt einer falschen Sperre."""
    mixed = [no_show(at(1, 11)), Point(9, Reason.NO_SHOW, 7, at(2, 11))]
    with pytest.raises(ValueError):
        status(mixed, at(3, 11), mutual_no_show_bookings=NONE)


def test_fr15_b1_rating_without_scores_is_not_counted():
    """B1: Bewertung ohne No-Show, aber mit fehlendem Score -> zählt nicht
    als "rating with scores" und führt nicht zum Absturz."""
    broken = Rating(
        100, BOOKER, OWNER, END, punctuality=None, engagement=4, preparation=4, performance=4
    )
    assert scores([rating(), rating(), broken]) is None
    result = scores([rating(p=5), rating(p=4), rating(p=3), broken])
    assert result["punctuality"] == 4.0


def test_fr14_a3_owner_equals_booker_is_invalid():
    """A3: kaputte Buchung (Besitzer = buchende Person) -> Selbstbewertung
    wird abgelehnt."""
    self_slot = Slot(11, 5, START, timedelta(hours=1), Format.TECHNICAL, True, True)
    self_booking = Booking(101, self_slot, 5, frozenset({5}), utc(2026, 12, 1, 9))
    bad = rating(rater=5, rated=5, booking_id=101)
    assert validate_rating(bad, self_booking, []) != []


def test_fr26_a6_no_show_with_feedback_is_invalid():
    """A6, Entscheid BWL 3: No-Show ohne Freitext."""
    bad = Rating(
        100, BOOKER, OWNER, END + timedelta(days=1), no_show=True, feedback="ist nicht erschienen"
    )
    assert validate_rating(bad, BOOKING, []) != []


def test_fr26_a6_no_show_with_blank_feedback_is_valid():
    blank = Rating(100, BOOKER, OWNER, END + timedelta(days=1), no_show=True, feedback="   ")
    assert validate_rating(blank, BOOKING, []) == []


# --- Missbrauch von No-Shows (Kommentar CS 2 auf PR #12, Varianten 1 und 2) --


def test_fr26_no_show_exactly_15_minutes_after_start_is_valid():
    """Variante 2: ein No-Show erst ab 15 Minuten nach Beginn."""
    r = rating(no_show=True, submitted=START + timedelta(minutes=15))
    assert validate_rating(r, BOOKING, []) == []


def test_fr26_no_show_14_minutes_after_start_is_invalid():
    """Variante 2: wer kurz zu spät ist, ist noch kein No-Show."""
    r = rating(no_show=True, submitted=START + timedelta(minutes=14))
    assert len(validate_rating(r, BOOKING, [])) == 1


def test_fr26_no_show_before_start_gives_one_error():
    r = rating(no_show=True, submitted=START - timedelta(minutes=1))
    assert len(validate_rating(r, BOOKING, [])) == 1


def test_fr13_normal_rating_still_allowed_from_start():
    """Die 15 Minuten gelten nur für No-Shows, nicht für normale Bewertungen."""
    assert validate_rating(rating(submitted=START + timedelta(minutes=5)), BOOKING, []) == []


def test_fr26_mutual_no_shows_found():
    """Variante 1: beide melden sich gegenseitig als No-Show."""
    both = [
        rating(rater=BOOKER, rated=OWNER, no_show=True),
        rating(rater=OWNER, rated=BOOKER, no_show=True),
    ]
    assert mutual_no_shows(both) == {100}


def test_fr26_single_no_show_is_not_mutual():
    """Eine No-Show-Meldung allein ist nicht widersprüchlich."""
    assert mutual_no_shows([rating(no_show=True)]) == set()


def test_fr26_no_show_against_a_normal_rating_is_not_mutual():
    """Restrisiko, Entscheid BWL 3 (#2 zurückgenommen): B hat die Session
    normal bewertet, A meldet B als No-Show. Das ist kein Freifall, B bekommt
    die 2 Punkte. Ein Freifall hier liesse eine Person, die wirklich fehlte,
    entkommen, indem sie hinterher normal bewertet; eine falsche Meldung allein
    (2 Punkte) sperrt niemanden."""
    ratings = [
        rating(rater=BOOKER, rated=OWNER, submitted=START + timedelta(minutes=10)),
        rating(rater=OWNER, rated=BOOKER, no_show=True, submitted=START + timedelta(minutes=15)),
    ]
    assert mutual_no_shows(ratings) == set()


def test_fr26_mutual_no_shows_per_booking():
    ratings = [
        rating(rater=BOOKER, rated=OWNER, no_show=True),
        rating(rater=OWNER, rated=BOOKER, no_show=True),
        rating(rater=BOOKER, rated=OWNER, no_show=True, booking_id=200),
    ]
    assert mutual_no_shows(ratings) == {100}


def test_fr28_mutual_no_show_gives_no_points():
    """Option D: wie R-1, aber der No-Show vom 5.11. (Buchung 2) wurde
    gegenseitig gemeldet und ist der erste in 120 Tagen -> frei:
    1 + 1 = 2 Punkte, nicht gesperrt."""
    points = R1_POINTS + [R1_FOURTH]
    assert status(points, at(10, 11), mutual_no_show_bookings={2}) == Status(2, None)


def test_fr28_mutual_report_later_lifts_the_suspension():
    """Kommt die zweite Meldung erst später, ist die Sperre beim nächsten
    Aufruf aufgehoben (status rechnet immer neu aus den Daten)."""
    points = R1_POINTS + [R1_FOURTH]
    assert status(points, at(11, 11), mutual_no_show_bookings=NONE) == Status(4, SUSPENDED_UNTIL)
    assert status(points, at(11, 11), mutual_no_show_bookings={2}) == Status(2, None)


def test_fr28_mutual_set_does_not_void_late_cancellations():
    """Nur No-Show-Punkte fallen weg, eine späte Absage zählt weiter."""
    assert status(R1_POINTS, at(6, 11), mutual_no_show_bookings={1, 2}) == Status(1, None)


# --- Option D: einmal frei pro 120 Tage (Entscheid nach Rücksprache, PR #12) --


def mutual(when, booking_id, student=OWNER):
    """No-Show-Punkt einer gegenseitig gemeldeten Buchung."""
    return Point(student, Reason.NO_SHOW, booking_id, when)


def test_fr28_d_first_mutual_no_show_is_free():
    assert status([mutual(at(1, 11), 2)], at(2, 11), mutual_no_show_bookings={2}) == Status(0, None)


def test_fr28_d_second_mutual_within_120_days_gives_2_points():
    """Dieselbe Person hat innerhalb von 120 Tagen eine zweite gegenseitige
    Meldung: 2 Punkte."""
    points = [mutual(at(1, 11), 2), mutual(at(1, 12), 4)]
    assert status(points, at(2, 12), mutual_no_show_bookings={2, 4}) == Status(2, None)


def test_fr28_d_free_again_after_more_than_120_days():
    """Liegt die freie Meldung mehr als 120 Tage zurück, ist die nächste
    wieder frei: 1.11.2026 -> 2.3.2027 (121 Tage)."""
    points = [mutual(at(1, 11), 2), mutual(at(2, 3, 2027), 4)]
    assert status(points, at(3, 3, 2027), mutual_no_show_bookings={2, 4}) == Status(0, None)


def test_fr28_d_exactly_120_days_still_counts():
    """[assumption] «mehr als 120 Tage»: genau 120 Tage danach (1.3.2027)
    zählt die Meldung noch."""
    points = [mutual(at(1, 11), 2), mutual(at(1, 3, 2027), 4)]
    assert status(points, at(2, 3, 2027), mutual_no_show_bookings={2, 4}) == Status(2, None)


def test_fr28_d_free_case_applies_to_both_participants():
    """Das System weiss nicht, wer lügt: Der Freifall gilt für beide, auch
    die ehrliche Person verbraucht ihn. Student 1 und 2 melden sich bei
    Buchung 2 gegenseitig; danach hat jeder eine weitere gegenseitige Meldung."""
    for student in (OWNER, BOOKER):
        points = [mutual(at(1, 11), 2, student), mutual(at(1, 12), 4 + student, student)]
        mutuals = {2, 4 + student}
        assert status(points[:1], at(2, 11), mutual_no_show_bookings=mutuals) == Status(0, None)
        assert status(points, at(2, 12), mutual_no_show_bookings=mutuals) == Status(2, None)


def test_fr28_d_window_measured_from_slot_start():
    """Gemessen wird ab Beginn des Slots, wie bei point_from_rating: Die
    Slots liegen 121 Tage auseinander, die Meldungen (7.11. und 2.3.2027,
    15 Minuten nach Beginn) nur 115 Tage. Nur wenn ab dem Beginn des Slots
    gemessen wird, ist auch die zweite frei (Review CS 2, dritte Runde)."""
    first_slot = Slot(20, OWNER, at(1, 11), timedelta(hours=1), Format.TECHNICAL, True, True)
    second_slot = Slot(21, OWNER, at(2, 3, 2027), timedelta(hours=1), Format.TECHNICAL, True, True)
    first = Booking(200, first_slot, BOOKER, frozenset(), at(20, 10))
    second = Booking(201, second_slot, BOOKER, frozenset(), at(20, 2, 2027))
    reports = [
        rating(rater=BOOKER, rated=OWNER, no_show=True, booking_id=200, submitted=at(7, 11)),
        rating(
            rater=BOOKER,
            rated=OWNER,
            no_show=True,
            booking_id=201,
            submitted=at(2, 3, 2027) + timedelta(minutes=15),
        ),
    ]
    points = [point_from_rating(reports[0], first), point_from_rating(reports[1], second)]
    assert [p.at for p in points] == [at(1, 11), at(2, 3, 2027)]
    assert status(points, at(3, 3, 2027), mutual_no_show_bookings={200, 201}) == Status(0, None)


def test_fr28_d_third_trick_suspends():
    """Wiederholter Trick: frei, 2 Punkte, 4 Punkte -> gesperrt (bis 15.12. + 120 Tage)."""
    points = [mutual(at(1, 11), 2), mutual(at(1, 12), 4), mutual(at(15, 12), 5)]
    assert status(points, at(15, 12), mutual_no_show_bookings={2, 4, 5}) == Status(
        4, at(14, 4, 2027)
    )


def test_fr28_d_mutual_argument_is_required():
    """Review CS 2, Punkt 2: kein Default. Wer das Argument vergisst, bekommt
    sofort einen Fehler, statt dass gegenseitige No-Shows still voll zählen."""
    with pytest.raises(TypeError):
        status(R1_POINTS, at(6, 11))


def test_fr28_d_mutual_no_show_during_suspension_does_not_use_free_case():
    """Review CS 2 und CS 1: Ein gegenseitiger No-Show während einer Sperre
    wird übersprungen und verbraucht den Freifall nicht.
    Freifall 1.11.2026; Sperre ab 1.2.2027 (4 Punkte) bis 1.6.2027;
    gegenseitiger No-Show am 15.3.2027 in der Sperre (134 Tage nach dem
    Freifall, wäre also frei, wenn er geprüft würde); gegenseitiger No-Show am
    2.6.2027 nach der Sperre -> frei, weil der letzte Freifall der vom 1.11.
    ist. Würde die Prüfung für Option D vor der Prüfung der Sperre stehen,
    verbrauchte der 15.3. den Freifall und der 2.6. gäbe 2 Punkte."""
    points = [
        mutual(at(1, 11), 2),
        no_show(at(20, 1, 2027), booking_id=3),
        late(at(25, 1, 2027), booking_id=4),
        late(at(1, 2, 2027), booking_id=5),
        mutual(at(15, 3, 2027), 6),
        mutual(at(2, 6, 2027), 7),
    ]
    mutuals = {2, 6, 7}
    assert status(points[:4], at(1, 2, 2027), mutual_no_show_bookings=mutuals) == Status(
        4, at(1, 6, 2027)
    )
    assert status(points, at(3, 6, 2027), mutual_no_show_bookings=mutuals) == Status(0, None)


# --- Code-Review vom 28.11. (#3, #6) ------------------------------------


def test_fr26_two_normal_ratings_are_not_mutual():
    ratings = [rating(rater=BOOKER, rated=OWNER), rating(rater=OWNER, rated=BOOKER)]
    assert mutual_no_shows(ratings) == set()


def test_fr26_point_from_rating_rejects_a_rating_of_another_booking():
    """#3: Bewertung und Buchung müssen zusammengehören, sonst bekäme der
    Punkt die Buchung der einen und das Datum der anderen Session."""
    with pytest.raises(ValueError):
        point_from_rating(rating(no_show=True, booking_id=999), BOOKING)


def test_fr26_missing_feedback_from_the_database_does_not_crash():
    """#6: feedback = None (NULL in der Datenbank) gilt als leer."""
    r = Rating(100, BOOKER, OWNER, END + timedelta(days=1), no_show=True, feedback=None)
    assert validate_rating(r, BOOKING, []) == []


# --- Review CS 1, dritte Runde (29.11.2026) --------------------------------


def test_fr15_reported_student_may_still_rate_the_reporter():
    """Punkt 1, Restrisiko (Entscheid BWL 3): B fehlt, A meldet B um 14:15
    als No-Show. Um 14:20 bewertet B A mit 1/1/1/1. Die Bewertung ist gültig
    und zählt in den öffentlichen Scores von A (5, 5, 1 -> 3.67). Bewusst so
    gelassen: Scores erscheinen erst ab 3 Bewertungen, ein Ausreisser verdünnt
    sich, und eine Ausnahme liesse sich umgekehrt missbrauchen (wer zuerst
    falsch meldet, blendet die ehrliche Bewertung der anderen Person aus)."""
    report = rating(
        rater=OWNER, rated=BOOKER, no_show=True, submitted=START + timedelta(minutes=15)
    )
    revenge = rating(
        rater=BOOKER, rated=OWNER, submitted=START + timedelta(minutes=20), p=1, e=1, pr=1, perf=1
    )
    assert validate_rating(revenge, BOOKING, [report]) == []
    received_by_owner = [rating(p=5, e=5, pr=5), rating(p=5, e=5, pr=5), revenge]
    assert scores(received_by_owner)["punctuality"] == pytest.approx(11 / 3)


def test_fr28_d_free_window_runs_on_after_suspension_reset():
    """Punkt 2: Die Annahme «das Fenster läuft unabhängig vom Reset nach einer
    Sperre weiter» kann nur an der Grenze greifen: Freifall und Sperre beginnen
    im selben Moment (1.11.), die Sperre endet genau 120 Tage später (1.3.2027).
    Ein gegenseitiger No-Show in genau diesem Moment liegt dann genau 120 Tage
    nach dem Freifall, ist also nicht frei (2 Punkte). Würde der Reset auch den
    Freifall zurücksetzen, wäre er frei (0 Punkte)."""
    points = [
        mutual(at(1, 11), 1),
        no_show(at(1, 11), booking_id=2),
        late(at(1, 11), booking_id=3),
        late(at(1, 11), booking_id=4),
        mutual(at(1, 3, 2027), 5),
    ]
    mutuals = {1, 5}
    assert status(points[:4], at(1, 11), mutual_no_show_bookings=mutuals) == Status(
        4, at(1, 3, 2027)
    )
    assert status(points, at(2, 3, 2027), mutual_no_show_bookings=mutuals) == Status(2, None)


# --- Punkt 4: Punkte verfallen nach 120 Tagen ohne neuen Punkt (FR-30) ------


def test_fr30_points_expire_after_120_days_without_a_new_point():
    """Vorschlag CS 1, eingebaut von BWL 3: «After a suspension ends, or after
    120 days without a new point, the points go back to 0.» 1 + 2 = 3 Punkte
    (letzter am 5.11.), nach 119 Tagen noch 3, genau nach 120 Tagen 0."""
    assert status(R1_POINTS, at(4, 3, 2027), mutual_no_show_bookings=NONE) == Status(3, None)
    assert status(R1_POINTS, at(5, 3, 2027), mutual_no_show_bookings=NONE) == Status(0, None)


def test_fr30_point_after_119_days_keeps_the_old_points():
    """Ein neuer Punkt nach 119 Tagen hält die alten am Leben: 1 + 1 + 1 = 3."""
    points = [late(at(1, 11)), late(at(2, 11), booking_id=2), late(at(1, 3, 2027), booking_id=3)]
    assert status(points, at(1, 3, 2027), mutual_no_show_bookings=NONE) == Status(3, None)


def test_fr30_point_exactly_after_120_days_counts_alone():
    """Grenze wie bei der Sperre: Genau nach 120 Tagen sind die alten Punkte
    weg, der neue zählt allein."""
    points = [late(at(1, 11)), late(at(2, 11), booking_id=2), late(at(2, 3, 2027), booking_id=3)]
    assert status(points, at(2, 3, 2027), mutual_no_show_bookings=NONE) == Status(1, None)


def test_fr30_free_mutual_no_show_does_not_keep_points_alive():
    """Ein freier gegenseitiger No-Show ist kein neuer Punkt und verlängert
    nichts: 2 Punkte (letzter am 2.11.), freier No-Show am 1.2.2027, am 2.3.2027
    (120 Tage nach dem 2.11.) sind die Punkte weg."""
    points = [late(at(1, 11)), late(at(2, 11), booking_id=2), mutual(at(1, 2, 2027), 9)]
    assert status(points, at(1, 3, 2027), mutual_no_show_bookings={9}) == Status(2, None)
    assert status(points, at(2, 3, 2027), mutual_no_show_bookings={9}) == Status(0, None)


# --- Code-Review vom 29.11. (#4, #6) ----------------------------------------


def test_fr26_mutual_needs_each_participant_to_report_the_other():
    """#4: Gegenseitig heisst: A meldet B UND B meldet A. Eine zusätzliche
    (ungültige) Meldung einer unbeteiligten Person X darf einen echten No-Show
    nicht zum Freifall machen."""
    ratings = [
        rating(rater=BOOKER, rated=OWNER, no_show=True),
        rating(rater=OUTSIDER, rated=OWNER, no_show=True),
    ]
    assert mutual_no_shows(ratings) == set()


def test_fr26_self_report_is_not_mutual():
    """#4: Eine (ungültige) Meldung gegen sich selbst ist keine gegenseitige."""
    assert mutual_no_shows([rating(rater=OWNER, rated=OWNER, no_show=True)]) == set()


def test_fr15_scores_ignore_ratings_outside_1_to_5():
    """#6: Ein ungeprüfter Datensatz (z.B. Migration) mit True, 0 oder 9 darf
    die öffentlichen Durchschnitte nicht verfälschen; er zählt nicht mit."""
    broken = Rating(
        100, BOOKER, OWNER, END, punctuality=True, engagement=0, preparation=9, performance=4
    )
    assert scores([rating(), rating(), broken]) is None
    result = scores([rating(p=5), rating(p=4), rating(p=3), broken])
    assert result["punctuality"] == 4.0


# --- Issue #29: Anzahl der Bewertungen hinter den Scores (FR-15) ------------


def test_fr15_ratings_with_scores_counts_only_ratings_with_valid_scores():
    """#29: Gezählt wird, was scores() mittelt: kein No-Show, alle drei
    öffentlichen Scores ganze Zahlen von 1 bis 5. 5 Bewertungen, davon ein
    No-Show, eine mit fehlendem und eine mit ungültigem Score -> 2."""
    missing = Rating(100, BOOKER, OWNER, END, punctuality=None, engagement=4, preparation=4)
    invalid = Rating(100, BOOKER, OWNER, END, punctuality=True, engagement=0, preparation=9)
    received = [rating(), rating(p=5), rating(no_show=True), missing, invalid]
    assert ratings_with_scores(received) == 2


def test_fr15_ratings_with_scores_of_no_ratings_is_0():
    assert ratings_with_scores([]) == 0


def test_fr15_ratings_with_scores_ignores_performance():
    """Performance ist privat (FR-16) und zählt nicht zu den öffentlichen
    Scores: Eine Bewertung ohne Performance zählt trotzdem mit, wie in scores()."""
    no_perf = Rating(100, BOOKER, OWNER, END, punctuality=4, engagement=4, preparation=4)
    assert ratings_with_scores([no_perf]) == 1


@pytest.mark.parametrize("n_valid", [0, 1, 2, 3, 4])
def test_fr15_scores_are_shown_exactly_from_3_counted_ratings(n_valid):
    """#29, Übereinstimmung: scores() liefert genau dann None, wenn
    ratings_with_scores() unter 3 liegt. No-Shows kommen jeweils dazu und
    ändern nichts."""
    received = [rating(p=4)] * n_valid + [rating(no_show=True)] * 2
    assert ratings_with_scores(received) == n_valid
    assert (scores(received) is None) == (n_valid < 3)


def test_fr15_average_comes_from_exactly_the_counted_ratings():
    """#29: «from N ratings» passt zum Durchschnitt: Die 3 gezählten Bewertungen
    (Pünktlichkeit 5, 4, 3) ergeben 4.0; No-Show und ungültige Bewertung zählen
    weder bei der Anzahl noch beim Durchschnitt."""
    invalid = Rating(100, BOOKER, OWNER, END, punctuality=1, engagement=9, preparation=1)
    received = [rating(p=5), rating(p=4), rating(p=3), rating(no_show=True), invalid]
    assert ratings_with_scores(received) == 3
    assert scores(received)["punctuality"] == 4.0


# --- Issue #29, Teil 2: No-Show nur mit vereinbartem Setup (FR-26, A12) -----

ONLY_OWNER_AGREED = Booking(100, SLOT, BOOKER, frozenset({OWNER}), utc(2026, 12, 1, 9))
NOBODY_AGREED = Booking(100, SLOT, BOOKER, frozenset(), utc(2026, 12, 1, 9))


@pytest.mark.parametrize("booking", [ONLY_OWNER_AGREED, NOBODY_AGREED])
def test_fr26_no_show_needs_both_to_have_agreed_to_the_setup(booking):
    """#29 (A12 im Threat Model): Ohne beidseitig vereinbartes Setup kein
    No-Show. Sonst könnte man jemanden sperren lassen: Slot kurz vor Beginn
    buchen, kein Setup vereinbaren, No-Show melden, zweimal. Sonst gültig ->
    genau eine Fehlermeldung."""
    assert validate_rating(rating(no_show=True), booking, []) == [NO_SHOW_NEEDS_AGREED_SETUP]


def test_fr26_no_show_with_both_agreed_is_valid():
    assert validate_rating(rating(no_show=True), BOOKING, []) == []


@pytest.mark.parametrize("booking", [ONLY_OWNER_AGREED, NOBODY_AGREED])
def test_fr13_normal_rating_without_agreed_setup_is_still_valid(booking):
    """Die Regel gilt nur für No-Shows: Bewerten geht auch ohne vereinbartes
    Setup (die App sagt «You can still rate the session»)."""
    assert validate_rating(rating(), booking, []) == []


def test_fr26_agreement_of_an_outsider_does_not_count():
    """Zwei Zustimmungen reichen nicht, es müssen die beiden Beteiligten sein:
    OWNER und eine unbeteiligte Person, BOOKER fehlt -> genau eine Fehlermeldung."""
    booking = Booking(100, SLOT, BOOKER, frozenset({OWNER, OUTSIDER}), utc(2026, 12, 1, 9))
    assert validate_rating(rating(no_show=True), booking, []) == [NO_SHOW_NEEDS_AGREED_SETUP]


def test_fr26_agreements_as_a_list_are_understood():
    """Code-Review: Die Zustimmungen dürfen auch als Liste kommen (wie in der App)."""
    booking = Booking(100, SLOT, BOOKER, [OWNER, BOOKER], utc(2026, 12, 1, 9))
    assert validate_rating(rating(no_show=True), booking, []) == []


# --- Issue #36: Teilfeedback pro Format und Track (FR-13) -------------------
# Aufbau wie ein Feedbackbogen eines Mock-Interviews (CS 2, 01.12.2026): pro
# Kriterium ein Score 1-5 und ein Kommentar, beides freiwillig; die
# Zusammenfassung ist das Feedback der Bewertung (Rating.feedback).

OK = {"score": 3}


def test_fr13_every_format_and_track_has_its_criteria_and_the_general_impression():
    """Jedes Format für jeden Track; Case mit 6 Kriterien zum Problemlösen,
    Technical und Fit mit 4; jede Liste endet mit dem allgemeinen Eindruck."""
    assert set(SUB_FEEDBACK) == set(Format)
    expected = {Format.CASE: 6, Format.TECHNICAL: 4, Format.FIT: 4}
    for fmt in Format:
        assert set(SUB_FEEDBACK[fmt]) == set(Track)
        for track in Track:
            criteria = SUB_FEEDBACK[fmt][track]
            assert len(set(criteria)) == len(criteria), (fmt, track)
            assert criteria[-len(SUB_GENERAL) :] == SUB_GENERAL, (fmt, track)
            assert len(criteria) == expected[fmt] + len(SUB_GENERAL), (fmt, track)


def test_fr13_consulting_case_follows_the_feedback_sheet():
    assert SUB_FEEDBACK[Format.CASE][Track.CONSULTING] == (
        "structuring",
        "math",
        "judgement",
        "creativity",
        "synthesis",
        "case_leadership",
        "presence",
        "communication",
    )


def test_fr13_case_and_technical_differ_per_track_fit_is_the_same():
    """#36: Case Study und Technical haben pro Track eigene Kriterien (z. B. IB
    Modell, PE These, Law ohne Rechnen); Personal Fit ist für alle gleich."""
    for fmt in (Format.CASE, Format.TECHNICAL):
        lists = [SUB_FEEDBACK[fmt][t] for t in Track]
        assert len(set(lists)) == len(Track), fmt
    assert len({SUB_FEEDBACK[Format.FIT][t] for t in Track}) == 1


def test_fr13_every_criterion_has_a_label_and_three_anchors():
    """Die Seite zeigt Name und Anker für 1, 3 und 5 aus dem Modul; keines darf
    fehlen oder leer sein, und es gibt keine Kriterien ohne Verwendung."""
    used = {c for tracks in SUB_FEEDBACK.values() for cs in tracks.values() for c in cs}
    assert used == set(SUB_CRITERIA)
    for key, criterion in SUB_CRITERIA.items():
        texts = (criterion.label, criterion.low, criterion.mid, criterion.high)
        assert all(t.strip() for t in texts), key
        assert len({criterion.low, criterion.mid, criterion.high}) == 3, key


def test_fr13_scale_is_1_to_5_with_meaning_of_1_3_and_5():
    assert list(SUB_SCORES) == [1, 2, 3, 4, 5]
    assert set(SUB_SCALE) == {1, 3, 5}


def test_fr13_valid_sub_feedback():
    """Ein Teil der Kriterien des IB-Case, mit Score, Kommentar oder beidem;
    jedes Kriterium ist freiwillig."""
    points = {
        "model_setup": {"score": 4},
        "interpretation": {"comment": "Link the result to the price."},
        "presence": {"score": 5, "comment": "Calm and friendly."},
    }
    assert validate_sub_feedback(False, Track.IB, points, slot_format=Format.CASE) == []


@pytest.mark.parametrize("fmt", list(Format))
@pytest.mark.parametrize("track", list(Track))
def test_fr13_every_criterion_is_accepted_in_its_format_and_track(fmt, track):
    points = dict.fromkeys(SUB_FEEDBACK[fmt][track], {"score": 3, "comment": "ok"})
    assert validate_sub_feedback(False, track, points, slot_format=fmt) == []


def test_fr13_track_without_points_is_valid():
    assert validate_sub_feedback(False, Track.PE, {}, slot_format=Format.TECHNICAL) == []


def test_fr13_no_sub_feedback_at_all_is_valid():
    assert validate_sub_feedback(False, None, {}, slot_format=Format.FIT) == []


def test_fr13_criterion_of_another_track_is_invalid():
    """Gleiches Format, anderer Track: ein Consulting-Kriterium im IB-Case."""
    assert (
        len(validate_sub_feedback(False, Track.IB, {"creativity": OK}, slot_format=Format.CASE))
        == 1
    )


def test_fr13_criterion_of_another_format_is_invalid():
    """Gleicher Track, anderes Format: ein IB-Technical-Kriterium im IB-Case.
    Das Format zählt, darum braucht die Prüfung es (Hinweis an CS 2 im PR)."""
    assert (
        len(validate_sub_feedback(False, Track.IB, {"accounting": OK}, slot_format=Format.CASE))
        == 1
    )


@pytest.mark.parametrize("score", [0, 6, -1, 2.5, "3", True])
def test_fr13_sub_score_outside_1_to_5_is_invalid(score):
    points = {"model_setup": {"score": score}}
    assert validate_sub_feedback(False, Track.IB, points, slot_format=Format.CASE) == [
        "Each feedback point has a score from 1 to 5."
    ]


@pytest.mark.parametrize("score", [1, 5])
def test_fr13_sub_score_boundaries_are_valid(score):
    points = {"model_setup": {"score": score}}
    assert validate_sub_feedback(False, Track.IB, points, slot_format=Format.CASE) == []


def test_fr13_comment_length_limit():
    at_limit = {"model_setup": {"comment": "x" * SUB_COMMENT_MAX}}
    assert validate_sub_feedback(False, Track.IB, at_limit, slot_format=Format.CASE) == []
    over = {"model_setup": {"comment": "x" * (SUB_COMMENT_MAX + 1)}}
    assert validate_sub_feedback(False, Track.IB, over, slot_format=Format.CASE) == [
        f"A comment has at most {SUB_COMMENT_MAX} characters."
    ]


@pytest.mark.parametrize(
    "entry",
    [
        {},
        {"comment": ""},
        {"comment": "   "},
        {"score": None},
        {"comment": "\u200b\u2060"},
        {"comment": "\u3164\u00ad"},
    ],
)
def test_fr13_a_point_without_score_and_comment_is_invalid(entry):
    """Wer ein Kriterium schickt, gibt einen Score oder einen Kommentar; ein leerer
    Eintrag würde der bewerteten Person als leere Zeile angezeigt."""
    points = {"model_setup": entry}
    assert validate_sub_feedback(False, Track.IB, points, slot_format=Format.CASE) == [
        "Give a score or a comment for each feedback point you send."
    ]


@pytest.mark.parametrize(
    "entry", ["ok", 3, None, ["score"], {"score": 3, "level": "ok"}, {"comment": 5}]
)
def test_fr13_a_point_that_cannot_be_read_gives_an_error_not_a_crash(entry):
    """Eine Meldung, nicht zusätzlich «Give a score or a comment» (Review #42)."""
    points = {"model_setup": entry}
    errors = validate_sub_feedback(False, Track.IB, points, slot_format=Format.CASE)
    assert errors == ["The feedback per point could not be read."]


def test_fr13_wrong_criterion_and_wrong_score_give_two_errors():
    points = {"creativity": OK, "model_setup": {"score": 7}}
    assert len(validate_sub_feedback(False, Track.IB, points, slot_format=Format.CASE)) == 2


def test_fr13_points_without_track_are_invalid():
    """Ohne gewählten Track ist unklar, wofür die Punkte gelten."""
    assert validate_sub_feedback(False, None, {"structuring": OK}, slot_format=Format.CASE) == [
        "Choose the track the feedback is for."
    ]


@pytest.mark.parametrize("fmt", [Format.FIT, "personal_fit"])
def test_fr13_personal_fit_needs_no_track(fmt):
    """Review (#42): Personal Fit hat für alle Tracks dieselben Kriterien; eine
    Track-Wahl ohne Unterschied wäre nur ein Schritt mehr im Formular."""
    points = {"motivation": OK, "presence": {"comment": "Calm."}}
    assert validate_sub_feedback(False, None, points, slot_format=fmt) == []


def test_fr13_comment_none_counts_as_no_comment():
    """Review (#42): Ein Formular schickt oft beide Felder; None heisst «kein
    Kommentar», wie bei score."""
    points = {"model_setup": {"score": 3, "comment": None}}
    assert validate_sub_feedback(False, Track.IB, points, slot_format=Format.CASE) == []
    empty = {"model_setup": {"score": None, "comment": None}}
    assert validate_sub_feedback(False, Track.IB, empty, slot_format=Format.CASE) == [
        "Give a score or a comment for each feedback point you send."
    ]


@pytest.mark.parametrize(
    "text", ["a\x00b", "ok\u202etxt", "bell\x07", "x\u2066y", "Great, hire!\rTerrible"]
)
def test_fr13_comment_with_control_characters_is_invalid(text):
    """Security-Review (#42): NUL bricht JSON in Postgres, Steuer- und
    Richtungszeichen können Text verstecken oder umdrehen."""
    points = {"model_setup": {"score": 3, "comment": text}}
    assert validate_sub_feedback(False, Track.IB, points, slot_format=Format.CASE) == [
        "A comment may not contain control characters."
    ]


def test_fr13_line_breaks_tabs_and_emoji_are_fine_in_a_comment():
    points = {"model_setup": {"comment": "Good:\n\t- clear model 👩\u200d💻"}}
    assert validate_sub_feedback(False, Track.IB, points, slot_format=Format.CASE) == []


@pytest.mark.parametrize("text", ["Good model.\r\nCheck the math.", "a\r\nb\r\n"])
def test_fr13_windows_line_breaks_are_fine_in_a_comment(text):
    """Code-Review (BWL 3): Ein Formular oder ein Text aus Windows schickt
    Zeilenumbrüche als \\r\\n. Das ist ein normaler Zeilenumbruch, kein
    verstecktes Steuerzeichen."""
    points = {"model_setup": {"score": 4, "comment": text}}
    assert validate_sub_feedback(False, Track.IB, points, slot_format=Format.CASE) == []


def test_fr13_windows_line_break_counts_as_one_character():
    """Code-Review (BWL 3): \\r\\n ist ein Zeilenumbruch und zählt wie im Textfeld
    als ein Zeichen. 500 Zeichen mit Windows-Umbrüchen sind gültig, 501 nicht."""
    at_limit = "x" * 490 + "\r\n" * 10  # 500 characters as the user sees them
    points = {"model_setup": {"comment": at_limit}}
    assert validate_sub_feedback(False, Track.IB, points, slot_format=Format.CASE) == []
    points = {"model_setup": {"comment": at_limit + "x"}}
    assert validate_sub_feedback(False, Track.IB, points, slot_format=Format.CASE) == [
        f"A comment has at most {SUB_COMMENT_MAX} characters."
    ]


@pytest.mark.parametrize(
    "track, points",
    [(Track.IB, {}), (None, {"structuring": OK}), (Track.IB, {"model_setup": OK})],
)
def test_fr26_no_show_has_no_sub_feedback(track, points):
    """Bei einem No-Show gibt es kein Teilfeedback (wie bei den Scores)."""
    assert len(validate_sub_feedback(True, track, points, slot_format=Format.CASE)) == 1


def test_fr26_no_show_without_sub_feedback_is_valid():
    assert validate_sub_feedback(True, None, {}, slot_format=Format.CASE) == []


def test_fr13_slot_format_is_required():
    """Review CS 2 (PR #42): slot_format ist Pflicht. Ohne Format liessen sich
    Kriterien aller Formate mischen (z. B. IB-Technical und IB-Case in einer
    Session)."""
    with pytest.raises(TypeError):
        validate_sub_feedback(False, Track.IB, {"accounting": OK, "model_setup": OK})


def test_fr13_wrong_criterion_has_the_same_text_as_the_app():
    """Gleicher Wortlaut wie der Platzhalter der App, damit Nutzer nicht zwei
    fast gleiche Meldungen sehen (der Anschluss entfernt gleiche Texte)."""
    assert validate_sub_feedback(False, Track.IB, {"creativity": OK}, slot_format=Format.CASE) == [
        "This feedback point does not belong to the chosen track."
    ]


@pytest.mark.parametrize(
    "fmt, track", [("case_study", Track.IB), (Format.CASE, "investment_banking")]
)
def test_fr13_format_and_track_as_text_are_understood(fmt, track):
    """Kommen Format oder Track als Text (z. B. aus der Datenbank), werden sie
    umgewandelt, statt jede Eingabe abzulehnen."""
    assert validate_sub_feedback(False, track, {"model_setup": OK}, slot_format=fmt) == []


@pytest.mark.parametrize("fmt, track", [("interview", Track.IB), (Format.CASE, "banking")])
def test_fr13_unknown_format_or_track_gives_its_own_error(fmt, track):
    """Review CS 2 (PR #42): Ein unbekanntes Format oder ein unbekannter Track
    bekommt eine eigene Meldung, nicht die zum falschen Kriterium."""
    assert validate_sub_feedback(False, track, {"model_setup": OK}, slot_format=fmt) == [
        "The track or the format of this session is unknown."
    ]


@pytest.mark.parametrize("fmt, track", [("interview", Track.IB), (Format.CASE, "banking")])
def test_fr13_no_points_is_valid_even_with_unknown_format_or_track(fmt, track):
    """Review CS 2 (PR #42): Ohne Punkte gibt es nichts zu prüfen, also [],
    bevor Track und Format gelesen werden."""
    assert validate_sub_feedback(False, track, {}, slot_format=fmt) == []


def test_fr13_points_that_are_not_a_dict_give_an_error_not_a_crash():
    assert (
        len(validate_sub_feedback(False, Track.IB, ["model_setup"], slot_format=Format.CASE)) == 1
    )


def test_fr13_points_none_counts_as_no_sub_feedback():
    assert validate_sub_feedback(False, Track.IB, None, slot_format=Format.CASE) == []
    assert validate_sub_feedback(True, None, None, slot_format=Format.CASE) == []


@pytest.mark.parametrize("points", [[], "", 0, ()])
def test_fr13_empty_points_of_the_wrong_type_give_an_error(points):
    """Code-Review: Nur None heisst «kein Teilfeedback». Ein leeres, aber falsches
    Format (Liste, Text) ist eine kaputte Eingabe und gibt eine Fehlermeldung."""
    assert len(validate_sub_feedback(False, Track.IB, points, slot_format=Format.CASE)) == 1


def test_fr13_empty_track_counts_as_no_track():
    """Code-Review: Ein Webformular ohne Auswahl schickt "" statt None. Das darf
    einen gültigen No-Show nicht blockieren und gilt ohne Punkte als gültig."""
    assert validate_sub_feedback(True, "", {}, slot_format=Format.CASE) == []
    assert validate_sub_feedback(False, "", {"model_setup": OK}, slot_format=Format.CASE) == [
        "Choose the track the feedback is for."
    ]


# --- Issue #58: Performance als Mittelwert des Feedback-Sheets (FR-13, FR-16) ---

# Ben bewertet Annas Consulting-Case: vier Scores, ein Kriterium nur mit Kommentar.
SHEET = {
    "structuring": {"score": 4, "comment": "Clear structure."},
    "math": {"score": 3},
    "synthesis": {"score": 4},
    "communication": {"score": 3},
    "creativity": {"comment": "Good ideas."},
}


def test_fr13_performance_is_the_mean_of_the_sheet_scores():
    """#58 (Weekly 2.12.): (4 + 3 + 4 + 3) / 4 = 3.5. Alle vergebenen Scores
    zählen gleich, auch Communication; ein Kriterium nur mit Kommentar zählt nicht."""
    assert performance_of(SHEET) == 3.5


def test_fr13_performance_of_one_score():
    assert performance_of({"math": {"score": 2}}) == 2.0


@pytest.mark.parametrize(
    "given, expected",
    [
        ((4, 3, 3, 3), 3.3),  # 3.25: Pythons round() gäbe 3.2
        ((3, 2, 2, 2), 2.3),  # 2.25: round() gäbe 2.2
        ((3, 3, 3, 2), 2.8),  # 2.75
        ((4, 3, 3), 3.3),  # 3.333...
        ((4, 4, 3), 3.7),  # 3.666...
        ((4, 3, 3, 3, 3, 3, 3, 3), 3.1),  # 3.125
        ((4, 4, 4, 3, 3, 3, 3, 3), 3.4),  # 3.375
    ],
)
def test_fr13_performance_is_rounded_half_up_to_one_decimal(given, expected):
    """#58: kaufmännisch auf eine Stelle (3.25 -> 3.3), Entscheid BWL 3 nach dem
    Vorschlag von CS 1."""
    keys = SUB_FEEDBACK[Format.CASE][Track.CONSULTING]
    points = {k: {"score": s} for k, s in zip(keys, given, strict=False)}
    assert performance_of(points) == expected


@pytest.mark.parametrize(
    "points",
    [None, {}, {"creativity": {"comment": "Good ideas."}}, {"math": {"score": None}}],
)
def test_fr13_performance_without_any_score_is_none(points):
    assert performance_of(points) is None


def test_fr13_performance_of_a_sheet_is_valid_in_validate_rating():
    """Was performance_of liefert, nimmt validate_rating an."""
    keys = SUB_FEEDBACK[Format.CASE][Track.CONSULTING]
    for given in [(4, 3, 3, 3), (1,), (5, 5), (2, 3, 3), (1, 2, 2, 2, 2, 2, 2, 2)]:
        points = {k: {"score": s} for k, s in zip(keys, given, strict=False)}
        assert validate_rating(rating(perf=performance_of(points)), BOOKING, []) == [], given


@pytest.mark.parametrize("value", [3.7, 1.0, 5.0, 3.0, 4, 1.1, 2.3])
def test_fr16_performance_with_one_decimal_is_valid(value):
    """#58: Die Performance ist eine Zahl von 1.0 bis 5.0 mit höchstens einer
    Nachkommastelle. Alte Bewertungen mit ganzen Zahlen (4) bleiben gültig."""
    assert validate_rating(rating(perf=value), BOOKING, []) == []


@pytest.mark.parametrize(
    "value",
    [3.75, 5.5, 5.1, 0.9, 0.0, 3.05, float("nan"), float("inf"), float("-inf"), 1e308, "3.5"],
)
def test_fr16_performance_outside_the_rule_is_invalid(value):
    """3.75 kann aus dem Sheet nicht entstehen (eine Stelle), 5.5 und 0.9 liegen
    ausserhalb; NaN, unendlich und Text sind kaputte Eingaben."""
    assert validate_rating(rating(perf=value), BOOKING, []) == [PERFORMANCE_INVALID]


@pytest.mark.parametrize("value", [10**400, -(10**400)])
def test_fr16_performance_check_does_not_crash_on_a_huge_number(value):
    """Code-Review: Die Bereichsprüfung kommt vor jeder Umwandlung in einen float.
    Direkt getestet, damit die Korrektur auch ohne die Übergangsregel für ganze
    Zahlen in validate_rating (fällt mit #53 weg) abgesichert bleibt."""
    assert _is_performance(value) is False


@pytest.mark.parametrize("value", [6, 0, -1, True, 10**400, -(10**400)])
def test_fr16_whole_number_outside_1_to_5_keeps_the_old_message(value):
    """Review CS 1 (#64): Bis #53 nimmt die App nur ganze Zahlen an; eine neue
    Meldung mit «one decimal» würde etwas versprechen, das noch nicht geht. Eine
    riesige Zahl (10**400) darf nicht abstürzen: math.isfinite wandelt sie in einen
    float um und gibt OverflowError, die App antwortete mit 500 statt 422."""
    assert validate_rating(rating(perf=value), BOOKING, []) == [
        "All four scores must be whole numbers from 1 to 5."
    ]


def test_fr13_every_value_performance_of_can_give_is_valid():
    """Alle 41 Werte von 1.0 bis 5.0 in Zehnteln, genau so, wie performance_of
    sie als float liefert."""
    for tenths in range(10, 51):
        assert validate_rating(rating(perf=tenths / 10), BOOKING, []) == [], tenths


def test_fr13_missing_performance_keeps_the_old_message():
    """Übergang: Bis die App das Feld für die Performance entfernt (#53), prüfen ihre
    Tests diesen Wortlaut; die neue Meldung gilt nur für einen falschen Wert."""
    assert validate_rating(rating(perf=None), BOOKING, []) == [
        "All four scores must be whole numbers from 1 to 5."
    ]


def test_fr13_public_scores_stay_whole_numbers():
    """Nur die Performance wird eine Dezimalzahl; die drei öffentlichen Scores
    bleiben ganze Zahlen 1-5."""
    assert validate_rating(rating(e=3.5, perf=3.5), BOOKING, []) == [
        "All four scores must be whole numbers from 1 to 5."
    ]


def test_fr26_no_show_with_a_decimal_performance_is_invalid():
    bad = Rating(100, BOOKER, OWNER, END + timedelta(days=1), no_show=True, performance=3.5)
    assert validate_rating(bad, BOOKING, []) == [
        "A no-show rating must not contain scores or written feedback."
    ]


def test_fr15_decimal_performance_does_not_change_the_public_scores():
    """FR-16: Die Performance ist privat und zählt nicht zu den öffentlichen Scores."""
    plain = [rating(p=5), rating(p=4), rating(p=3)]
    decimal = [rating(p=5, perf=3.5), rating(p=4, perf=1.3), rating(p=3, perf=4.8)]
    assert scores(decimal) == scores(plain)
    assert ratings_with_scores(decimal) == 3


@pytest.mark.parametrize("points", [None, {}, {"creativity": {"comment": "Good ideas."}}])
def test_fr13_sheet_needs_at_least_one_score(points):
    """#58 (Weekly 2.12.): Ohne No-Show braucht mindestens ein Kriterium einen
    Score, sonst gibt es keine Performance. Nur Kommentare reichen nicht."""
    errors = validate_sub_feedback(
        False, Track.CONSULTING, points, slot_format=Format.CASE, require_score=True
    )
    assert errors == [SUB_SCORE_REQUIRED]


def test_fr13_sheet_with_one_score_is_valid():
    errors = validate_sub_feedback(
        False, Track.CONSULTING, SHEET, slot_format=Format.CASE, require_score=True
    )
    assert errors == []


def test_fr26_no_show_needs_no_score_in_the_sheet():
    """Bei einem No-Show bleibt das Sheet leer, wie bisher."""
    assert validate_sub_feedback(True, None, {}, slot_format=Format.CASE, require_score=True) == []


def test_fr13_an_invalid_score_gives_one_message_not_two():
    """Ein Score 7 ist falsch, aber gegeben: nur die Meldung zum Score."""
    errors = validate_sub_feedback(
        False, Track.IB, {"model_setup": {"score": 7}}, slot_format=Format.CASE, require_score=True
    )
    assert errors == ["Each feedback point has a score from 1 to 5."]


@pytest.mark.parametrize("fmt, track", [("interview", Track.IB), (Format.CASE, "banking")])
def test_fr13_missing_score_is_reported_before_track_and_format_are_read(fmt, track):
    assert validate_sub_feedback(False, track, {}, slot_format=fmt, require_score=True) == [
        SUB_SCORE_REQUIRED
    ]


def test_fr13_score_is_not_required_by_default_for_the_transition():
    """Übergang (Entscheid BWL 3): Das heutige Formular und die API-Tests der App
    schicken Bewertungen ohne Sheet. Ohne require_score bleibt die alte Regel, damit
    main grün bleibt; CS 2 schaltet die Pflicht in #53 ein."""
    assert validate_sub_feedback(False, None, {}, slot_format=Format.CASE) == []


def test_fr13_require_score_must_be_named():
    """Ein Schalter nur mit Namen, damit niemand ihn aus Versehen setzt."""
    with pytest.raises(TypeError, match="positional argument"):
        validate_sub_feedback(False, Track.IB, {}, True, slot_format=Format.CASE)


@pytest.mark.parametrize("bad", [True, "4", 7, 0])
def test_fr13_a_broken_score_gives_no_performance(bad):
    """Code-Review: Ein kaputter Score (True, Text, ausserhalb 1-5) gibt keine
    Performance statt eines falschen Mittelwerts aus dem Rest und keinen Absturz;
    validate_sub_feedback meldet ihn."""
    assert performance_of({"math": {"score": bad}, "synthesis": {"score": 5}}) is None
    assert performance_of({"math": {"score": bad}}) is None


@pytest.mark.parametrize(
    "points",
    [{"math": 5, "synthesis": {"score": 1}}, ["math"], "math", 5, {"math": None}],
)
def test_fr13_a_broken_sheet_gives_no_performance(points):
    """Review CS 1 (#64): Ein Eintrag, der kein dict ist, fällt nicht still weg
    (sonst 1.0 statt eines Fehlers), und ein Sheet, das kein dict ist, stürzt
    nicht ab; validate_sub_feedback meldet beides."""
    assert performance_of(points) is None
