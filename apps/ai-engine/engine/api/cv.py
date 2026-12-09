"""API endpoint đọc CV (PDF) để trích xuất thông tin ứng viên và danh sách kho GitHub."""

import logging

from fastapi import APIRouter, File, HTTPException, UploadFile, status

from engine.contracts import CVExtractData, StandardResponse
from engine.infrastructure.pdf import InvalidCvPdf, extract_cv_info

logger = logging.getLogger("ai-engine.routers.cv")

router = APIRouter(prefix="/api/v1/cv", tags=["CV Processing"])


@router.post("/extract", response_model=StandardResponse[CVExtractData])
async def extract_cv_endpoint(file: UploadFile = File(...)):
    """Upload file CV (PDF) -> trả về thông tin ứng viên và danh sách GitHub repos."""
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Hệ thống hiện tại chỉ hỗ trợ định dạng file PDF."
        )

    try:
        content = await file.read()
        extracted_data = extract_cv_info(content)

        return StandardResponse(
            code=status.HTTP_200_OK,
            status="SUCCESS",
            message="Bóc tách thông tin CV thành công.",
            data=extracted_data
        )
    except InvalidCvPdf as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception:
        logger.exception("Lỗi xử lý file CV")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Không thể xử lý tệp CV. Vui lòng thử lại."
        )
