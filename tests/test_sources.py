import zipfile

from sakuga.project import (
    add_source,
    extract_text,
    init_project,
    read_source_preview,
    write_source_text,
)


def _minimal_docx(path, paragraphs):
    body = "".join(f"<w:p><w:r><w:t>{p}</w:t></w:r></w:p>" for p in paragraphs)
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{body}</w:body></w:document>"
    )
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/document.xml", xml)


def _project(tmp_path):
    return init_project(
        tmp_path / "p", title="T", project_id="t",
        width=64, height=36, target_runtime_sec=1, fps=24,
    )


def test_docx_text_extraction(tmp_path):
    p = tmp_path / "story.docx"
    _minimal_docx(p, ["第一段：旧车站。", "第二段：风铃。"])
    txt = extract_text(p)
    assert txt is not None
    assert "第一段：旧车站。" in txt and "第二段：风铃。" in txt
    assert "\n" in txt


def test_source_preview_truncation_has_explicit_notice(tmp_path):
    proj = _project(tmp_path)
    write_source_text(proj, "甲" * 2000, "long.txt", kind="novel")
    preview = read_source_preview(proj, max_chars=500)
    assert "甲" * 500 in preview
    assert "[truncated: 1500 chars omitted" in preview


def test_binary_source_is_labelled_and_docx_inlined(tmp_path):
    proj = _project(tmp_path)
    png = tmp_path / "page.png"
    png.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 20)
    add_source(proj, png, kind="manga")
    docx = tmp_path / "novel.docx"
    _minimal_docx(docx, ["小说正文"])
    add_source(proj, docx, kind="novel")
    preview = read_source_preview(proj)
    assert "binary source" in preview
    assert "小说正文" in preview
