from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from xml.etree import ElementTree

import pytest
from sqlalchemy.exc import SQLAlchemyError

from app.common.exceptions import AppException, NotFound
from app.domains.mypage.render import render_export
from app.domains.mypage.schemas import TimelineMemo
from app.domains.mypage.service import MypageService


def make_service():
    service = MypageService(AsyncMock())
    service.repo = MagicMock()
    service.repo.get_member = AsyncMock(
        return_value=SimpleNamespace(member_id=1, name="책방지기", email="reader@example.com")
    )
    service.repo.get_room = AsyncMock(return_value=SimpleNamespace(title="함께 읽기"))
    service.repo.room_membership = AsyncMock(return_value=SimpleNamespace(member_status="active"))
    service.repo.personal_memos = AsyncMock(
        return_value=[
            SimpleNamespace(
                memo_id=3,
                chapter=2,
                page=12,
                quote="문장",
                content="내 생각",
                created_at=datetime(2026, 1, 1, tzinfo=UTC),
            )
        ]
    )
    service.repo.save_export = AsyncMock()
    return service


async def test_profile_and_timeline():
    service = make_service()
    assert (await service.profile(1)).name == "책방지기"
    memos = await service.timeline(2, 1)
    assert memos[0].memo_id == 3
    service.repo.personal_memos.assert_awaited_once_with(2, 1)


async def test_missing_room():
    service = make_service()
    service.repo.get_room.return_value = None
    with pytest.raises(NotFound) as exc:
        await service.timeline(2, 1)
    assert exc.value.code == "ROOM_NOT_FOUND"


@pytest.mark.parametrize("format", ["pdf", "image", "text"])
def test_export_formats(format):
    memo = TimelineMemo(
        memo_id=1,
        chapter=1,
        page=None,
        quote=None,
        content="한글 <메모>",
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
    )
    content = render_export("독서방", [memo], format)
    if format == "pdf":
        assert content.startswith(b"%PDF")
    elif format == "image":
        assert ElementTree.fromstring(content).tag.endswith("svg")
        assert "한글 &lt;메모&gt;" in content.decode()
    else:
        assert "한글 <메모>" in content.decode()


async def test_create_export_persists_generated_content():
    service = make_service()

    async def save(export):
        export.export_id = 9

    service.repo.save_export.side_effect = save
    result = await service.create_export(2, 1, "text")
    assert result.export_id == 9
    export = service.repo.save_export.await_args.args[0]
    assert export.bookroom_id == 2
    assert "내 생각" in export.content.decode()


async def test_create_export_reports_storage_failure():
    service = make_service()
    service.repo.save_export.side_effect = SQLAlchemyError("storage failed")

    with pytest.raises(AppException) as exc:
        await service.create_export(2, 1, "text")

    assert exc.value.status_code == 500
    assert exc.value.code == "EXPORT_FAILED"
    assert "다시 시도" in exc.value.message
