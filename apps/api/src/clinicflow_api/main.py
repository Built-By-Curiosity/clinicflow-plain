from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from clinicflow_api.api.routes import appointments, auth, doctors, patients, reminders, users
from clinicflow_api.core.config import get_settings
from clinicflow_api.core.logging import configure_logging, get_logger
from clinicflow_api.schemas import HealthResponse

log = get_logger(__name__)


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="ClinicFlow API", version="0.0.0")

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/health", response_model=HealthResponse, tags=["system"])
    def health() -> HealthResponse:
        return HealthResponse(status="ok", service="clinicflow-api")

    for module in (auth, users, doctors, patients, appointments, reminders):
        app.include_router(module.router)

    @app.exception_handler(Exception)
    async def unhandled(_request: Request, exc: Exception) -> JSONResponse:
        # Log the exception type only: messages may contain request data (patient fields).
        log.error("unhandled error", extra={"meta": {"error_type": type(exc).__name__}})
        return JSONResponse(status_code=500, content={"detail": "Internal server error"})

    return app


def app_factory() -> FastAPI:
    """Uvicorn entry point: `uvicorn clinicflow_api.main:app_factory --factory`."""
    configure_logging()
    return create_app()
