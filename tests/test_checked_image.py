from pathlib import Path

from PIL import Image

from sakuga.context import StageContext
from sakuga.project import init_project, read_jsonl
from sakuga.providers.base import (
    ImageRequest,
    ImageResult,
    LLMRequest,
    LLMResult,
    Provider,
    VisionRequest,
    VisionResult,
)


class StubProvider(Provider):
    name = "stub"

    def __init__(self, checks=None, passed=True):
        self.image_requests: list[ImageRequest] = []
        self.vision_requests: list[VisionRequest] = []
        self.checks = checks
        self.passed = passed

    def llm_json(self, req: LLMRequest) -> LLMResult:  # pragma: no cover - unused
        raise AssertionError("not used")

    def generate_image(self, req: ImageRequest) -> ImageResult:
        self.image_requests.append(req)
        req.out_path.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (req.width, req.height), (250, 250, 250)).save(req.out_path)
        return ImageResult(files=[req.out_path], provider="stub", model="stub-image", usage={"images": 1})

    def inspect(self, req: VisionRequest) -> VisionResult:
        self.vision_requests.append(req)
        names = self.checks if self.checks is not None else list((req.payload or {}).get("checks") or [])
        return VisionResult(
            data={
                "passed": self.passed,
                "checks": [{"name": n, "passed": self.passed, "detail": "stub"} for n in names],
            },
            provider="stub",
            model="stub-vlm",
            usage={"images": 1},
        )


def _project(tmp_path):
    return init_project(
        tmp_path / "p", title="T", project_id="t",
        width=64, height=36, target_runtime_sec=1, fps=24,
    )


def test_checked_image_forwards_refs_to_generation_and_vision(tmp_path):
    proj = _project(tmp_path)
    ref = proj.root / "refs" / "sheet.png"
    ref.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (32, 32), (200, 100, 50)).save(ref)
    prov = StubProvider()
    ctx = StageContext(proj, prov, proj.load_state())
    req = ImageRequest(
        kind="layout", label="L", prompt="p", out_path=tmp_path / "out.png",
        width=64, height=36, refs=["refs/sheet.png"],
    )
    res, report = ctx.checked_image(req, stage="layout", target_id="C001", checks=["c1", "c2"])
    assert report.passed is True
    assert [c.name for c in report.checks] == ["c1", "c2"]
    assert prov.image_requests[0].refs == ["refs/sheet.png"]
    vreq = prov.vision_requests[0]
    assert vreq.images == [str(tmp_path / "out.png")]
    assert vreq.reference_images == [str(ref.resolve())]
    ledger = read_jsonl(proj.ledger_path)
    assert [e["kind"] for e in ledger] == ["image", "vision"]


def test_checked_image_is_fail_closed_when_a_check_is_missing(tmp_path):
    proj = _project(tmp_path)
    prov = StubProvider(checks=["c1"], passed=True)  # omits required "c2"
    ctx = StageContext(proj, prov, proj.load_state())
    req = ImageRequest(kind="layout", label="L", out_path=tmp_path / "out.png", width=64, height=36)
    res, report = ctx.checked_image(req, stage="layout", target_id="C001", checks=["c1", "c2"])
    assert report.passed is False
    failed = [c.name for c in report.checks if not c.passed]
    assert "c2" in failed
    # retried up to budget.max_image_attempts_per_asset (default 4)
    assert len(prov.image_requests) == 4
    assert len(prov.vision_requests) == 4
    ledger = read_jsonl(proj.ledger_path)
    assert len(ledger) == 8
    assert all(e["kind"] in ("image", "vision") for e in ledger)


def test_checked_image_succeeds_on_retry(tmp_path):
    class FlakyProvider(StubProvider):
        def __init__(self):
            super().__init__()
            self.calls = 0

        def inspect(self, req: VisionRequest) -> VisionResult:
            self.vision_requests.append(req)
            self.calls += 1
            ok = self.calls >= 2
            names = list((req.payload or {}).get("checks") or [])
            return VisionResult(
                data={"passed": ok, "checks": [{"name": n, "passed": ok, "detail": f"call {self.calls}"} for n in names]},
                provider="stub", model="stub-vlm", usage={"images": 1},
            )

    proj = _project(tmp_path)
    prov = FlakyProvider()
    ctx = StageContext(proj, prov, proj.load_state())
    req = ImageRequest(kind="genga", label="G", out_path=tmp_path / "out.png", width=64, height=36, seed=1)
    res, report = ctx.checked_image(req, stage="genga", target_id="C001", checks=["c1"])
    assert report.passed is True
    assert len(prov.image_requests) == 2
    assert prov.image_requests[1].seed == 2  # seed incremented on retry
    assert report.provenance.attempt == 2
