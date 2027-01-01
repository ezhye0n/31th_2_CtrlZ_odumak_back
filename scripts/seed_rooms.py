"""독서방, 책 목업 데이터 시드 (FE 연동 테스트용).

scripts/seed_memos.py가 만든 목업 회원 A~D에 이어서
목업 회원 E, 책 4권(승인 3, 승인 대기 1), 독서방 4개를 만든다.

- 데미안 공개방: D 방장, 공개방 참여 테스트
- 데미안 비공개방: A 방장, 비밀번호 1234, 비밀번호·초대코드 참여와 잠금 테스트
- 노인과 바다 정원 마감방: C 방장 + D, 정원 2명이라 대기 등록·우선참여권 테스트
- 변신 종료된 방: A 방장, 종료된 방 에러와 목록 제외 테스트
- 노인과 바다는 목차 없이 넣어서 방 만들 때 목차 입력을 확인할 수 있다.

seed_memos를 먼저 실행해야 한다. --reset은 이 스크립트가 만든 방과 목업 회원 E,
승인 대기 책을 지우고, 노인과 바다 목차를 비운 뒤 다시 만든다.
(비밀번호 잠금은 서버 메모리에 있어서 서버를 재시작해야 풀린다.)

실행 (repo 루트 또는 api 컨테이너 안에서):
    python -m scripts.seed_rooms            # 이미 있으면 건너뜀
    python -m scripts.seed_rooms --reset    # 목업 데이터를 지우고 다시 생성
    python -m scripts.seed_rooms --delete   # 목업 데이터만 삭제

    docker compose exec api python -m scripts.seed_memos
    docker compose exec api python -m scripts.seed_rooms
"""

import argparse
import asyncio
import json
import sys
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, or_, select, update

from app.core.database import SessionLocal, engine
from app.core.security import hash_password
from app.domains.auth.models import Member
from app.domains.book.models import Booklist
from app.domains.memo.models import Cluster, Memo
from app.domains.room.models import Bookroom, BookroomMember

EMAIL_DOMAIN = "seed.odumak.test"
DEFAULT_PASSWORD = "seed1234"
ROOM_PASSWORD = "1234"
MEMBER_E_NAME = "목업E"

PENDING_BOOK_TITLE = "[목업] 승인 대기 책"
PENDING_BOOK_WRITER = "목업 작가"

# 승인된 책: 제목 -> (작가, 목차 제목 목록). 목차가 비어 있으면 방 만들 때 입력한다.
BOOKS = {
    "데미안": (
        "헤르만 헤세",
        [
            "두 세계",
            "카인",
            "예수 옆에 매달린 도둑",
            "베아트리체",
            "새는 알에서 나오려고 투쟁한다",
            "야곱의 싸움",
            "에바 부인",
            "종말의 시작",
        ],
    ),
    "변신": ("프란츠 카프카", ["1부", "2부", "3부"]),
    "노인과 바다": ("어니스트 헤밍웨이", []),
}
NO_CHAPTER_BOOK = "노인과 바다"

# 독서방: 방장과 참여자는 목업 회원 코드, chapters는 참여자별 진행 챕터
ROOMS = [
    {
        "title": "[목업] 데미안 공개방",
        "book": "데미안",
        "owner": "D",
        "is_public": True,
        "max_capacity": 6,
        "members": {"D": 2},
        "closed": False,
        "description": "공개방 참여 테스트용 목업 독서방",
        "rule": "한 주에 두 장씩 읽어요.",
    },
    {
        "title": "[목업] 데미안 비공개방",
        "book": "데미안",
        "owner": "A",
        "is_public": False,
        "max_capacity": 5,
        "members": {"A": 1},
        "closed": False,
        "description": "비밀번호·초대코드 참여 테스트용 목업 독서방",
        "rule": "비공개방 규칙: 스포일러는 메모로만 남겨요.",
    },
    {
        "title": "[목업] 노인과 바다 정원 마감방",
        "book": "노인과 바다",
        "owner": "C",
        "is_public": True,
        "max_capacity": 2,
        "members": {"C": 0, "D": 0},
        "closed": False,
        "description": "대기 등록·우선참여권 테스트용 목업 독서방 (정원 마감)",
        "rule": None,
    },
    {
        "title": "[목업] 변신 종료된 방",
        "book": "변신",
        "owner": "A",
        "is_public": True,
        "max_capacity": 5,
        "members": {"A": 3},
        "closed": True,
        "description": "종료된 방 테스트용 목업 독서방",
        "rule": None,
    },
]
ROOM_TITLES = [room["title"] for room in ROOMS]


def seed_email(code: str) -> str:
    return f"seed-{code.lower()}@{EMAIL_DOMAIN}"


async def get_seed_members(db) -> dict[str, Member]:
    # seed_memos가 만든 목업 회원 A~D
    members = {}
    for code in "ABCD":
        member = await db.scalar(select(Member).where(Member.email == seed_email(code)))
        if member is not None:
            members[code] = member
    return members


async def delete_rooms(db, room_ids: list[int]) -> None:
    # 메모를 먼저 지워야 클러스터(독서방 FK)와 독서방을 지울 수 있다
    if not room_ids:
        return
    await db.execute(delete(Memo).where(Memo.bookroom_id.in_(room_ids)))
    await db.execute(delete(Cluster).where(Cluster.bookroom_id.in_(room_ids)))
    await db.execute(delete(Bookroom).where(Bookroom.bookroom_id.in_(room_ids)))


async def delete_seed(db) -> bool:
    member_e_id = await db.scalar(select(Member.member_id).where(Member.email == seed_email("E")))
    pending_book_ids = list(
        (
            await db.scalars(select(Booklist.book_id).where(Booklist.title == PENDING_BOOK_TITLE))
        ).all()
    )
    # 목업 방 + 목업E가 테스트 중 만든 방 + 승인 대기 책으로 만든 방
    conditions = [Bookroom.title.in_(ROOM_TITLES)]
    if member_e_id is not None:
        conditions.append(Bookroom.owner_id == member_e_id)
    if pending_book_ids:
        conditions.append(Bookroom.book_id.in_(pending_book_ids))
    room_ids = list((await db.scalars(select(Bookroom.bookroom_id).where(or_(*conditions)))).all())
    if member_e_id is None and not pending_book_ids and not room_ids:
        return False

    await delete_rooms(db, room_ids)
    if pending_book_ids:
        await db.execute(delete(Booklist).where(Booklist.book_id.in_(pending_book_ids)))
    if member_e_id is not None:
        await db.execute(delete(Member).where(Member.member_id == member_e_id))
    # 방 만들 때 목차를 입력하는 테스트를 다시 할 수 있도록 목차를 비운다
    await db.execute(
        update(Booklist)
        .where(Booklist.title == NO_CHAPTER_BOOK, Booklist.status == "approved")
        .values(chapters=None)
    )
    await db.commit()
    return True


async def get_or_create_book(db, title: str) -> Booklist:
    writer, chapter_titles = BOOKS[title]
    book = await db.scalar(
        select(Booklist).where(Booklist.title == title, Booklist.status == "approved")
    )
    if book is not None:
        return book
    chapters = None
    if chapter_titles:
        chapters = json.dumps(
            [
                {"chapter_number": n, "title": chapter}
                for n, chapter in enumerate(chapter_titles, start=1)
            ],
            ensure_ascii=False,
        )
    book = Booklist(title=title, writer=writer, status="approved", chapters=chapters)
    db.add(book)
    await db.flush()
    return book


async def create_seed(db, members: dict[str, Member], password: str) -> dict:
    now = datetime.now(UTC)
    member_e = Member(
        name=MEMBER_E_NAME,
        email=seed_email("E"),
        pw=hash_password(password),
        terms_agreed_at=now,
    )
    db.add(member_e)
    await db.flush()
    members = {**members, "E": member_e}

    books = {title: await get_or_create_book(db, title) for title in BOOKS}
    pending_book = Booklist(
        title=PENDING_BOOK_TITLE,
        writer=PENDING_BOOK_WRITER,
        status="pending",
        request_count=1,
        requester_id=member_e.member_id,
    )
    db.add(pending_book)
    await db.flush()

    rooms = {}
    for spec in ROOMS:
        book = books[spec["book"]]
        total_chapters = len(BOOKS[spec["book"]][1])
        if spec["closed"]:
            start_date, end_date = now - timedelta(days=40), now - timedelta(days=10)
        else:
            start_date, end_date = now - timedelta(days=3), now + timedelta(days=30)
        room = Bookroom(
            owner_id=members[spec["owner"]].member_id,
            max_capacity=spec["max_capacity"],
            book_id=book.book_id,
            title=spec["title"],
            status="CLOSED" if spec["closed"] else "OPEN",
            password=None if spec["is_public"] else hash_password(ROOM_PASSWORD),
            start_date=start_date,
            end_date=end_date,
            description=spec["description"],
            rule=spec["rule"],
            is_public=spec["is_public"],
        )
        db.add(room)
        await db.flush()
        for code, chapter in spec["members"].items():
            completed = total_chapters > 0 and chapter == total_chapters
            progress = round(chapter / total_chapters * 100, 1) if total_chapters else 0
            db.add(
                BookroomMember(
                    bookroom_id=room.bookroom_id,
                    member_id=members[code].member_id,
                    current_chapter=chapter,
                    progress_rate=progress,
                    status="completed" if completed else "reading",
                    member_status="active",
                    joined_at=start_date,
                )
            )
        rooms[spec["title"]] = room.bookroom_id
    await db.commit()

    return {
        "member_e_id": member_e.member_id,
        "books": {title: book.book_id for title, book in books.items()},
        "pending_book_id": pending_book.book_id,
        "rooms": rooms,
    }


async def main() -> None:
    parser = argparse.ArgumentParser(description="독서방, 책 목업 데이터 시드")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--reset", action="store_true", help="목업 데이터를 지우고 다시 생성")
    group.add_argument("--delete", action="store_true", help="목업 데이터만 삭제")
    parser.add_argument("--password", default=DEFAULT_PASSWORD, help="목업 계정 비밀번호")
    args = parser.parse_args()

    try:
        async with SessionLocal() as db:
            if args.delete or args.reset:
                deleted = await delete_seed(db)
                print("목업 데이터 삭제" if deleted else "삭제할 목업 데이터 없음")
                if args.delete:
                    return
            elif await db.scalar(select(Member).where(Member.email == seed_email("E"))):
                print("목업 데이터가 이미 있습니다. 다시 만들려면 --reset을 쓰세요.")
                return

            members = await get_seed_members(db)
            missing = [seed_email(code) for code in "ABCD" if code not in members]
            if missing:
                print(f"목업 회원이 없습니다: {', '.join(missing)}")
                print("먼저 python -m scripts.seed_memos 를 실행하세요.")
                sys.exit(1)

            result = await create_seed(db, members, args.password)
    finally:
        await engine.dispose()

    for title, book_id in result["books"].items():
        print(f"책 book_id={book_id} ({title})")
    print(f"승인 대기 책 book_id={result['pending_book_id']} ({PENDING_BOOK_TITLE})")
    for title, room_id in result["rooms"].items():
        print(f"독서방 room_id={room_id} ({title})")
    print(f"비공개방 비밀번호: {ROOM_PASSWORD}")
    print(
        f"로그인 계정 (비밀번호: {args.password}) {seed_email('E')}  "
        f"{MEMBER_E_NAME}, member_id={result['member_e_id']}"
    )


if __name__ == "__main__":
    asyncio.run(main())
