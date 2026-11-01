from pathlib import Path
from unittest.mock import patch

from docx import Document
from docx.shared import RGBColor

from src.config import Target, TranslationConfig
from src.models import ChartStatus, ScrapeResult
from src.storage import build_country_documents, translate_text


def test_translate_text_uses_mymemory_french_translation() -> None:
    response = type("Response", (), {
        "status_code": 200,
        "text": "",
        "json": lambda self: {"responseData": {"translatedText": "Bonjour le monde"}},
    })()
    with (
        patch("src.storage.requests.get", return_value=response) as request,
    ):
        translated = translate_text("Hello world", target_language="fr")

    assert translated == "Bonjour le monde"
    assert request.call_args.kwargs["params"] == {
        "q": "Hello world",
        "langpair": "en|fr",
    }


def test_translate_text_retries_rate_limit_errors() -> None:
    rejected = type("Response", (), {"status_code": 429, "text": "quota"})()
    accepted = type("Response", (), {
        "status_code": 200,
        "text": "",
        "json": lambda self: {"responseData": {"translatedText": "Bonjour le monde"}},
    })()
    with (
        patch(
            "src.storage.requests.get",
            side_effect=[rejected, accepted],
        ),
        patch("src.storage.time.sleep"),
    ):
        translated = translate_text("A rate-limited sentence", target_language="fr")

    assert translated == "Bonjour le monde"


def test_translate_text_sends_email_and_splits_large_text() -> None:
    response = type("Response", (), {
        "status_code": 200,
        "text": "",
        "json": lambda self: {"responseData": {"translatedText": "Traduit"}},
    })()
    text = "mot " * 200
    with (
        patch("src.storage.requests.get", return_value=response) as request,
        patch("src.storage.time.sleep"),
    ):
        translated = translate_text(text, target_language="fr", email="ton@email.com")

    assert translated == " ".join(["Traduit"] * len(request.call_args_list))
    assert len(request.call_args_list) > 1
    assert all(
        len(call.kwargs["params"]["q"].encode("utf-8")) <= 500
        for call in request.call_args_list
    )
    assert all(call.kwargs["params"]["de"] == "ton@email.com" for call in request.call_args_list)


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
    with patch("src.storage.translate_text", return_value="Résumé économique détaillé."):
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
    assert "Erreur d'analyse : module non configuré." in text
    analysis_paragraph = next(
        para for para in document.paragraphs if para.text.startswith("Erreur d'analyse")
    )
    assert analysis_paragraph.runs[0].font.color.rgb == RGBColor(0xC0, 0x00, 0x00)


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
