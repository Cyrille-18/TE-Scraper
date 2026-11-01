from unittest.mock import patch

from src.analysis import analyze_summary
from src.config import AnalysisConfig


def test_analyze_summary_uses_complete_context_and_evidence() -> None:
    response = type("Response", (), {
        "status_code": 200,
        "json": lambda self: {
            "candidates": [{
                "content": {"parts": [{
                    "text": (
                        '{"movement":"Inflation en hausse",'
                        '"impact":"favorable",'
                        '"evidence":"inflation increased despite weaker demand"}'
                    )
                }]}
            }]
        },
    })()
    with patch.dict("os.environ", {"GEMINI_API_KEY": "test-key"}), patch(
        "src.analysis.requests.post", return_value=response
    ) as request:
        result = analyze_summary(
            "Inflation increased despite weaker demand.",
            indicator="inflation-cpi",
            country="united-states",
            config=AnalysisConfig(enabled=True),
        )

    assert result.impact == "favorable"
    assert "pour USD." in result.explanation
    assert "despite weaker demand" in result.explanation
    assert "temperature" in request.call_args.kwargs["json"]["generationConfig"]


def test_analyze_summary_fails_when_api_key_is_missing() -> None:
    with patch.dict("os.environ", {}, clear=True):
        try:
            analyze_summary(
                "The indicator was stable.",
                indicator="interest-rate",
                country="united-states",
                config=AnalysisConfig(enabled=True),
            )
        except RuntimeError as exc:
            assert "GEMINI_API_KEY" in str(exc)
        else:
            raise AssertionError("Expected a missing API key error")


def test_analyze_summary_uses_fallback_after_temporary_provider_failure() -> None:
    rejected = type("Response", (), {
        "status_code": 503,
        "json": lambda self: {"error": {"message": "This model is currently experiencing high demand."}},
    })()
    accepted = type("Response", (), {
        "status_code": 200,
        "json": lambda self: {
            "candidates": [{
                "content": {"parts": [{
                    "text": (
                        '{"movement":"Stable","impact":"neutre",'
                        '"evidence":"The indicator was stable"}'
                    )
                }]}
            }]
        },
    })()
    with patch.dict("os.environ", {"GEMINI_API_KEY": "test-key"}), patch(
        "src.analysis.requests.post", side_effect=[rejected, accepted]
    ) as request, patch("src.analysis.time.sleep"):
        result = analyze_summary(
            "The indicator was stable.",
            indicator="interest-rate",
            country="united-states",
            config=AnalysisConfig(
                enabled=True,
                model="busy-model",
                fallback_model="available-model",
                retry_attempts=0,
            ),
        )

    assert result.impact == "neutre"
    assert request.call_count == 2
    assert request.call_args_list[1].args[0].endswith("/available-model:generateContent")


def test_analyze_summary_does_not_retry_rate_limited_model() -> None:
    rejected = type("Response", (), {
        "status_code": 429,
        "json": lambda self: {"error": {"message": "Too Many Requests"}},
    })()
    accepted = type("Response", (), {
        "status_code": 200,
        "json": lambda self: {
            "candidates": [{
                "content": {"parts": [{
                    "text": (
                        '{"movement":"Stable","impact":"neutre",'
                        '"evidence":"The indicator was stable"}'
                    )
                }]}
            }]
        },
    })()
    with patch.dict("os.environ", {"GEMINI_API_KEY": "test-key"}), patch(
        "src.analysis.requests.post", side_effect=[rejected, accepted]
    ) as request, patch("src.analysis.time.sleep") as sleep:
        analyze_summary(
            "The indicator was stable.",
            indicator="interest-rate",
            country="united-states",
            config=AnalysisConfig(
                enabled=True,
                model="rate-limited-model",
                fallback_model="available-model",
                retry_attempts=2,
            ),
        )

    assert request.call_count == 2
    sleep.assert_not_called()
