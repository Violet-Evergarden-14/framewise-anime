"""FastAPI application for the SAKUGA web tool.

Run via ``sakuga web`` (see cli.py) or:

    uvicorn sakuga.web.app:create_app --factory --port 8000
"""

from __future__ import annotations

import mimetypes
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from .. import __version__
from ..config import REPO_ROOT
from .service import WebError, Workspace


class CreateProjectBody(BaseModel):
    title: str
    project_id: str | None = None
    kind: str = "original"
    logline: str = ""
    target_audience: str = ""
    fps: int = 24
    width: int = 1280
    height: int = 720
    tier: str = "limited"
    target_runtime_sec: int = 60


class RunBody(BaseModel):
    provider: str = "mock"
    auto_approve: bool = False
    reviewer: str = "web-director"


class ReviewBody(BaseModel):
    gate: str
    cut_id: str | None = None
    decision: str
    reviewer: str
    role: str = ""
    notes: str = ""
    target_stage: str | None = None
    reopen: bool = False
    corrections: list[dict[str, Any]] = Field(default_factory=list)


class ProductionBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    assignee: str | None = None
    due_date: str | None = None
    production_notes: str | None = None


class StoryboardPatchBody(BaseModel):
    patch: dict[str, Any]


class StoryboardCutsBody(BaseModel):
    patches: dict[str, dict[str, Any]]


class ChatBody(BaseModel):
    message: str
    provider: str = "mock"
    context: dict[str, Any] = Field(default_factory=dict)


class IssueBody(BaseModel):
    stage: str
    drawing_ref: str = ""
    file: str = ""
    region: dict[str, float] | None = None
    title: str = ""
    detail: str = ""
    instruction: str = ""
    severity: str = "S2"


class FixBody(BaseModel):
    provider: str = "mock"


class ScanBody(BaseModel):
    stage: str | None = None
    drawing_ref: str | None = None


class ProviderUpdateBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    api_key: str | None = None
    clear_api_key: bool = False
    base_url: str | None = None
    llm_model: str | None = None
    vision_model: str | None = None
    image_model: str | None = None


class ProviderTestBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    api_key: str | None = None
    base_url: str | None = None
    llm_model: str | None = None


def create_app(
    project_roots: list[str | Path] | None = None,
    projects_root: str | Path | None = None,
) -> FastAPI:
    workspace = Workspace(roots=project_roots, projects_root=projects_root)
    app = FastAPI(
        title="SAKUGA web",
        version=__version__,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )
    app.state.workspace = workspace
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(WebError)
    async def _web_error(_request, exc: WebError):  # type: ignore[no-untyped-def]
        return JSONResponse(status_code=exc.status, content={"detail": exc.detail})

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_request, exc: RequestValidationError):  # type: ignore[no-untyped-def]
        try:
            first = exc.errors()[0]
            loc = ".".join(str(x) for x in first.get("loc", []) if x != "body")
            msg = first.get("msg", "invalid request")
            detail = f"{loc}: {msg}" if loc else msg
        except Exception:
            detail = "invalid request"
        return JSONResponse(status_code=422, content={"detail": detail})

    # -- meta ---------------------------------------------------------------

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {"status": "ok", "version": __version__}

    @app.get("/api/meta/gates")
    def gates_meta() -> dict[str, Any]:
        return workspace.gates_meta()

    # -- projects -----------------------------------------------------------

    @app.get("/api/projects")
    def list_projects() -> dict[str, Any]:
        return {"projects": workspace.list_projects()}

    @app.post("/api/projects")
    def create_project(body: CreateProjectBody) -> dict[str, Any]:
        return workspace.create_project(body.model_dump())

    @app.get("/api/projects/{pid}")
    def project_overview(pid: str) -> dict[str, Any]:
        return workspace.overview(pid)

    # -- sources ------------------------------------------------------------

    @app.get("/api/projects/{pid}/sources")
    def list_sources(pid: str) -> dict[str, Any]:
        return workspace.sources_payload(pid)

    @app.post("/api/projects/{pid}/sources")
    async def upload_source(
        pid: str,
        file: UploadFile = File(...),
        kind: str | None = Form(default=None),
        notes: str = Form(default=""),
    ) -> dict[str, Any]:
        data = await file.read()
        return workspace.add_source_upload(pid, file.filename or "source.bin", data, kind=kind or None, notes=notes)

    # -- docs / design ------------------------------------------------------

    @app.get("/api/projects/{pid}/docs/{name}")
    def read_doc(pid: str, name: str) -> Any:
        return workspace.read_doc(pid, name)

    @app.get("/api/projects/{pid}/design")
    def design_payload(pid: str) -> dict[str, Any]:
        return workspace.get_design(pid)

    @app.patch("/api/projects/{pid}/design/characters/{character_id}")
    def patch_design_character(pid: str, character_id: str, body: StoryboardPatchBody) -> dict[str, Any]:
        return workspace.update_design_character(pid, character_id, body.patch)

    @app.patch("/api/projects/{pid}/design/art")
    def patch_design_art(pid: str, body: StoryboardPatchBody) -> dict[str, Any]:
        return workspace.update_design_art(pid, body.patch)

    @app.post("/api/projects/{pid}/design/submit")
    def submit_design(pid: str) -> dict[str, Any]:
        return workspace.submit_design(pid)

    # -- storyboard & editing ------------------------------------------------

    @app.get("/api/projects/{pid}/storyboard")
    def get_storyboard(pid: str) -> dict[str, Any]:
        return workspace.get_storyboard(pid)

    @app.patch("/api/projects/{pid}/storyboard/cuts/{cut_id}")
    def patch_storyboard_cut(pid: str, cut_id: str, body: StoryboardPatchBody) -> dict[str, Any]:
        return workspace.update_storyboard_cut(pid, cut_id, body.patch)

    @app.patch("/api/projects/{pid}/storyboard/cuts")
    def patch_storyboard_cuts(pid: str, body: StoryboardCutsBody) -> dict[str, Any]:
        return workspace.update_storyboard_cuts(pid, body.patches)

    @app.post("/api/projects/{pid}/storyboard/submit")
    def submit_storyboard(pid: str) -> dict[str, Any]:
        return workspace.submit_storyboard(pid)

    @app.patch("/api/projects/{pid}/cuts/{cut_id}/production")
    def patch_production(pid: str, cut_id: str, body: ProductionBody) -> dict[str, Any]:
        return workspace.update_production(pid, cut_id, body.model_dump(exclude_unset=True))

    # -- cuts ---------------------------------------------------------------

    @app.get("/api/projects/{pid}/cuts")
    def cut_list(pid: str) -> dict[str, Any]:
        return workspace.cut_list(pid)

    @app.get("/api/projects/{pid}/cuts/{cut_id}")
    def cut_detail(pid: str, cut_id: str) -> dict[str, Any]:
        return workspace.cut_detail(pid, cut_id)

    @app.get("/api/projects/{pid}/cuts/{cut_id}/context")
    def cut_context(pid: str, cut_id: str, frame: int = Query(default=0)) -> dict[str, Any]:
        return workspace.frame_context(pid, cut_id, frame)

    # -- build stack + AI self-check (pinned issues / fix / calibration) -----

    @app.get("/api/meta/mechanisms")
    def mechanisms_meta() -> dict[str, Any]:
        return workspace.mechanisms()

    @app.get("/api/projects/{pid}/cuts/{cut_id}/build")
    def cut_build(pid: str, cut_id: str, frame: int | None = Query(default=None)) -> dict[str, Any]:
        return workspace.build(pid, cut_id, frame)

    @app.get("/api/projects/{pid}/cuts/{cut_id}/issues")
    def cut_issues(pid: str, cut_id: str) -> dict[str, Any]:
        return workspace.cut_issues(pid, cut_id)

    @app.post("/api/projects/{pid}/cuts/{cut_id}/issues/scan")
    def scan_issues(pid: str, cut_id: str, body: ScanBody | None = None) -> dict[str, Any]:
        return workspace.scan_issues(pid, cut_id, body.model_dump() if body else {})

    @app.post("/api/projects/{pid}/cuts/{cut_id}/issues")
    def add_issue(pid: str, cut_id: str, body: IssueBody) -> dict[str, Any]:
        return workspace.add_issue(pid, cut_id, body.model_dump())

    @app.post("/api/projects/{pid}/cuts/{cut_id}/issues/fix-all")
    def fix_all_issues(pid: str, cut_id: str, body: FixBody | None = None) -> dict[str, Any]:
        return workspace.fix_all_issues(pid, cut_id, body.model_dump() if body else {})

    @app.post("/api/projects/{pid}/cuts/{cut_id}/issues/{issue_id}/fix")
    def fix_issue(pid: str, cut_id: str, issue_id: str, body: FixBody | None = None) -> dict[str, Any]:
        return workspace.fix_issue(pid, cut_id, issue_id, body.model_dump() if body else {})

    @app.post("/api/projects/{pid}/cuts/{cut_id}/issues/{issue_id}/dismiss")
    def dismiss_issue(pid: str, cut_id: str, issue_id: str) -> dict[str, Any]:
        return workspace.dismiss_issue(pid, cut_id, issue_id)

    @app.get("/api/projects/{pid}/selfcheck")
    def selfcheck_report(pid: str) -> dict[str, Any]:
        return workspace.selfcheck_report(pid)

    # -- AI assistant chat ---------------------------------------------------
    @app.get("/api/projects/{pid}/chat")
    def chat_get(pid: str) -> dict[str, Any]:
        return workspace.chat_get(pid)

    @app.post("/api/projects/{pid}/chat")
    def chat_post(pid: str, body: ChatBody) -> dict[str, Any]:
        return workspace.chat_post(pid, body.message, body.context, body.provider)

    @app.post("/api/projects/{pid}/chat/proposals/{proposal_id}/apply")
    def chat_apply(pid: str, proposal_id: str) -> dict[str, Any]:
        return workspace.chat_apply(pid, proposal_id)

    @app.post("/api/projects/{pid}/chat/proposals/{proposal_id}/dismiss")
    def chat_dismiss(pid: str, proposal_id: str) -> dict[str, Any]:
        return workspace.chat_dismiss(pid, proposal_id)

    @app.post("/api/projects/{pid}/chat/clear")
    def chat_clear(pid: str) -> dict[str, Any]:
        return workspace.chat_clear(pid)

    # -- model provider settings（「API 接入」）--------------------------------

    @app.get("/api/providers")
    def list_providers() -> dict[str, Any]:
        return workspace.providers()

    @app.put("/api/providers/{name}")
    def update_provider(name: str, body: ProviderUpdateBody) -> dict[str, Any]:
        return workspace.update_provider(name, body.model_dump())

    @app.delete("/api/providers/{name}")
    def clear_provider(name: str) -> dict[str, Any]:
        return workspace.clear_provider(name)

    @app.post("/api/providers/{name}/test")
    def test_provider(name: str, body: ProviderTestBody | None = None) -> dict[str, Any]:
        return workspace.test_provider(name, body.model_dump() if body else {})

    # -- run jobs -----------------------------------------------------------

    @app.post("/api/projects/{pid}/run")
    def start_run(pid: str, body: RunBody) -> dict[str, Any]:
        return workspace.start_run(pid, body.model_dump())

    @app.get("/api/jobs/{job_id}")
    def get_job(job_id: str) -> dict[str, Any]:
        return workspace.get_job(job_id)

    # -- reviews & logs ------------------------------------------------------

    @app.post("/api/projects/{pid}/reviews")
    def apply_review(pid: str, body: ReviewBody) -> dict[str, Any]:
        return workspace.apply_review(pid, body.model_dump())

    @app.get("/api/projects/{pid}/reviews")
    def list_reviews(pid: str) -> dict[str, Any]:
        return {"reviews": workspace.reviews_list(pid)}

    @app.get("/api/projects/{pid}/ledger")
    def ledger(pid: str) -> dict[str, Any]:
        return {"entries": workspace.ledger(pid)}

    @app.get("/api/projects/{pid}/runs")
    def runs(pid: str) -> dict[str, Any]:
        return {"runs": workspace.runs(pid)}

    @app.get("/api/projects/{pid}/report")
    def report(pid: str) -> dict[str, Any]:
        return workspace.report(pid)

    @app.get("/api/projects/{pid}/validate")
    def validate(pid: str) -> dict[str, Any]:
        return workspace.validate(pid)

    # -- files ---------------------------------------------------------------

    @app.get("/api/projects/{pid}/file")
    def serve_file(pid: str, path: str = Query(...)) -> FileResponse:
        target = workspace.file_path(pid, path)
        media, _ = mimetypes.guess_type(str(target))
        return FileResponse(target, media_type=media or "application/octet-stream")

    # -- SPA (must be registered last) ----------------------------------------

    dist = (REPO_ROOT / "web" / "dist").resolve()

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        if full_path.startswith("api/") or full_path == "api":
            raise HTTPException(status_code=404, detail="Not found")
        if dist.exists():
            index = dist / "index.html"
            candidate = (dist / full_path).resolve() if full_path else index
            try:
                candidate.relative_to(dist)
                inside = True
            except ValueError:
                inside = False
            if full_path and inside and candidate.is_file():
                media, _ = mimetypes.guess_type(str(candidate))
                return FileResponse(candidate, media_type=media)
            if index.exists():
                return FileResponse(index)
        return JSONResponse(
            status_code=200,
            content={
                "detail": "SAKUGA frontend is not built yet. Run: cd web && npm install && npm run build",
            },
        )

    return app
