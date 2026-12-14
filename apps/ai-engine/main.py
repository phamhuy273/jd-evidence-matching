import logging
from fastapi import FastAPI
from prometheus_fastapi_instrumentator import Instrumentator
from engine.api import jobs, matching, cv, enterprise, interviews, live_voice
from engine.config import AI_ENGINE_PORT

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger("ai-engine.main")

app = FastAPI(
    title="Evidence-based JD-GitHub Matching - AI Engine",
    description="Dịch vụ phân tích mã nguồn AST, nhúng vector BGE-M3 và đối sánh năng lực kỹ thuật với JD",
    version="1.0.0"
)

# Gắn các router nghiệp vụ
app.include_router(jobs.router)
app.include_router(matching.router)
app.include_router(cv.router)
app.include_router(enterprise.router)
app.include_router(interviews.router)
app.include_router(live_voice.router)

Instrumentator().instrument(app).expose(app, endpoint="/metrics", include_in_schema=False)

@app.get("/health", tags=["Health"])
async def health_check():
    return {
        "status": "UP",
        "service": "ai-engine",
        "version": "1.0.0"
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=AI_ENGINE_PORT, reload=True)
