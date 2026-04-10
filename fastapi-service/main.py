from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from dotenv import load_dotenv
import os

load_dotenv()

from deps import limiter, verify_api_key  # noqa: E402 — must come after load_dotenv
from routers import scan as scan_router
from routers import treadmill as treadmill_router
from routers import ai_trainer as ai_trainer_router

app = FastAPI(title="KINETIC AI Service", version="1.0.0")
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# CORS setup
allowed_origins = os.getenv("ALLOWED_ORIGINS", "http://localhost:3000").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_methods=["*"],
    allow_headers=["*"],
    allow_credentials=True,
)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    # Never reflect request body back — prevents sensitive input leakage
    return JSONResponse(
        status_code=422,
        content={"detail": exc.errors()},
    )


@app.on_event("startup")
async def startup_event():
    gemini_key = os.getenv("GEMINI_API_KEY")
    if not gemini_key:
        raise RuntimeError("GEMINI_API_KEY environment variable is not set")
    env = os.getenv("ENVIRONMENT", "development")
    if env == "production" and not os.getenv("ALLOWED_ORIGINS"):
        raise RuntimeError("ALLOWED_ORIGINS must be set in production")


@app.get("/health")
async def health():
    return {"status": "ok", "version": "1.0.0"}


app.include_router(scan_router.router)
app.include_router(treadmill_router.router)
app.include_router(ai_trainer_router.router)
