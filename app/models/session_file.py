"""PDFs for the preparation of a session (#55, weekly of 2.12.2026): a case, a CV. In Postgres as
bytea, no file storage on Azure. Only the two students of the booking see them; they go 7 days
after the session, at once with a cancellation, and with the booking or the account (CASCADE)."""

from datetime import datetime

from sqlalchemy import ForeignKey, Integer, LargeBinary, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models._columns import created_at


class SessionFile(Base):
    __tablename__ = "session_files"

    id: Mapped[int] = mapped_column(primary_key=True)
    booking_id: Mapped[int] = mapped_column(
        ForeignKey("bookings.id", ondelete="CASCADE"), index=True
    )
    # #52: deleting an account takes its files along
    uploader_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(100))  # cleaned (services/session_files.clean_name)
    size: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    # deferred: lists and counts never load up to 5 MB per row; only the download reads it
    content: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    created_at: Mapped[datetime] = created_at()
