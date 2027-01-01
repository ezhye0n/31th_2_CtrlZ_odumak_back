from sqlalchemy import ForeignKey, LargeBinary, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, CreatedAtMixin


class ArchiveExport(Base, CreatedAtMixin):
    __tablename__ = "archive_export"

    export_id: Mapped[int] = mapped_column(primary_key=True)
    member_id: Mapped[int] = mapped_column(
        ForeignKey("member.member_id", ondelete="CASCADE"), index=True
    )
    bookroom_id: Mapped[int] = mapped_column(
        ForeignKey("bookroom.bookroom_id", ondelete="CASCADE"), index=True
    )
    format: Mapped[str] = mapped_column(String(10))
    content: Mapped[bytes] = mapped_column(LargeBinary)
