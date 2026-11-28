from fastapi import FastAPI
from app.core.config import get_settings


def create_app() -> FastAPI:
    settings = get_settings()
    application = FastAPI(title="CRM API", version="0.1.0", debug=False)
    application.state.settings = settings
    return application


app = create_app()
