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
