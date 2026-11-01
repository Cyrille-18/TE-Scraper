"""Context-aware analysis of economic summaries through the Gemini API."""

from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import time

import requests
from dotenv import load_dotenv

from .config import AnalysisConfig

load_dotenv(Path(__file__).resolve().parents[1] / ".env")


@dataclass(frozen=True)
class AnalysisResult:
    """Validated result returned by the analysis model."""

    impact: str
    explanation: str


_ALLOWED_IMPACTS = {"favorable", "défavorable", "neutre"}
_API_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
_TRANSIENT_STATUS_CODES = {429, 500, 502, 503, 504}


class _TransientGeminiError(RuntimeError):
    """A provider error that may succeed with a retry or another model."""
CURRENCY_CODES = {
    "australia": "AUD",
    "canada": "CAD",
    "euro-area": "EUR",
    "japan": "JPY",
    "new-zealand": "NZD",
    "switzerland": "CHF",
    "united-kingdom": "GBP",
    "united-states": "USD",
}


def _prompt(summary: str, indicator: str, currency: str) -> str:
    return f"""Analyse le résumé économique complet ci-dessous, pas seulement des mots isolés.
Tu dois décrire uniquement le mouvement réellement constaté dans le texte.
Ne déduis pas qu'une évolution est bonne ou mauvaise pour l'économie.
Pour l'impact sur la monnaie, applique seulement la convention de marché de
l'indicateur et tiens compte des négations, contrastes, comparaisons et de la
phrase complète. Si le résumé est ambigu, réponds neutre.

Retourne uniquement un JSON valide, sans markdown :
{{"movement":"...", "impact":"favorable|défavorable|neutre", "evidence":"courte citation exacte du résumé"}}

Indicateur : {indicator}
Monnaie : {currency}
Résumé : {summary}"""


def _extract_json(text: str) -> dict[str, str]:
    """Parse JSON even when a provider accidentally wraps it in code fences."""
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.IGNORECASE)
    payload = json.loads(cleaned)
    if not isinstance(payload, dict):
        raise ValueError("La réponse d'analyse n'est pas un objet JSON")
    return payload


def _provider_error(response: requests.Response) -> str:
    try:
        provider_error = response.json().get("error", {}).get("message")
    except (ValueError, AttributeError):
        provider_error = None
    return provider_error or f"HTTP {response.status_code}"


def _request_analysis(
    summary: str,
    indicator: str,
    currency: str,
    model: str,
    api_key: str,
    config: AnalysisConfig,
) -> requests.Response:
    """Request an analysis, retrying temporary provider failures."""
    payload = {
        "contents": [{"parts": [{"text": _prompt(summary, indicator, currency)}]}],
        "generationConfig": {
            "temperature": 0,
            "responseMimeType": "application/json",
        },
    }
    last_error = ""
    is_transient = False
    for attempt in range(config.retry_attempts + 1):
        try:
            response = requests.post(
                _API_URL.format(model=model),
                params={"key": api_key},
                json=payload,
                timeout=config.timeout_seconds,
            )
        except requests.RequestException:
            if attempt >= config.retry_attempts:
                raise
            time.sleep(2**attempt)
            continue

        if response.status_code < 400:
            return response

        detail = _provider_error(response)
        last_error = detail
        is_transient = (
            response.status_code in _TRANSIENT_STATUS_CODES
            or "high demand" in detail.lower()
            or "temporarily unavailable" in detail.lower()
        )
        # A 429 is a quota/rate-limit response. Retrying the same model
        # immediately only consumes more requests, so let the fallback model
        # handle it instead.
        if (
            not is_transient
            or response.status_code == 429
            or attempt >= config.retry_attempts
        ):
            break
        time.sleep(2**attempt)

    if is_transient:
        raise _TransientGeminiError(f"Gemini a refusé la requête : {last_error}")
    raise RuntimeError(f"Gemini a refusé la requête : {last_error}")


def analyze_summary(
    summary: str,
    indicator: str,
    country: str,
    config: AnalysisConfig,
) -> AnalysisResult:
    """Analyze the complete summary and fail explicitly when it is unavailable."""
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY n'est pas configurée")

    currency = CURRENCY_CODES.get(country, country.replace("-", " ").upper())
    models = [config.model]
    if config.fallback_model and config.fallback_model not in models:
        models.append(config.fallback_model)
    last_error: RuntimeError | None = None
    for model in models:
        try:
            response = _request_analysis(
                summary, indicator, currency, model, api_key, config
            )
            break
        except _TransientGeminiError as exc:
            last_error = exc
        except RuntimeError:
            raise
    else:
        raise last_error or RuntimeError("Gemini n'a fourni aucune réponse")

    body = response.json()
    text = body["candidates"][0]["content"]["parts"][0]["text"]
    result = _extract_json(text)
    movement = str(result.get("movement", "")).strip()
    impact = str(result.get("impact", "")).strip().lower()
    evidence = str(result.get("evidence", "")).strip()
    if impact not in _ALLOWED_IMPACTS or not movement or not evidence:
        raise ValueError("La réponse d'analyse est incomplète ou invalide")
    return AnalysisResult(
        impact=impact,
        explanation=f"{movement} pour {currency}. Justification : « {evidence} »",
    )
