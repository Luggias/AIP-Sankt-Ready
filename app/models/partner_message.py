"""Messages between two students who had a session together (#91). They stay until one of the two
deletes their account; the rules: app/services/partners.py."""

from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models._columns import created_at, tz_datetime


class PartnerMessage(Base):
    __tablename__ = "partner_messages"
    __table_args__ = (
        CheckConstraint("sender_id <> recipient_id", name="not_to_oneself"),
        CheckConstraint("length(text) BETWEEN 1 AND 1000", name="text_length"),
        # one direction of a pair, newest first; also the messages of a day (sent_today)
        Index("ix_partner_messages_pair", "sender_id", "recipient_id", "id"),
        # the number in the header, on every page
        Index(
            "ix_partner_messages_unread",
            "recipient_id",
            postgresql_where=text("read_at IS NULL"),
            sqlite_where=text("read_at IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    # A deleted account keeps its row (#52), so CASCADE alone deletes nothing: accounts.erase does.
    sender_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    recipient_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    text: Mapped[str] = mapped_column(Text)  # cleaned (services/partners.clean)
    created_at: Mapped[datetime] = created_at()
    # when the recipient had it on the screen; the sender is not told
    read_at: Mapped[datetime | None] = tz_datetime(nullable=True)
