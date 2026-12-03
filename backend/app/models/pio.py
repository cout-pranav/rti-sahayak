"""Curated PIO directory ORM model and SQLite FTS5 virtual table + sync triggers."""

from datetime import datetime, timezone

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class PIODirectory(Base):
    """Curated Public Information Officer & First Appellate Authority directory."""

    __tablename__ = "pio_directory"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tier: Mapped[str] = mapped_column(String(16), nullable=False, index=True)  # central | state | municipal
    state_code: Mapped[str | None] = mapped_column(String(16), nullable=True, index=True)
    district: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    ministry_or_dept: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    public_authority: Mapped[str] = mapped_column(String(255), nullable=False)
    pio_designation: Mapped[str] = mapped_column(String(255), nullable=False)
    pio_address: Mapped[str] = mapped_column(Text, nullable=False)
    pio_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    faa_designation: Mapped[str | None] = mapped_column(String(255), nullable=True)
    faa_address: Mapped[str | None] = mapped_column(Text, nullable=True)
    portal_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    keywords: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )


PIO_FTS_DDL: tuple[str, ...] = (
    """
    CREATE VIRTUAL TABLE IF NOT EXISTS pio_fts USING fts5(
        ministry_or_dept,
        public_authority,
        pio_designation,
        district,
        state_code,
        keywords,
        content='pio_directory',
        content_rowid='id'
    );
    """.strip(),
    """
    CREATE TRIGGER IF NOT EXISTS pio_directory_ai AFTER INSERT ON pio_directory BEGIN
        INSERT INTO pio_fts(rowid, ministry_or_dept, public_authority, pio_designation, district, state_code, keywords)
        VALUES (new.id, new.ministry_or_dept, new.public_authority, new.pio_designation, new.district, new.state_code, new.keywords);
    END;
    """.strip(),
    """
    CREATE TRIGGER IF NOT EXISTS pio_directory_ad AFTER DELETE ON pio_directory BEGIN
        INSERT INTO pio_fts(pio_fts, rowid, ministry_or_dept, public_authority, pio_designation, district, state_code, keywords)
        VALUES ('delete', old.id, old.ministry_or_dept, old.public_authority, old.pio_designation, old.district, old.state_code, old.keywords);
    END;
    """.strip(),
    """
    CREATE TRIGGER IF NOT EXISTS pio_directory_au AFTER UPDATE ON pio_directory BEGIN
        INSERT INTO pio_fts(pio_fts, rowid, ministry_or_dept, public_authority, pio_designation, district, state_code, keywords)
        VALUES ('delete', old.id, old.ministry_or_dept, old.public_authority, old.pio_designation, old.district, old.state_code, old.keywords);
        INSERT INTO pio_fts(rowid, ministry_or_dept, public_authority, pio_designation, district, state_code, keywords)
        VALUES (new.id, new.ministry_or_dept, new.public_authority, new.pio_designation, new.district, new.state_code, new.keywords);
    END;
    """.strip(),
)

PIO_FTS_DROP_DDL: tuple[str, ...] = (
    "DROP TRIGGER IF EXISTS pio_directory_au;",
    "DROP TRIGGER IF EXISTS pio_directory_ad;",
    "DROP TRIGGER IF EXISTS pio_directory_ai;",
    "DROP TABLE IF EXISTS pio_fts;",
)
