"""PDFs for the preparation of a session (#55, CS 2); the rules: app/services/session_files.py.

Only the two students of an active booking reach these routes; everyone else gets 404, like every
other route of a session (setup.active_session). The upload is the PDF itself as the body, like
the CV (app/api/cv.py): one file per request, no multipart dependency. Its name comes URL-encoded
in the header X-File-Name, not in the query: uvicorn logs the path with the query, and the name of
a CV is often the student's own (review of PR #71 by CS 1).
"""

import hashlib
from urllib.parse import quote, unquote

from fastapi import APIRouter, Header, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session, undefer
from starlette.concurrency import run_in_threadpool

from app.api.setup import active_session
from app.auth import CurrentUser
from app.db import DbSession, ReleasingRoute, utcnow
from app.models import SessionFile
from app.schemas import SessionFileOut, SessionFilesOut
from app.services import rate_limit
from app.services import session_files as rules

router = APIRouter(tags=["session files"], route_class=ReleasingRoute)

TOO_LARGE = "A file may be at most 5 MB."
NOT_PDF = "Only PDF files can be added."
CLOSED = "Files can be added until the session is over."
FULL = f"You can add at most {rules.MAX_FILES} files to a session. Delete one of yours first."
TOO_MANY = f"You can add at most {rules.UPLOADS_PER_DAY} files a day. Try again tomorrow."
MINE_FULL = (
    f"Your files take up {rules.BYTES_PER_STUDENT // (1024 * 1024)} MB, the most one person can "
    "have. Delete one, or wait until the files of a past session are deleted."
)
NO_SPACE = "There is no room for more files right now. Try again in a few days."
NOT_YOURS = "You can only delete files you added."
FILE_NOT_FOUND = "File not found."
NAME_HEADER_LENGTH = 4000  # of the encoded X-File-Name


def _out(file: SessionFile, user_id: int) -> SessionFileOut:
    return SessionFileOut(
        id=file.id,
        name=file.name,
        size=file.size,
        mine=file.uploader_id == user_id,
        uploaded_at=file.created_at,
    )


def _list(db: Session, booking_id: int, user_id: int) -> SessionFilesOut:
    booking, slot = active_session(db, booking_id, user_id)
    files = db.scalars(
        select(SessionFile).where(SessionFile.booking_id == booking_id).order_by(SessionFile.id)
    )
    return SessionFilesOut(
        files=[_out(f, user_id) for f in files],
        uploads_open=rules.uploads_open(booking, slot, utcnow()),
        max_files=rules.MAX_FILES,
        max_bytes=rules.MAX_BYTES,
    )


@router.get("/bookings/{booking_id}/files")
def list_files(booking_id: int, user: CurrentUser, db: DbSession) -> SessionFilesOut:
    return _list(db, booking_id, user.id)


def _may_upload(db: Session, booking_id: int, user_id: int) -> None:
    """Before the body is read: a stranger, a closed session or a full day costs no 5 MB read."""
    booking, slot = active_session(db, booking_id, user_id)
    db.commit()  # no transaction stays open while the body comes in
    if not rules.uploads_open(booking, slot, utcnow()):
        raise HTTPException(status.HTTP_409_CONFLICT, CLOSED)
    # every upload counts, also one refused later (not a PDF): nobody sends 5 MB without end
    if not rate_limit.session_files_by_student.try_hit(str(user_id)):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, TOO_MANY)


async def _read_limited(request: Request) -> bytes:
    """The size is counted while reading, not taken from the header (like the CV)."""
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > rules.MAX_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, TOO_LARGE)
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > rules.MAX_BYTES:
            raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, TOO_LARGE)
    return bytes(body)


def _store(
    db: Session, booking_id: int, user_id: int, name: str, content: bytes
) -> SessionFilesOut:
    """Under the lock of the booking row: two uploads at the same moment cannot both take the
    third place, and a cancellation (which locks it too) cannot pass between check and insert.
    The sums over sessions (a student's, all) are not locked across sessions: at worst a few
    files of 5 MB over BYTES_PER_STUDENT or TOTAL_BYTES."""
    booking, slot = active_session(db, booking_id, user_id, lock=True)
    if not rules.uploads_open(booking, slot, utcnow()):  # it may have ended while reading
        raise HTTPException(status.HTTP_409_CONFLICT, CLOSED)
    if rules.count(db, booking_id, user_id) >= rules.MAX_FILES:
        raise HTTPException(status.HTTP_409_CONFLICT, FULL)
    if rules.bytes_of(db, user_id) + len(content) > rules.BYTES_PER_STUDENT:
        raise HTTPException(status.HTTP_409_CONFLICT, MINE_FULL)
    if rules.total_bytes(db) + len(content) > rules.TOTAL_BYTES:
        raise HTTPException(status.HTTP_507_INSUFFICIENT_STORAGE, NO_SPACE)
    db.add(
        SessionFile(
            booking_id=booking_id,
            uploader_id=user_id,
            name=rules.clean_name(name),
            size=len(content),
            sha256=hashlib.sha256(content).hexdigest(),
            content=content,
        )
    )
    db.commit()
    return _list(db, booking_id, user_id)


@router.post("/bookings/{booking_id}/files", status_code=status.HTTP_201_CREATED)
async def upload_file(
    booking_id: int,
    request: Request,
    user: CurrentUser,
    db: DbSession,
    x_file_name: str = Header(""),
) -> SessionFilesOut:
    # Cut, not refused (re-review of PR #71 by CS 1): the encoded length is up to 9 times the
    # name's («漢» is %E6%BC%A2), and clean_name keeps 100 characters anyway. A cut escape at the
    # end stays as text and lies far past those 100.
    name = unquote(x_file_name[:NAME_HEADER_LENGTH])
    # The database work in threads (like the CV): the session is synchronous, and in the event
    # loop every other request would wait for it.
    await run_in_threadpool(_may_upload, db, booking_id, user.id)
    content = await _read_limited(request)
    if not rules.looks_like_pdf(content):
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, NOT_PDF)
    return await run_in_threadpool(_store, db, booking_id, user.id, name, content)


def _file(db: Session, booking_id: int, file_id: int, user_id: int, content: bool = False):
    active_session(db, booking_id, user_id)
    query = select(SessionFile).where(
        SessionFile.id == file_id, SessionFile.booking_id == booking_id
    )
    file = db.scalar(query.options(undefer(SessionFile.content)) if content else query)
    if file is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, FILE_NOT_FOUND)
    return file


@router.get("/bookings/{booking_id}/files/{file_id}")
def download_file(booking_id: int, file_id: int, user: CurrentUser, db: DbSession) -> Response:
    """Always an attachment, never shown inline from our domain: a crafted PDF with scripts or
    links runs, if at all, in the reader of the person who opens it, not with our cookies.
    sandbox keeps it from running with the app's origin if a browser shows it anyway."""
    file = _file(db, booking_id, file_id, user.id, content=True)
    ascii_name = file.name.encode("ascii", "replace").decode().replace('"', "'").replace("?", "_")
    return Response(
        file.content,
        media_type="application/pdf",
        headers={
            "Content-Disposition": (
                f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(file.name)}"
            ),
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "sandbox",
            "Cache-Control": "private, no-store",
        },
    )


@router.delete("/bookings/{booking_id}/files/{file_id}")
def delete_file(booking_id: int, file_id: int, user: CurrentUser, db: DbSession) -> SessionFilesOut:
    file = _file(db, booking_id, file_id, user.id)
    if file.uploader_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, NOT_YOURS)
    db.delete(file)
    db.commit()
    return _list(db, booking_id, user.id)
