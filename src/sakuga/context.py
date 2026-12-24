"""Execution context shared by stage functions."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from .models import (
    AutoQAReport,
    ImageIssue as Issue,
    IssueRegion,
    LedgerEntry,
    ProjectSpec,
    ProjectState,
    Provenance,
    QACheck,
)
from .project import Project, append_jsonl, read_json, read_jsonl
from .prompts import load_prompt
from .providers.base import (
    ImageRequest,
    ImageResult,
    LLMRequest,
    LLMResult,
    Provider,
    VisionRequest,
)
from .state import utc_now


class StageContext:
    """What a stage needs: project, provider, state, ledger, prompt rendering."""

    def __init__(self, project: Project, provider: Provider, state: ProjectState | None = None):
        self.project = project
        self.provider = provider
        self.state = state if state is not None else project.load_state()
        self.spec: ProjectSpec = project.spec

    @property
    def episode_id(self) -> str:
        return self.state.episode.episode_id

    # -- ledger -------------------------------------------------------------

    def record_ledger(self, stage: str, target_id: str, kind: str, res, note: str = "") -> None:
        entry = LedgerEntry(
            created_at=utc_now(),
            episode_id=self.episode_id,
            target_id=target_id,
            stage=stage,
            provider=getattr(res, "provider", "") or self.provider.name,
            model=getattr(res, "model", "") or "",
            kind=kind,  # type: ignore[arg-type]
            units={k: float(v) for k, v in (getattr(res, "usage", {}) or {}).items()},
            cost_usd=float(getattr(res, "cost_usd", 0.0) or 0.0),
            note=note,
        )
        append_jsonl(self.project.ledger_path, entry)

    # -- LLM ----------------------------------------------------------------

    def llm(
        self,
        task: str,
        payload: dict,
        *,
        target_id: str | None = None,
        prompt_name: str | None = None,
        schema_name: str = "",
        **prompt_vars: object,
    ) -> LLMResult:
        prompt = load_prompt(prompt_name or task, **prompt_vars)
        res = self.provider.llm_json(
            LLMRequest(task=task, payload=payload, prompt=prompt, schema_name=schema_name or task)
        )
        self.record_ledger(task, target_id or self.episode_id, "llm", res)
        return res

    # -- images -------------------------------------------------------------

    def _abs_refs(self, refs) -> list[str]:
        out: list[str] = []
        for r in refs or []:
            p = Path(r)
            if not p.is_absolute():
                p = self.project.abs(r)
            if p.exists():
                out.append(str(p))
        return out

    def image(self, req: ImageRequest, *, stage: str, target_id: str) -> ImageResult:
        # refs stay project-relative in the request; the project root lets real adapters
        # resolve them and send them as image input (e.g. Responses image_generation).
        if req.refs and not req.project_root:
            req = replace(req, project_root=str(self.project.root))
        res = self.provider.generate_image(req)
        self.record_ledger(stage, target_id, "image", res, note=req.kind)
        return res

    def checked_image(
        self,
        req: ImageRequest,
        *,
        stage: str,
        target_id: str,
        checks: list[str],
    ) -> tuple[ImageResult, AutoQAReport]:
        """Generate an image, ask the vision provider to inspect it, retry on fail.

        The final attempt's result is returned even if QA still fails — the
        artifact is still written and the human gate sees the failed QA report.
        """
        attempts = max(1, int(self.spec.budget.max_image_attempts_per_asset))
        result: ImageResult | None = None
        report: AutoQAReport | None = None
        abs_refs = self._abs_refs(req.refs)
        cur_req = replace(req, project_root=str(self.project.root)) if req.refs and not req.project_root else req
        for attempt in range(1, attempts + 1):
            result = self.provider.generate_image(cur_req)
            self.record_ledger(stage, target_id, "image", result, note=f"{req.kind} attempt {attempt}")
            meta_brief = {
                k: req.meta[k]
                for k in ("cut_id", "version", "shot_size", "camera_move", "character_id", "action", "location_name", "drawing_ref", "pose", "time_of_day")
                if isinstance(req.meta, dict) and k in req.meta
            }
            vres = self.provider.inspect(
                VisionRequest(
                    target=f"{req.kind}:{target_id}",
                    question=f"对 {req.kind} 图像做自动预检：{', '.join(checks)}",
                    images=[str(p) for p in result.files],
                    reference_images=abs_refs,
                    payload={"kind": req.kind, "checks": checks, "label": req.label, "brief": meta_brief},
                )
            )
            self.record_ledger(stage, target_id, "vision", vres, note=f"precheck attempt {attempt}")
            raw_checks = vres.data.get("checks") or []
            qa_checks: list[QACheck] = []
            for c in raw_checks:
                sev = c.get("severity", "error")
                if sev not in ("error", "warning"):
                    sev = "error"
                qa_checks.append(
                    QACheck(
                        name=str(c.get("name", "check")),
                        passed=bool(c.get("passed", True)),
                        detail=str(c.get("detail", "")),
                        severity=sev,
                    )
                )
            # Fail closed: every requested check must be answered; missing -> failed.
            got_names = {c.name for c in qa_checks}
            for name in checks:
                if name not in got_names:
                    qa_checks.append(
                        QACheck(
                            name=name,
                            passed=False,
                            detail="vision provider did not return this required check (fail-closed)",
                            severity="error",
                        )
                    )
            passed = bool(vres.data.get("passed", True)) and all(
                (c.passed or c.severity != "error") for c in qa_checks
            )
            issues = self._parse_vision_issues(
                vres.data.get("issues") or [],
                stage=stage,
                drawing_ref=str((req.meta or {}).get("drawing_ref", "") or ""),
                file=self.project.rel(Path(req.out_path)),
            )
            for c in qa_checks:
                if not c.passed and c.severity == "error" and not any(i.code == f"vlm:{c.name}" for i in issues):
                    issues.append(
                        Issue(
                            stage=stage,
                            drawing_ref=str((req.meta or {}).get("drawing_ref", "") or ""),
                            file=self.project.rel(Path(req.out_path)),
                            code=f"vlm:{c.name}",
                            source="vlm",
                            title=c.name,
                            detail=c.detail,
                            severity="S1",
                            fix_kind="retouch",
                        )
                    )
            report = AutoQAReport(
                target=f"{req.kind}:{target_id}",
                passed=passed,
                checks=qa_checks,
                issues=issues,
                provenance=Provenance(
                    generator=vres.model or "vision",
                    provider=vres.provider or self.provider.name,
                    created_at=utc_now(),
                    attempt=attempt,
                ),
            )
            if passed or attempt == attempts:
                break
            cur_req = replace(cur_req, seed=cur_req.seed + attempt)
        assert result is not None and report is not None
        return result, report

    def _parse_vision_issues(self, raw: list, *, stage: str, drawing_ref: str, file: str) -> list[Issue]:
        """Normalise VLM findings needing a fix into pinned :class:`ImageIssue` objects.

        Expected item: ``{check, detail, severity (S1/S2/S3), bbox [x0,y0,x1,y1] (0..1), title?, fix_hint?}``.
        Items that describe a *passing* check are ignored.
        """
        out: list[Issue] = []
        for it in raw if isinstance(raw, list) else []:
            if not isinstance(it, dict):
                continue
            if it.get("passed") is True or it.get("ok") is True:
                continue
            sev = str(it.get("severity", "S2")).upper()
            if sev not in ("S1", "S2", "S3"):
                sev = "S1" if str(it.get("severity", "")).lower() == "error" else "S2"
            region = None
            bbox = it.get("bbox") or it.get("region")
            if isinstance(bbox, dict):
                try:
                    region = IssueRegion(
                        x=max(0.0, min(1.0, float(bbox.get("x", 0)))),
                        y=max(0.0, min(1.0, float(bbox.get("y", 0)))),
                        w=max(0.001, min(1.0, float(bbox.get("w", 0.1)))),
                        h=max(0.001, min(1.0, float(bbox.get("h", 0.1)))),
                    )
                except Exception:
                    region = None
            elif isinstance(bbox, (list, tuple)) and len(bbox) == 4:
                try:
                    x0, y0, x1, y1 = [float(v) for v in bbox]
                    if max(x0, y0, x1, y1) > 1.5:  # pixel coords → normalise against nothing; treat as fraction of 100
                        x0, y0, x1, y1 = x0 / 100.0, y0 / 100.0, x1 / 100.0, y1 / 100.0
                    x0, x1 = max(0.0, min(x0, x1)), min(1.0, max(x0, x1))
                    y0, y1 = max(0.0, min(y0, y1)), min(1.0, max(y0, y1))
                    region = IssueRegion(x=x0, y=y0, w=max(0.004, x1 - x0), h=max(0.004, y1 - y0))
                except Exception:
                    region = None
            check = str(it.get("check") or it.get("code") or "visual")
            detail = str(it.get("detail") or it.get("fix_hint") or "")
            out.append(
                Issue(
                    stage=stage,
                    drawing_ref=drawing_ref,
                    file=file,
                    code=f"vlm:{check}",
                    source="vlm",
                    title=str(it.get("title") or it.get("check_title") or check),
                    detail=(detail + (f"（修复建议：{it.get('fix_hint')}）" if it.get("fix_hint") and it.get("fix_hint") not in detail else "")),
                    severity=sev,  # type: ignore[arg-type]
                    region=region,
                    fix_kind="retouch",
                    fix_params={"instruction": str(it.get("fix_hint") or detail or check)},
                )
            )
        return out

    # -- provenance helpers ---------------------------------------------------

    def provenance(self, res, attempt: int = 1) -> Provenance:
        return Provenance(
            generator=getattr(res, "model", "") or self.provider.name,
            provider=getattr(res, "provider", "") or self.provider.name,
            created_at=utc_now(),
            attempt=attempt,
        )

    # -- artifact read helpers -------------------------------------------------

    def read_json(self, path):
        return read_json(path)

    def review_feedback(self, target_id: str, stage: str) -> str:
        """Latest request_changes notes/corrections relevant to re-running ``stage``.

        Matches a review record if it was made at the ``stage`` gate itself
        (e.g. gate=layout → layout) or if it targeted the stage via
        ``target_stage`` (e.g. Gate E request_changes --target-stage genga).
        """
        rows = read_jsonl(self.project.reviews_path)
        relevant = []
        for r in rows:
            if r.get("target_id") != target_id or r.get("decision") != "request_changes":
                continue
            if r.get("gate") == stage or r.get("target_stage") == stage:
                relevant.append(r)
        if not relevant:
            return ""
        r = relevant[-1]
        parts: list[str] = []
        if r.get("notes"):
            parts.append(f"评审意见：{r['notes']}")
        for c in r.get("corrections") or []:
            ref = c.get("drawing_ref") or c.get("region") or ""
            sev = c.get("severity", "red")
            parts.append(f"- [{sev}] {ref}: {c.get('instruction', '')}".strip())
        return "\n".join(parts)
