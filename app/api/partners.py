"""«Partners» (#91, CS 1): the people one had a session with, the sessions of the two, and their
messages. The rules: app/services/partners.py.

Everyone else gets 404, like the routes of a session (setup.active_session): one cannot find out
who is registered. The page asks again every 30 seconds while it is open (no WebSocket).

Sending locks both students (slots.lock_student, by id like book() in bookings.py): the sender for
the count of the day, and both because deleting an account holds the same lock: the message is
either stored before and deleted with the others (accounts.erase), or refused after.
"""

from fastapi import APIRouter, HTTPException, Query, Response, status
from sqlalchemy import and_, case, func, or_, select, update

from app.api.slots import lock_student, person
from app.auth import PLEASE_LOG_IN, CurrentUser
from app.db import DbSession, ReleasingRoute, utcnow
from app.models import PartnerMessage, Profile, SessionFile
from app.schemas import (
    PartnerMessageIn,
    PartnerMessageOut,
    PartnerOut,
    PartnerReadIn,
    PartnerSessionOut,
    PartnerThreadOut,
    UnreadOut,
)
from app.services import accounts, rules
from app.services import partners as rule

router = APIRouter(tags=["partners"], route_class=ReleasingRoute)

NOT_FOUND = "Partner not found."


def _sessions_with(db, user_id: int, partner_id: int) -> list[rule.PastSession]:
    """The sessions of the two that took place; 404 if there are none."""
    found = [s for s in rule.sessions(db, user_id, utcnow()) if s.partner_id == partner_id]
    if not found:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    return found


def _out(message: PartnerMessage, user_id: int) -> PartnerMessageOut:
    return PartnerMessageOut(
        id=message.id,
        mine=message.sender_id == user_id,
        text=message.text,
        sent_at=message.created_at,
    )


@router.get("/partners")
def list_partners(user: CurrentUser, db: DbSession) -> list[PartnerOut]:
    """Sorted by the last message or the end of the last session, newest first."""
    sessions: dict[int, list[rule.PastSession]] = {}
    for session in rule.sessions(db, user.id, utcnow()):
        sessions.setdefault(session.partner_id, []).append(session)
    profiles = {
        p.student_id: p
        for p in db.scalars(select(Profile).where(Profile.student_id.in_(list(sessions))))
    }
    sent = PartnerMessage.sender_id == user.id
    received = and_(  # with the sender, so the index on the pair helps
        PartnerMessage.recipient_id == user.id, PartnerMessage.sender_id.in_(list(sessions))
    )
    partner = case((sent, PartnerMessage.recipient_id), else_=PartnerMessage.sender_id)
    newest = select(func.max(PartnerMessage.id)).where(or_(sent, received)).group_by(partner)
    last = {
        m.recipient_id if m.sender_id == user.id else m.sender_id: m
        for m in db.scalars(select(PartnerMessage).where(PartnerMessage.id.in_(newest)))
    }
    unread = rule.unread(db, user.id, sessions)

    def latest(partner_id: int):
        ended = max(s.ended_at for s in sessions[partner_id])
        message = last.get(partner_id)
        return max(ended, message.created_at) if message else ended

    return [
        PartnerOut(
            person=person(profiles.get(partner_id), student_id=partner_id),
            sessions=len(sessions[partner_id]),
            last_session=sessions[partner_id][-1].slot.start,
            last_message=_out(last[partner_id], user.id) if partner_id in last else None,
            unread=unread.get(partner_id, 0),
        )
        for partner_id in sorted(sessions, key=latest, reverse=True)
    ]


@router.get("/partners/unread")
def count_unread(user: CurrentUser, db: DbSession) -> UnreadOut:
    """The number next to «Partners» in the header, only of partners the page still shows."""
    partner_ids = {s.partner_id for s in rule.sessions(db, user.id, utcnow())}
    return UnreadOut(unread=sum(rule.unread(db, user.id, partner_ids).values()))


@router.get("/partners/{partner_id}")
def thread(
    partner_id: int,
    user: CurrentUser,
    db: DbSession,
    before: int | None = Query(None, ge=1, le=2**31 - 1),
) -> PartnerThreadOut:
    """The newest messages, or those before the message ``before``, oldest first."""
    sessions = _sessions_with(db, user.id, partner_id)
    query = select(PartnerMessage).where(rule.between(user.id, partner_id))
    if before is not None:
        query = query.where(PartnerMessage.id < before)
    found = db.scalars(query.order_by(PartnerMessage.id.desc()).limit(rule.PAGE + 1)).all()
    files = dict(
        db.execute(
            select(SessionFile.booking_id, func.count())
            .where(SessionFile.booking_id.in_([s.booking.id for s in sessions]))
            .group_by(SessionFile.booking_id)
        ).all()
    )
    if accounts.is_deleted(db, partner_id):
        cannot_write = rule.DELETED
    elif user.id in rules.suspended_students(db, utcnow()):
        cannot_write = rule.SUSPENDED
    else:
        cannot_write = None
    return PartnerThreadOut(
        person=person(db.get(Profile, partner_id), student_id=partner_id),
        cannot_write=cannot_write,
        sessions=[
            PartnerSessionOut(
                id=s.booking.id,
                start=s.slot.start,
                duration_minutes=s.slot.duration_minutes,
                format=s.slot.format,
                track=s.slot.track,
                files=files.get(s.booking.id, 0),
            )
            for s in sessions
        ],
        messages=[_out(m, user.id) for m in reversed(found[: rule.PAGE])],
        earlier=len(found) > rule.PAGE,
        unread=rule.unread(db, user.id, [partner_id]).get(partner_id, 0),
    )


@router.post("/partners/{partner_id}/messages", status_code=status.HTTP_201_CREATED)
def send(
    partner_id: int, body: PartnerMessageIn, user: CurrentUser, db: DbSession
) -> PartnerMessageOut:
    _sessions_with(db, user.id, partner_id)  # before the locks: a stranger locks nobody
    for student_id in sorted((user.id, partner_id)):
        lock_student(db, student_id)
    now = utcnow()
    if accounts.is_deleted(db, user.id):  # in another tab, while this one waited for the lock
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, PLEASE_LOG_IN)
    if accounts.is_deleted(db, partner_id):
        raise HTTPException(status.HTTP_409_CONFLICT, rule.DELETED)
    if user.id in rules.suspended_students(db, now):
        raise HTTPException(status.HTTP_403_FORBIDDEN, rule.SUSPENDED)
    if rule.sent_today(db, user.id, now) >= rule.PER_DAY:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, rule.TOO_MANY)
    message = PartnerMessage(
        sender_id=user.id, recipient_id=partner_id, text=body.text, created_at=now
    )
    db.add(message)
    db.commit()
    return _out(message, user.id)


@router.post("/partners/{partner_id}/read", status_code=status.HTTP_204_NO_CONTENT)
def mark_read(partner_id: int, body: PartnerReadIn, user: CurrentUser, db: DbSession) -> Response:
    """Up to the newest message the page showed: one that came in since stays unread."""
    _sessions_with(db, user.id, partner_id)
    db.execute(
        update(PartnerMessage)
        .where(
            PartnerMessage.sender_id == partner_id,
            PartnerMessage.recipient_id == user.id,
            PartnerMessage.id <= body.up_to,
            PartnerMessage.read_at.is_(None),
        )
        .values(read_at=utcnow())
    )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
