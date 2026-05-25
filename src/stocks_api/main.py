"""FastAPI application entry point."""

from fastapi import FastAPI


def create_app() -> FastAPI:
    """Application factory — kept separate from module-level `app` for testability."""
    application = FastAPI(
        title="Stocks REST API",
        version="0.1.0",
        description="CIAL D&B Python backend assignment.",
    )

    @application.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return application


app = create_app()
