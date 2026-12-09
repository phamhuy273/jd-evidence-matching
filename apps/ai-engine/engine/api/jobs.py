from fastapi import APIRouter, HTTPException, UploadFile, status
from engine.application.evidence.evidence_scope import retrievable_skill_names
from engine.application.jd.extractor_identity import extractor_fingerprint
from engine.application.jd.jd_skills import filter_jd_skills
from engine.contracts import ExtractSkillsRequest, ExtractSkillsData, FilterSkillsRequest, StandardResponse
from engine.infrastructure.documents import MAX_DOCUMENT_BYTES, document_text
from engine.infrastructure.gemini import extract_skill_scope_from_jd

router = APIRouter(prefix="/api/v1/jobs", tags=["Jobs"])


@router.get("/skill-capabilities")
def skill_capabilities():
    return StandardResponse(code=200, status="SUCCESS", data={
        "skills": retrievable_skill_names(), "extractor_fingerprint": extractor_fingerprint()})


@router.post("/filter-skills", response_model=StandardResponse[ExtractSkillsData])
def filter_skills(request: FilterSkillsRequest):
    return StandardResponse(code=200, status="SUCCESS",
                            data=filter_jd_skills(request.skills, request.raw_jd_text, reviewed=request.reviewed))


@router.post("/document")
def extract_document(file: UploadFile):
    try:
        content = document_text(file.filename or "", file.file.read(MAX_DOCUMENT_BYTES + 1))
    except ValueError as error:
        raise HTTPException(400, str(error)) from error
    return StandardResponse(code=200, status="SUCCESS", data={"content": content})

@router.post("/extract-skills", response_model=StandardResponse[ExtractSkillsData])
def extract_skills(request: ExtractSkillsRequest):
    """
    DOC-03 Section 4.2:
    Tiếp nhận văn bản JD, gọi Gemini
    để bóc tách danh sách kỹ năng kỹ thuật, phân loại và phân bổ trọng số.
    """
    if not request.raw_jd_text or len(request.raw_jd_text.split()) < 5:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Nội dung JD quá ngắn để trích xuất kỹ năng."
        )

    # Gọi bộ bóc tách kỹ năng qua Gemini LLM
    try:
        result = extract_skill_scope_from_jd(
            job_title=request.job_title,
            raw_jd_text=request.raw_jd_text
        )
        result.extractor_fingerprint = extractor_fingerprint()
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )
    except RuntimeError as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

    return StandardResponse(
        code=status.HTTP_200_OK,
        status="SUCCESS",
        message="Trích xuất kỹ năng từ JD thành công.",
        data=result
    )
