from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

import httpx
from fastapi import Body, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from . import database
from .ai_providers import get_provider, normalize_provider_name
from .config import settings
from .document_parser import UnsupportedDocumentError, extract_document
from .exporter import build_xlsx
from .provider_catalog import public_runtime_config


@asynccontextmanager
async def lifespan(_app: FastAPI):
    database.init_db()
    yield


app = FastAPI(title="AI Market Matrix", version="0.2.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory=settings.web_dir), name="static")


@app.get("/")
def index() -> FileResponse:
    return FileResponse(settings.web_dir / "index.html")


@app.get("/api/health")
def health() -> dict:
    runtime_config = database.get_runtime_config()
    return {
        "ok": True,
        "database": str(settings.database_path),
        "default_provider": runtime_config.get("default_provider", "demo"),
    }


@app.get("/api/config")
def get_config() -> dict:
    return public_runtime_config(database.get_runtime_config())


@app.post("/api/config")
def save_config(payload: dict = Body(...)) -> dict:
    provider_name = normalize_provider_name(payload.get("provider", ""))
    if not provider_name:
        raise HTTPException(status_code=400, detail="Proveedor no valido.")

    runtime_config = database.save_provider_config(
        provider_name,
        api_key=payload.get("api_key"),
        model=payload.get("model"),
        base_url=payload.get("base_url"),
        options=payload.get("options"),
        set_as_default=bool(payload.get("set_as_default")),
    )
    return public_runtime_config(runtime_config)


@app.post("/api/config/test")
async def test_config(payload: dict = Body(...)) -> dict:
    provider_name = normalize_provider_name(payload.get("provider", ""))
    runtime_config = database.get_runtime_config()
    if provider_name not in runtime_config["providers"]:
        raise HTTPException(status_code=400, detail="Proveedor no valido.")

    current = runtime_config["providers"][provider_name]
    provider_config = {
        "api_key": payload.get("api_key", current.get("api_key", "")),
        "model": payload.get("model", current.get("model", "")),
        "base_url": payload.get("base_url", current.get("base_url", "")),
        "options": {
            **(current.get("options") or {}),
            **(payload.get("options") or {}),
        },
    }

    try:
        result = await get_provider(provider_name).test_connection(provider_config)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=_friendly_error(exc)) from exc
    return result.__dict__


@app.get("/api/providers")
def providers() -> dict:
    config_payload = public_runtime_config(database.get_runtime_config())
    providers_list = []
    for provider in config_payload["providers"].values():
        providers_list.append(
            {
                "name": provider["name"],
                "label": provider["label"],
                "configured": provider["configured"],
                "notes": provider["notes"],
                "current_model": provider["model"],
            }
        )
    return {
        "default": config_payload["default_provider"],
        "providers": providers_list,
    }


@app.get("/api/projects")
def list_projects() -> dict:
    return {"projects": database.list_projects()}


@app.get("/api/projects/{project_id}")
def get_project(project_id: str) -> dict:
    project = database.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado.")
    return project


@app.post("/api/projects")
async def create_project(
    file: UploadFile = File(...),
    provider: str = Form(default=""),
    project_name: str = Form(default=""),
) -> dict:
    content = await file.read()
    max_bytes = settings.max_upload_mb * 1024 * 1024
    if len(content) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"El archivo supera el limite de {settings.max_upload_mb} MB.",
        )

    runtime_config = database.get_runtime_config()
    selected_provider_name = normalize_provider_name(
        provider or runtime_config.get("default_provider", "demo")
    )
    provider_config = runtime_config["providers"].get(selected_provider_name)
    if provider_config is None:
        raise HTTPException(status_code=400, detail="Proveedor no soportado.")

    selected_provider = get_provider(selected_provider_name)
    safe_name = Path(file.filename or "archivo").name
    final_project_name = (project_name or Path(safe_name).stem or "Proyecto").strip()
    upload_path = settings.upload_dir / f"{uuid4()}_{safe_name}"
    upload_path.write_bytes(content)

    project_id = database.create_project(
        final_project_name,
        safe_name,
        selected_provider_name,
        provider_config.get("model", ""),
        upload_path,
        provider_config,
    )
    try:
        document = extract_document(safe_name, content)
        result = await selected_provider.analyze(document, provider_config)
        database.complete_project(
            project_id,
            metadata=document.metadata,
            warnings=document.warnings,
            extracted_text=document.text,
            raw_ai_response=result.raw_response,
            rows=result.rows,
        )
    except UnsupportedDocumentError as exc:
        database.fail_project(project_id, str(exc))
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        readable = _friendly_error(exc)
        database.fail_project(project_id, readable)
        raise HTTPException(status_code=500, detail=readable) from exc

    project = database.get_project(project_id)
    if not project:
        raise HTTPException(status_code=500, detail="No fue posible recuperar el proyecto.")
    return project


@app.get("/api/projects/{project_id}/export.xlsx")
def export_project(project_id: str) -> Response:
    project = database.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado.")
    content = build_xlsx(project["rows"])
    filename = f"matriz_normalizada_{project_id[:8]}.xlsx"
    return Response(
        content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/jobs")
def list_jobs() -> dict:
    return {"jobs": database.list_projects()}


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str) -> dict:
    project = database.get_project(job_id)
    if not project:
        raise HTTPException(status_code=404, detail="Analisis no encontrado.")
    return project


@app.post("/api/jobs")
async def create_job(
    file: UploadFile = File(...),
    provider: str = Form(default=""),
) -> dict:
    return await create_project(file=file, provider=provider, project_name="")


@app.get("/api/jobs/{job_id}/export.xlsx")
def export_job(job_id: str) -> Response:
    return export_project(job_id)


def _friendly_error(exc: Exception) -> str:
    if isinstance(exc, httpx.HTTPStatusError):
        status = exc.response.status_code
        if status == 401:
            return "Autenticacion fallida. Revisa la API key y confirma que el modelo exista para esa cuenta."
        if status == 403:
            return "La cuenta no tiene permisos para ese modelo o endpoint."
        if status == 404:
            return "No se encontro el endpoint o el modelo configurado en ese proveedor."
        response_text = exc.response.text.strip()
        if response_text:
            return f"El proveedor respondio {status}: {response_text[:320]}"
        return f"El proveedor respondio con error HTTP {status}."
    return str(exc)
