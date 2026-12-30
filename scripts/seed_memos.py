"""메모, 클러스터 목업 데이터 시드 (FE 연동, AI 요약 테스트용).

실제 수집한 「어린 왕자」 메모 70개(experiments/memo_clustering/data/memos_v1.csv)로
목업 회원 4명, 독서방 1개, 메모, 클러스터를 만든다.

- 메모는 실제 메모 작성 로직(MemoService.create)으로 넣어서
  스포일러 자동 판정(60)이 그대로 적용된다.
- ENABLE_EMBEDDING=true면 실제 임베딩 모델로 클러스터가 만들어진다 (61).
- ENABLE_EMBEDDING=false면 클러스터가 안 생기므로,
  데이터셋의 정답 주제(label)대로 클러스터를 직접 만든다.
- 회원마다 진행 챕터가 달라 스포일러 블러(69, 70)를 확인할 수 있고,
  메모 2개는 신고로 숨김 처리된 상태로 넣는다.

실행 (repo 루트 또는 api 컨테이너 안에서):
    python -m scripts.seed_memos            # 이미 있으면 건너뜀
    python -m scripts.seed_memos --reset    # 목업 데이터를 지우고 다시 생성
    python -m scripts.seed_memos --delete   # 목업 데이터만 삭제

    docker compose exec api python -m scripts.seed_memos
"""

import argparse
import asyncio
import csv
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import delete, distinct, func, select

from app.core.database import SessionLocal, engine
from app.core.security import hash_password
from app.domains.auth.models import Member
from app.domains.book.models import Booklist
from app.domains.memo.models import Cluster, Memo
from app.domains.memo.schemas import MemoCreate
from app.domains.memo.service import MemoService
from app.domains.room.models import Bookroom, BookroomMember
from app.ml import embedder

DATA = Path(__file__).resolve().parents[1] / "experiments/memo_clustering/data/memos_v1.csv"

EMAIL_DOMAIN = "seed.odumak.test"
DEFAULT_PASSWORD = "seed1234"
ROOM_TITLE = "[목업] 어린 왕자 함께 읽기"
BOOK_TITLE = "어린 왕자"
BOOK_WRITER = "앙투안 드 생텍쥐페리"
TOTAL_CHAPTERS = 27

# 작성자 코드: (이름, 진행 챕터). 각자 메모를 쓴 마지막 챕터까지 읽은 상태로 둔다.
# 진행 챕터가 다르므로 B(14장)로 로그인하면 C(20장), D(21장)의 뒤 챕터 메모가 블러로 보인다.
AUTHORS = {
    "A": ("목업A", 27),  # 방장, 끝까지 읽음
    "B": ("목업B", 14),
    "C": ("목업C", 20),
    "D": ("목업D", 21),
}
# 신고로 숨김 처리된 상태로 넣을 메모 (작성자 외에는 본문이 비어서 보임)
HIDDEN_MEMO_IDS = {"C20-2", "B14-1"}


def seed_email(code: str) -> str:
    return f"seed-{code.lower()}@{EMAIL_DOMAIN}"


def load_rows() -> list[dict]:
    with DATA.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


async def delete_seed(db) -> bool:
    emails = [seed_email(code) for code in AUTHORS]
    member_ids = list(
        (await db.scalars(select(Member.member_id).where(Member.email.in_(emails)))).all()
    )
    room_ids = list(
        (
            await db.scalars(
                select(Bookroom.bookroom_id).where(
                    Bookroom.title == ROOM_TITLE, Bookroom.owner_id.in_(member_ids)
                )
            )
        ).all()
    )
    if not member_ids and not room_ids:
        return False
    # 메모를 먼저 지워야 클러스터(독서방 FK)와 독서방을 지울 수 있다
    await db.execute(delete(Memo).where(Memo.bookroom_id.in_(room_ids)))
    await db.execute(delete(Cluster).where(Cluster.bookroom_id.in_(room_ids)))
    await db.execute(delete(Bookroom).where(Bookroom.bookroom_id.in_(room_ids)))
    await db.execute(delete(Member).where(Member.member_id.in_(member_ids)))
    await db.commit()
    return True


async def get_or_create_book(db) -> Booklist:
    book = await db.scalar(
        select(Booklist).where(Booklist.title == BOOK_TITLE, Booklist.status == "approved")
    )
    if book is not None:
        return book
    chapters = [{"chapter_number": n, "title": f"{n}장"} for n in range(1, TOTAL_CHAPTERS + 1)]
    book = Booklist(
        title=BOOK_TITLE,
        writer=BOOK_WRITER,
        status="approved",
        chapters=json.dumps(chapters, ensure_ascii=False),
    )
    db.add(book)
    await db.flush()
    return book


async def create_seed(db, password: str) -> dict:
    now = datetime.now(UTC)
    members = {}
    for code, (name, _) in AUTHORS.items():
        member = Member(
            name=name, email=seed_email(code), pw=hash_password(password), terms_agreed_at=now
        )
        db.add(member)
        members[code] = member
    await db.flush()

    book = await get_or_create_book(db)
    room = Bookroom(
        owner_id=members["A"].member_id,
        max_capacity=10,
        book_id=book.book_id,
        title=ROOM_TITLE,
        status="OPEN",
        start_date=now - timedelta(days=7),
        end_date=now + timedelta(days=30),
        description="메모, 클러스터 테스트용 목업 독서방",
        is_public=True,
    )
    db.add(room)
    await db.flush()
    for code, (_, chapter) in AUTHORS.items():
        db.add(
            BookroomMember(
                bookroom_id=room.bookroom_id,
                member_id=members[code].member_id,
                current_chapter=chapter,
                progress_rate=round(chapter / TOTAL_CHAPTERS * 100, 1),
                status="completed" if chapter == TOTAL_CHAPTERS else "reading",
                joined_at=now - timedelta(days=7),
            )
        )
    await db.commit()

    # 실제 메모 작성 로직으로 파일 순서대로 작성
    service = MemoService(db)
    rows = load_rows()
    memo_by_row: dict[str, Memo] = {}
    for row in rows:
        body = MemoCreate(
            chapter=int(row["chapter"]),
            quote=row["quote"] or None,
            content=row["content"],
        )
        memo_by_row[row["memo_id"]] = await service.create(
            members[row["author"]].member_id, room.bookroom_id, body
        )

    # 임베딩이 꺼져 있으면 정답 주제대로 클러스터를 직접 만든다
    if not embedder.is_ready():
        clusters: dict[tuple[int, str], Cluster] = {}
        for row in rows:
            key = (int(row["chapter"]), row["label"])
            if key not in clusters:
                clusters[key] = Cluster(bookroom_id=room.bookroom_id, chapter=key[0])
                db.add(clusters[key])
        await db.flush()
        for row in rows:
            memo = await db.get(Memo, memo_by_row[row["memo_id"]].memo_id)
            memo.cluster_id = clusters[(int(row["chapter"]), row["label"])].cluster_id

    for memo_key in HIDDEN_MEMO_IDS:
        memo = await db.get(Memo, memo_by_row[memo_key].memo_id)
        memo.is_hidden = True
    await db.commit()

    cluster_count = await db.scalar(
        select(func.count(distinct(Memo.cluster_id))).where(Memo.bookroom_id == room.bookroom_id)
    )
    spoiler_count = sum(1 for m in memo_by_row.values() if m.is_spoiler)
    return {
        "room_id": room.bookroom_id,
        "members": {seed_email(c): m.member_id for c, m in members.items()},
        "memo_count": len(memo_by_row),
        "cluster_count": cluster_count,
        "spoiler_count": spoiler_count,
        "hidden_memo_ids": sorted(memo_by_row[k].memo_id for k in HIDDEN_MEMO_IDS),
        "cluster_source": "embedding" if embedder.is_ready() else "label",
    }


async def main() -> None:
    parser = argparse.ArgumentParser(description="메모, 클러스터 목업 데이터 시드")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--reset", action="store_true", help="목업 데이터를 지우고 다시 생성")
    group.add_argument("--delete", action="store_true", help="목업 데이터만 삭제")
    parser.add_argument("--password", default=DEFAULT_PASSWORD, help="목업 계정 비밀번호")
    args = parser.parse_args()

    embedder.load_model()
    try:
        async with SessionLocal() as db:
            if args.delete or args.reset:
                deleted = await delete_seed(db)
                print("목업 데이터 삭제" if deleted else "삭제할 목업 데이터 없음")
                if args.delete:
                    return
            elif await db.scalar(select(Member).where(Member.email == seed_email("A"))):
                print("목업 데이터가 이미 있습니다. 다시 만들려면 --reset을 쓰세요.")
                return

            result = await create_seed(db, args.password)
    finally:
        await engine.dispose()

    print(f"독서방 room_id={result['room_id']} ({ROOM_TITLE})")
    print(f"메모 {result['memo_count']}개, 스포일러 판정 {result['spoiler_count']}개")
    print(f"클러스터 {result['cluster_count']}개 (만든 방식: {result['cluster_source']})")
    print(f"숨김 메모 memo_id={result['hidden_memo_ids']}")
    print(f"로그인 계정 (비밀번호: {args.password})")
    for code, (name, chapter) in AUTHORS.items():
        email = seed_email(code)
        print(f"  {email}  {name}, 진행 {chapter}장, member_id={result['members'][email]}")


if __name__ == "__main__":
    asyncio.run(main())
