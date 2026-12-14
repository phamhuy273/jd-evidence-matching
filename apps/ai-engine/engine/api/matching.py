from uuid import UUID
from engine.infrastructure import postgres
from fastapi import APIRouter, HTTPException, status
from engine.contracts import TaskStatusData, StandardResponse
from engine.application.workflows.tasks import QUEUE_CONNECTION_ERRORS, matching_task_status

router = APIRouter(prefix="/api/v1/matching", tags=["Matching"])


@router.get("/tasks/{task_id}/status", response_model=StandardResponse[TaskStatusData])
def get_task_status(task_id: str):
    """Truy vấn trạng thái thực thi hiện tại của tác vụ Celery để cập nhật tiến trình."""
    try:
        rid = UUID(task_id)
    except ValueError:
        rid = None
    if rid:
        with postgres.connect() as conn, conn.cursor() as cur:
            cur.execute("""SELECT r.status,r.progress FROM evaluation_runs r
                           JOIN candidates c ON c.id=r.candidate_id WHERE r.id=%s AND c.status<>'WITHDRAWN'""", (rid,))
            row = cur.fetchone()
        if row:
            state, progress = row
            status_name = {"SUCCEEDED": "COMPLETED", "QUEUED": "PROCESSING",
                           "RUNNING": "PROCESSING"}.get(state, "FAILED")
            return StandardResponse(code=200, status="SUCCESS", message="Trạng thái đối sánh",
                data=TaskStatusData(task_id=task_id, progress_status=status_name, progress_percent=progress,
                                    error="Lượt đối sánh đã dừng." if status_name=="FAILED" else None))
    try:
        task_info = matching_task_status(task_id)
    except QUEUE_CONNECTION_ERRORS as exc:
        raise HTTPException(status_code=503, detail="Hàng đợi đối sánh chưa sẵn sàng.") from exc
    if task_info is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Không tìm thấy task_id: {task_id}"
        )

    return StandardResponse(
        code=status.HTTP_200_OK,
        status="SUCCESS",
        message="Truy vấn trạng thái tác vụ thành công.",
        data=TaskStatusData(
            task_id=task_id,
            progress_status=task_info["progress_status"],
            error=task_info.get("error"),
            progress_percent=task_info["progress_percent"]
        )
    )
