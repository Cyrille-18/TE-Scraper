from pathlib import Path

from src.config import load_settings


def test_load_settings_expands_indicator_lists(tmp_path: Path) -> None:
    config_path = tmp_path / "targets.yaml"
    config_path.write_text(
        """targets:
  - country: australia
    indicator:
      - consumer-price-index-cpi
      - retail-sales
    label: Australia

request:
  timeout: 15
  delay_seconds: 3
  user_agent: test-agent

translation:
  enabled: on
  language: fr

playwright:
  timeout_ms: 45000
  viewport_width: 1280
  viewport_height: 900
  chart_container_selector: '#chart'
""",
        encoding="utf-8",
    )

    settings = load_settings(str(config_path))

    assert len(settings.targets) == 2
    assert [target.indicator for target in settings.targets] == [
        "consumer-price-index-cpi",
        "retail-sales",
    ]
    assert settings.translation.enabled is True
    assert settings.translation.language == "fr"


def test_analysis_uses_free_tier_context_model_by_default(tmp_path: Path) -> None:
    config_path = tmp_path / "targets.yaml"
    config_path.write_text(
        """targets:
  - country: australia
    indicator: retail-sales
    label: Australia

request:
  timeout: 15
  delay_seconds: 3
  user_agent: test-agent

playwright:
  timeout_ms: 45000
  viewport_width: 1280
  viewport_height: 900
  chart_container_selector: '#chart'
""",
        encoding="utf-8",
    )

    settings = load_settings(str(config_path))

    assert settings.analysis.model == "gemini-3.1-flash"


def test_load_settings_expands_yaml_sections(tmp_path: Path) -> None:
    config_path = tmp_path / "targets.yaml"
    config_path.write_text(
        """targets:
  - country: australia
    label: Australia
    sections:
      economic:
        - retail-sales
      central_bank:
        - interest-rate

request:
  timeout: 15
  delay_seconds: 3
  user_agent: test-agent

playwright:
  timeout_ms: 45000
  viewport_width: 1280
  viewport_height: 900
  chart_container_selector: '#chart'
""",
        encoding="utf-8",
    )

    settings = load_settings(str(config_path))

    assert [(target.indicator, target.section) for target in settings.targets] == [
        ("retail-sales", "economic"),
        ("interest-rate", "central_bank"),
    ]