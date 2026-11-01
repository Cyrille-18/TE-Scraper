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
import html
import os
from pathlib import Path
import time
from threading import Lock

import requests

from .analysis import AnalysisResult, analyze_summary
from .config import AnalysisConfig, Target, TranslationConfig
from .logger import get_logger
from .models import ScrapeResult

DATA_DIR = Path("data")
WORD_DOCS_DIR = DATA_DIR / "word"
MYMEMORY_TRANSLATE_URL = "https://api.mymemory.translated.net/get"
MYMEMORY_MAX_QUERY_BYTES = 500
TRANSLATION_TIMEOUT_SECONDS = 30
TRANSLATION_MIN_INTERVAL_SECONDS = 0.25
TRANSLATION_MAX_RETRIES = 3
SECTION_TITLES = {
    "economic": "Croissance économique",
    "prices": "Croissance des prix",
    "employment": "Croissance de l'emploi",
    "central_bank": "Banque centrale",
}
logger = get_logger(__name__)
_translation_lock = Lock()
_last_translation_request = 0.0
_translation_cache: dict[tuple[str, str], str] = {}


def ensure_directories() -> None:
    """Create the output directories if they don't already exist."""
    WORD_DOCS_DIR.mkdir(parents=True, exist_ok=True)


def _split_translation_text(text: str, max_bytes: int = MYMEMORY_MAX_QUERY_BYTES) -> list[str]:
    """Split text into chunks that fit MyMemory's query-size limit."""
    chunks: list[str] = []
    current_words: list[str] = []
    current_bytes = 0

    for word in text.split():
        word_bytes = len(word.encode("utf-8"))
        separator_bytes = 1 if current_words else 0
        if current_words and current_bytes + separator_bytes + word_bytes <= max_bytes:
            current_words.append(word)
            current_bytes += separator_bytes + word_bytes
            continue

        if current_words:
            chunks.append(" ".join(current_words))
            current_words = []
            current_bytes = 0

        if word_bytes <= max_bytes:
            current_words = [word]
            current_bytes = word_bytes
            continue

        encoded_word = word.encode("utf-8")
        while encoded_word:
            chunk = encoded_word[:max_bytes]
            while True:
                try:
                    decoded_chunk = chunk.decode("utf-8")
                    break
                except UnicodeDecodeError:
                    chunk = chunk[:-1]
            chunks.append(decoded_chunk)
            encoded_word = encoded_word[len(chunk):]

    if current_words:
        chunks.append(" ".join(current_words))
    return chunks


def translate_text(
    text: str,
    target_language: str = "fr",
    email: str | None = None,
) -> str:
    """Translate text through MyMemory, splitting requests at 500 UTF-8 bytes."""
    global _last_translation_request

    if not text or not text.strip():
        return text

    cache_key = (text, target_language)
    with _translation_lock:
        cached_translation = _translation_cache.get(cache_key)
    if cached_translation is not None:
        return cached_translation

    translated_chunks: list[str] = []
    chunks = _split_translation_text(text)
    for chunk in chunks:
        for attempt in range(TRANSLATION_MAX_RETRIES + 1):
            with _translation_lock:
                request_time = time.monotonic()
                elapsed = request_time - _last_translation_request
                wait_seconds = max(0.0, TRANSLATION_MIN_INTERVAL_SECONDS - elapsed)
                _last_translation_request = request_time + wait_seconds
            if wait_seconds:
                time.sleep(wait_seconds)

            try:
                params = {"q": chunk, "langpair": f"en|{target_language}"}
                configured_email = email or os.getenv("MYMEMORY_EMAIL")
                if configured_email:
                    params["de"] = configured_email
                response = requests.get(
                    MYMEMORY_TRANSLATE_URL,
                    params=params,
                    timeout=TRANSLATION_TIMEOUT_SECONDS,
                )
                if response.status_code == 200:
                    payload = response.json()
                    if str(payload.get("responseStatus", "200")) != "200":
                        error = f"MyMemory response status: {payload.get('responseStatus')}"
                    else:
                        translated = payload["responseData"]["translatedText"]
                        if translated and translated.strip():
                            translated_chunks.append(html.unescape(translated))
                            break
                        error = "MyMemory returned an empty result"
                elif response.status_code not in (429, 500, 502, 503, 504):
                    logger.error(
                        "MyMemory translation failed with HTTP %d; keeping the original summary: %s",
                        response.status_code,
                        response.text[:500],
                    )
                    return text
                else:
                    error = f"HTTP {response.status_code}: {response.text[:500]}"
            except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
                error = str(exc)

            if attempt >= TRANSLATION_MAX_RETRIES:
                logger.error(
                    "MyMemory translation failed after %d retries; keeping the original summary: %s",
                    TRANSLATION_MAX_RETRIES,
                    error,
                )
                return text

            backoff_seconds = 2**attempt
            logger.warning(
                "MyMemory translation request rejected; retrying in %d seconds (%d/%d): %s",
                backoff_seconds,
                attempt + 1,
                TRANSLATION_MAX_RETRIES,
                error,
            )
            time.sleep(backoff_seconds)

    translated_text = " ".join(translated_chunks)
    with _translation_lock:
        _translation_cache[cache_key] = translated_text
    return translated_text


def build_country_documents(
    targets: list[Target],
    results: list[ScrapeResult],
    output_dir: Path | None = None,
    translation: TranslationConfig | None = None,
    analysis: AnalysisConfig | None = None,
) -> list[Path]:
    """Create one Word document per country with its indicators, summaries and charts."""
    from docx import Document
    from docx.image.exceptions import UnrecognizedImageError
    from docx.shared import Inches, RGBColor

    output_path = output_dir or WORD_DOCS_DIR
    output_path.mkdir(parents=True, exist_ok=True)
    translation = translation or TranslationConfig()
    analysis = analysis or AnalysisConfig()

    results_by_slug = {result.slug: result for result in results}
    targets_by_country: dict[str, dict[str, list[Target]]] = {}
    for target in targets:
        targets_by_country.setdefault(target.country, {}).setdefault(target.section, []).append(target)

    doc_paths: list[Path] = []
    for country, sections in sorted(targets_by_country.items()):
        document = Document()
        document.add_heading(country.replace("-", " ").title(), level=1)

        for section, section_targets in sections.items():
            document.add_heading(SECTION_TITLES.get(section, section.replace("_", " ").title()), level=2)

            for target in section_targets:
                document.add_heading(target.label or target.indicator.replace("-", " ").title(), level=3)

                result = results_by_slug.get(target.slug)
                if result and result.summary_ok and result.summary:
                    if translation.enabled:
                        translated_summary = translate_text(
                            result.summary,
                            target_language=translation.language,
                            email=translation.email,
                        )
                        document.add_paragraph(translated_summary)
                    else:
                        document.add_paragraph(result.summary)
                    analysis_paragraph = document.add_paragraph()
                    if analysis.enabled:
                        try:
                            analysis_result = analyze_summary(
                                result.summary,
                                indicator=target.indicator,
                                country=target.country,
                                config=analysis,
                            )
                        except (requests.RequestException, KeyError, TypeError, ValueError, RuntimeError) as exc:
                            analysis_result = AnalysisResult(
                                impact="erreur",
                                explanation=f"Erreur d'analyse : {exc}",
                            )
                    else:
                        analysis_result = AnalysisResult(
                            impact="erreur",
                            explanation="Erreur d'analyse : module non configuré.",
                        )
                    analysis_run = analysis_paragraph.add_run(analysis_result.explanation)
                    analysis_run.font.color.rgb = {
                        "favorable": RGBColor(0x00, 0x80, 0x00),
                        "défavorable": RGBColor(0xC0, 0x00, 0x00),
                        "neutre": RGBColor(0x80, 0x80, 0x80),
                        "erreur": RGBColor(0xC0, 0x00, 0x00),
                    }[analysis_result.impact]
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