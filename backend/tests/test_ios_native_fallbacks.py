from __future__ import annotations

import sys

from src.core import paths
from src.services import rag, parser


def test_ios_rag_uses_fts_fallback(monkeypatch, tmp_path):
    monkeypatch.setenv("ZHISHI_IOS", "1")
    monkeypatch.setenv("ZHISHI_IOS_DATA", str(tmp_path))
    monkeypatch.delenv("ZHISHI_ANDROID", raising=False)
    assert paths.is_ios() is True
    # 模块级 chroma_store 是在 import 时选的；测试直接调用 iOS picker 分支。
    assert rag._pick_mobile_store().__class__.__name__ == "FtsVectorStore"


def test_ios_pdf_text_uses_pdfminer_and_images_degrade_explicitly(monkeypatch, tmp_path):
    monkeypatch.setenv("ZHISHI_IOS", "1")
    monkeypatch.setenv("ZHISHI_IOS_DATA", str(tmp_path))
    monkeypatch.delenv("ZHISHI_ANDROID", raising=False)
    # 构造带文本层的最小 PDF（不依赖 PyMuPDF 作为被测路径；仅用于生成测试输入）。
    import fitz

    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Zhishi iOS PDF text extraction test. " * 3)
    content = doc.tobytes()
    doc.close()

    inspection = parser.inspect_pdf(content)
    assert inspection.is_scanned is False
    assert "Zhishi iOS" in inspection.text
    # 图片提取在 iOS 上明确降级为空，而不是误报图片存在。
    assert parser.extract_pdf_images(content) == {}


def test_ios_docx_uses_stdlib_fallback(monkeypatch, tmp_path):
    monkeypatch.setenv("ZHISHI_IOS", "1")
    monkeypatch.setenv("ZHISHI_IOS_DATA", str(tmp_path))
    monkeypatch.delenv("ZHISHI_ANDROID", raising=False)
    import io

    from docx import Document

    doc = Document()
    doc.add_heading("Zhishi iOS DOCX", level=1)
    doc.add_paragraph("Paragraph text from the stdlib DOCX fallback.")
    table = doc.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Name"
    table.cell(0, 1).text = "Value"
    table.cell(1, 0).text = "platform"
    table.cell(1, 1).text = "ios"
    buf = io.BytesIO()
    doc.save(buf)

    md = parser._parse_docx_stdlib(buf.getvalue())
    assert "# Zhishi iOS DOCX" in md
    assert "Paragraph text from the stdlib DOCX fallback." in md
    assert "| Name | Value |" in md
    # table rows stay adjacent so markdown renders as one table
    assert "| --- | --- |\n| platform | ios |" in md


def test_ios_pdf_images_pypdf_fallback(monkeypatch, tmp_path):
    monkeypatch.setenv("ZHISHI_IOS", "1")
    monkeypatch.setenv("ZHISHI_IOS_DATA", str(tmp_path))
    monkeypatch.delenv("ZHISHI_ANDROID", raising=False)
    import io

    import fitz
    from PIL import Image

    jpg = io.BytesIO()
    Image.new("RGB", (120, 80), (220, 40, 40)).save(jpg, format="JPEG")
    png = io.BytesIO()
    Image.new("RGB", (120, 80), (30, 90, 220)).save(png, format="PNG")
    doc = fitz.open()
    page = doc.new_page(width=400, height=300)
    page.insert_image(fitz.Rect(20, 20, 140, 100), stream=jpg.getvalue())
    page.insert_image(fitz.Rect(180, 20, 300, 100), stream=png.getvalue())
    content = doc.tobytes()
    doc.close()

    images = parser.extract_pdf_images(content)
    assert set(images) == {1}
    assert {it["ext"] for it in images[1]} == {"jpg", "png"}
    for it in images[1]:
        assert it["width"] == 120 and it["height"] == 80 and it["y"] == 0.0
        im = Image.open(io.BytesIO(it["data"]))
        im.load()
        assert im.size == (120, 80)


def test_ios_docx_prefers_python_docx_when_lxml_available(monkeypatch, tmp_path):
    """iOS 打包 lxml + python-docx 时走完整解析；没有时上一测试覆盖 stdlib 降级。"""
    monkeypatch.setenv("ZHISHI_IOS", "1")
    monkeypatch.setenv("ZHISHI_IOS_DATA", str(tmp_path))
    monkeypatch.delenv("ZHISHI_ANDROID", raising=False)
    import io

    from docx import Document

    doc = Document()
    doc.add_heading("Zhishi iOS DOCX", level=1)
    doc.add_paragraph("Paragraph via python-docx.")
    table = doc.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Name"
    table.cell(0, 1).text = "Value"
    table.cell(1, 0).text = "platform"
    table.cell(1, 1).text = "ios"
    buf = io.BytesIO()
    doc.save(buf)

    md = parser.parse_docx_bytes(buf.getvalue())
    assert "# Zhishi iOS DOCX" in md
    assert "Paragraph via python-docx." in md
    assert "| Name | Value |" in md
    assert "| platform | ios |" in md
