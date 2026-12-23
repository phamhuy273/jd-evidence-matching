"""Internal authenticated endpoints for Evi interview session scope and health."""

import hmac
import os
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Response, UploadFile
from pydantic import BaseModel

from engine.application.interview import learning_memory, tools
from engine.infrastructure import gemini_voice, interview_store, postgres

router = APIRouter(prefix="/api/v1/internal/interviews", tags=["Evi Internal"])


def _flag(name: str) -> bool:
    return os.getenv(name, "false").strip().lower() in ("1", "true", "yes", "on")


def require_internal_auth(x_internal_token: str | None = Header(default=None, alias="X-Internal-Token")) -> None:
    expected = os.getenv("EVI_INTERNAL_TOKEN", "").strip()
    if not expected:
        raise HTTPException(status_code=401, detail="Chưa cấu hình mã xác thực nội bộ Evi.")
    if x_internal_token is None or not x_internal_token.strip():
        raise HTTPException(status_code=401, detail="Thiếu mã xác thực nội bộ.")
    if not hmac.compare_digest(x_internal_token.strip(), expected):
        raise HTTPException(status_code=403, detail="Mã xác thực nội bộ không hợp lệ.")


class VerifyScopeRequest(BaseModel):
    mode: str
    owner_user_id: UUID
    organization_id: UUID | None = None


class VoiceSpeechInternalRequest(BaseModel):
    text: str
    language: str = "vi"


@router.post("/voice/speech", dependencies=[Depends(require_internal_auth)])
def internal_synthesize_speech(request: VoiceSpeechInternalRequest):
    if not _flag("EVI_ENABLED") or not _flag("EVI_VOICE_ENABLED"):
        raise HTTPException(status_code=403, detail="Tính năng giọng nói Evi chưa được bật.")
    try:
        res = gemini_voice.synthesize_speech(request.text, language=request.language)
    except gemini_voice.VoiceProviderError as err:
        raise HTTPException(status_code=err.status_code, detail=err.message)
    return Response(
        content=res["audio_bytes"],
        media_type=res["content_type"],
        headers={
            "Cache-Control": "no-store, max-age=0",
            "X-Content-Type-Options": "nosniff",
            "X-Evi-Model": str(res["model_id"]),
            "X-Evi-Latency-Ms": str(res["latency_ms"]),
        },
    )


@router.post("/voice/transcriptions", dependencies=[Depends(require_internal_auth)])
async def internal_transcribe_audio(
    audio: UploadFile = File(...),
    language: str = Form("vi"),
):
    if not _flag("EVI_ENABLED") or not _flag("EVI_VOICE_ENABLED"):
        raise HTTPException(status_code=403, detail="Tính năng giọng nói Evi chưa được bật.")
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await audio.read(256 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > gemini_voice.MAX_AUDIO_BYTES:
            raise HTTPException(status_code=413, detail="Đoạn âm thanh vượt quá giới hạn 8 MiB mỗi lượt.")
        chunks.append(chunk)
    raw_bytes = b"".join(chunks)
    try:
        res = gemini_voice.transcribe_audio(raw_bytes, audio.content_type or "", language=language)
    except gemini_voice.VoiceProviderError as err:
        raise HTTPException(status_code=err.status_code, detail=err.message)
    return {"code": 200, "status": "SUCCESS", "data": res}


class LearningPathRequest(BaseModel):
    owner_user_id: UUID
    skills: list[str]


@router.post("/learning-path", dependencies=[Depends(require_internal_auth)])
def student_learning_path(request: LearningPathRequest):
    """The caller has already checked that this student owns the application the skills come from."""
    if not _flag("EVI_ENABLED") or not _flag("EVI_STUDENT_ENABLED"):
        raise HTTPException(status_code=403, detail="Chế độ luyện phỏng vấn cho sinh viên chưa được bật.")
    with postgres.connect() as conn, conn.cursor() as cur:
        path = learning_memory.learning_path(cur, str(request.owner_user_id), request.skills[:60])
    return {"code": 200, "status": "SUCCESS", "data": path}


class ExecuteToolRequest(BaseModel):
    mode: str
    owner_user_id: UUID
    organization_id: UUID | None = None
    turn_id: UUID | None = None
    tool: Literal["read_evidence", "find_symbol", "read_context", "search_code"]
    skill_key: str | None = None
    evidence_indices: list[int] | None = None
    source_key: str | None = None
    symbol_name: str | None = None
    query: str | None = None


@router.get("/health", dependencies=[Depends(require_internal_auth)])
def evi_internal_health():
    return {
        "code": 200,
        "status": "SUCCESS",
        "data": {
            "evi_enabled": _flag("EVI_ENABLED"),
            "evi_student_enabled": _flag("EVI_STUDENT_ENABLED"),
            "evi_voice_enabled": _flag("EVI_VOICE_ENABLED"),
            "evi_realtime_enabled": _flag("EVI_REALTIME_ENABLED"),
        },
    }


@router.post("/sessions/{session_id}/verify-scope", dependencies=[Depends(require_internal_auth)])
def verify_session_scope(session_id: UUID, request: VerifyScopeRequest):
    with postgres.connect() as conn, conn.cursor() as cur:
        scope = interview_store.verify_session_scope(
            cur,
            str(session_id),
            request.mode,
            str(request.owner_user_id),
            str(request.organization_id) if request.organization_id else None,
        )
    if scope is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy phiên phỏng vấn trong phạm vi cho phép.")
    return {"code": 200, "status": "SUCCESS", "data": scope}


@router.post("/sessions/{session_id}/tools/execute", dependencies=[Depends(require_internal_auth)])
def execute_interview_tool(session_id: UUID, request: ExecuteToolRequest):
    if not _flag("EVI_ENABLED"):
        raise HTTPException(status_code=403, detail="Tính năng Evi chưa được bật.")
    mode = (request.mode or "").strip().upper()
    if mode == "STUDENT" and not _flag("EVI_STUDENT_ENABLED"):
        raise HTTPException(status_code=403, detail="Chế độ luyện phỏng vấn cho sinh viên chưa được bật.")

    turn_id_str = str(request.turn_id) if request.turn_id else None
    with postgres.connect() as conn, conn.cursor() as cur:
        scope = interview_store.load_verified_scope(
            cur,
            str(session_id),
            mode,
            str(request.owner_user_id),
            str(request.organization_id) if request.organization_id else None,
        )
        if scope is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy phiên phỏng vấn trong phạm vi cho phép.")
        if turn_id_str is not None and interview_store.verify_turn_for_session(cur, str(session_id), turn_id_str) is None:
            raise HTTPException(status_code=404, detail="Lượt phỏng vấn không tồn tại hoặc đã bị hủy.")

        if request.tool == "read_evidence":
            if not request.skill_key:
                raise HTTPException(status_code=422, detail="Thiếu skill_key cho read_evidence.")
            result = tools.read_evidence(
                cur, scope, turn_id_str, request.skill_key, evidence_indices=request.evidence_indices
            )
        elif request.tool == "find_symbol":
            if not request.source_key or not request.symbol_name:
                raise HTTPException(status_code=422, detail="Thiếu source_key hoặc symbol_name cho find_symbol.")
            result = tools.find_symbol(cur, scope, turn_id_str, request.source_key, request.symbol_name)
        elif request.tool == "read_context":
            if not request.source_key:
                raise HTTPException(status_code=422, detail="Thiếu source_key cho read_context.")
            result = tools.read_context(cur, scope, turn_id_str, request.source_key)
        elif request.tool == "search_code":
            if not request.skill_key or not request.query:
                raise HTTPException(status_code=422, detail="Thiếu skill_key hoặc query cho search_code.")
            result = tools.search_code(cur, scope, turn_id_str, request.skill_key, request.query)
        else:
            raise HTTPException(status_code=422, detail="Công cụ không hợp lệ.")

        seq = interview_store.append_event(
            cur,
            scope.session_id,
            turn_id_str,
            tool=result.tool,
            status=result.status,
            result_count=len(result.sources),
            elapsed_ms=result.elapsed_ms,
            reason_code=result.reason_code,
            source_keys=[s.source_key for s in result.sources],
        )

    payload = result.to_dict()
    payload["event_seq"] = seq
    return {"code": 200, "status": "SUCCESS", "data": payload}
