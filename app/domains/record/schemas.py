from pydantic import BaseModel


class RecordCreateResponse(BaseModel):
    record_id: int


class TopScene(BaseModel):
    chapter: int
    memo_count: int


class MyTraceItem(BaseModel):
    trace_id: int
    content: str
    image_url: str


class RecordDetailResponse(BaseModel):
    record_id: int
    top_scene: TopScene
    my_traces: list[MyTraceItem]
    ai_summary: str | None = None
