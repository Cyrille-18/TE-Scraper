"""Storage — single responsibility: persist Word documents to disk.

This module does no network requests and no parsing. It takes already
built `ScrapeResult` objects and writes:
- the summary text to data/summaries/{slug}.txt
- the chart PNG (written directly by chart_capture, path returned here
  for convenience)
- one Word document per country in data/word/ containing the indicator,
  its summary, and the associated chart image
- a global manifest at data/manifest.csv, giving an at-a-glance view of
  every scraped target (success/failure, file paths, timestamps)
  without having to open each individual output file.
"""

from io import BytesIO
from pathlib import Path

from .config import Target, TranslationConfig
from .models import ScrapeResult

DATA_DIR = Path("data")
WORD_DOCS_DIR = DATA_DIR / "word"


def ensure_directories() -> None:
    """Create the output directories if they don't already exist."""
    WORD_DOCS_DIR.mkdir(parents=True, exist_ok=True)


def translate_text(text: str, target_language: str = "fr") -> str:
    """Translate text with Google Translate when possible, else keep the original text."""
    if not text or not text.strip():
        return text

    try:
        from deep_translator import GoogleTranslator

        translated = GoogleTranslator(source="auto", target=target_language).translate(text)
        if translated and translated.strip():
            return translated
    except Exception:
        pass

    return text


def build_country_documents(
    targets: list[Target],
    results: list[ScrapeResult],
    output_dir: Path | None = None,
    translation: TranslationConfig | None = None,
) -> list[Path]:
    """Create one Word document per country with its indicators, summaries and charts."""
    from docx import Document
    from docx.image.exceptions import UnrecognizedImageError
    from docx.shared import Inches

    output_path = output_dir or WORD_DOCS_DIR
    output_path.mkdir(parents=True, exist_ok=True)
    translation = translation or TranslationConfig()

    results_by_slug = {result.slug: result for result in results}
    targets_by_country: dict[str, list[Target]] = {}
    for target in targets:
        targets_by_country.setdefault(target.country, []).append(target)

    doc_paths: list[Path] = []
    for country, country_targets in sorted(targets_by_country.items()):
        document = Document()
        document.add_heading(country.replace("-", " ").title(), level=1)

        for target in country_targets:
            document.add_heading(target.label, level=2)

            result = results_by_slug.get(target.slug)
            if result and result.summary_ok and result.summary:
                if translation.enabled:
                    translated_summary = translate_text(
                        result.summary,
                        target_language=translation.language,
                    )
                    document.add_paragraph(translated_summary)
                else:
                    document.add_paragraph(result.summary)
            else:
                document.add_paragraph("Not available")

            if result and result.chart_bytes:
                try:
                    document.add_picture(BytesIO(result.chart_bytes), width=Inches(6))
                except (OSError, ValueError, TypeError, UnrecognizedImageError) as exc:
                    document.add_paragraph(f"Chart image could not be embedded: {exc}")
            else:
                document.add_paragraph("Chart image not available")

            document.add_paragraph()

        doc_path = output_path / f"{country}.docx"
        document.save(doc_path)
        doc_paths.append(doc_path)

    return doc_paths