from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse

from app.core.config import settings
from app.db.database import init_db
from app.routes.prediction import router as prediction_router
from app.services.model_service import model_service


@asynccontextmanager
async def lifespan(app: FastAPI):
    model_service.load_models()
    init_db(model_service=model_service)
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(prediction_router)


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def serve_frontend():
    html_file = Path(__file__).parent / "static" / "index.html"
    return html_file.read_text(encoding="utf-8")
