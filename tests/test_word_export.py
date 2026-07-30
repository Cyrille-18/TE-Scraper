from pathlib import Path

from docx import Document

from src.config import Target, TranslationConfig
from src.models import ChartStatus, ScrapeResult
from src.storage import build_country_documents, translate_text


def test_translate_text_returns_a_string_for_supported_text() -> None:
    translated = translate_text("Hello world", target_language="fr")
    assert isinstance(translated, str)
    assert translated.strip()


def test_build_country_documents_creates_docx_with_summary_and_chart(tmp_path: Path) -> None:
    chart_bytes = b"fake png"

    targets = [
        Target(
            country="united-states",
            indicator="non-farm-payrolls",
            label="US Non Farm Payrolls",
        )
    ]
    results = [
        ScrapeResult(
            label="US Non Farm Payrolls",
            url="https://example.com",
            slug="united-states_non-farm-payrolls",
            summary="A detailed economic summary.",
            summary_ok=True,
            chart_bytes=chart_bytes,
            chart_status=ChartStatus.OK_SCREENSHOT,
        )
    ]

    output_dir = tmp_path / "docs"
    doc_paths = build_country_documents(
        targets,
        results,
        output_dir=output_dir,
        translation=TranslationConfig(enabled=True, language="fr"),
    )

    assert len(doc_paths) == 1
    assert doc_paths[0].exists()

    document = Document(doc_paths[0])
    text = "\n".join(para.text for para in document.paragraphs)
    assert "US Non Farm Payrolls" in text
    assert "economic" in text.lower() or "résumé" in text.lower()


def test_build_country_documents_uses_original_summary_when_translation_is_disabled(
    tmp_path: Path,
) -> None:
    chart_bytes = b"fake png"

    targets = [
        Target(
            country="united-states",
            indicator="non-farm-payrolls",
            label="US Non Farm Payrolls",
        )
    ]
    results = [
        ScrapeResult(
            label="US Non Farm Payrolls",
            url="https://example.com",
            slug="united-states_non-farm-payrolls",
            summary="A detailed economic summary.",
            summary_ok=True,
            chart_bytes=chart_bytes,
            chart_status=ChartStatus.OK_SCREENSHOT,
        )
    ]

    output_dir = tmp_path / "docs"
    doc_paths = build_country_documents(
        targets,
        results,
        output_dir=output_dir,
        translation=TranslationConfig(enabled=False, language="fr"),
    )

    document = Document(doc_paths[0])
    text = "\n".join(para.text for para in document.paragraphs)
    assert "A detailed economic summary." in text


def test_build_country_documents_writes_missing_chart_placeholder(
    tmp_path: Path,
) -> None:
    targets = [
        Target(
            country="united-states",
            indicator="non-farm-payrolls",
            label="US Non Farm Payrolls",
        )
    ]
    results = [
        ScrapeResult(
            label="US Non Farm Payrolls",
            url="https://example.com",
            slug="united-states_non-farm-payrolls",
            summary="A detailed economic summary.",
            summary_ok=True,
            chart_bytes=None,
            chart_status=ChartStatus.FAILED,
        )
    ]

    output_dir = tmp_path / "docs"
    doc_paths = build_country_documents(
        targets,
        results,
        output_dir=output_dir,
        translation=TranslationConfig(enabled=False, language="fr"),
    )

    document = Document(doc_paths[0])
    text = "\n".join(para.text for para in document.paragraphs)
    assert "Chart image not available" in text
