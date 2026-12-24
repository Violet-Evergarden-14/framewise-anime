import pytest

from sakuga.project import init_project, write_source_text


@pytest.fixture
def tiny_project(tmp_path):
    """A very small offline project: 192x108, 2s, 1 cut (48 frames)."""
    proj = init_project(
        tmp_path / "tiny",
        title="风铃测试",
        project_id="tiny-test",
        kind="original",
        logline="一个关于风铃与旧车站的测试故事。",
        fps=24,
        width=192,
        height=108,
        animation_tier="limited",
        target_runtime_sec=2,
        episode_count=1,
    )
    write_source_text(proj, "盛夏午后，少女回到旧车站，接住一张旧车票。", "story.md", kind="novel")
    return proj
