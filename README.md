# TE Scraper

TE Scraper is a Python project that collects macroeconomic data from TradingEconomics, extracts the written summary and the chart for each target, and produces one Word document per country.

The project is designed to keep the final deliverable simple: the only persisted output is the DOCX file. Summaries are translated globally when translation is enabled, and the chart is embedded directly into the document.

## Highlights

- Scrapes TradingEconomics indicator pages.
- Extracts the summary text from the page HTML.
- Captures the chart with the Highcharts export API.
- Translates every summary with one global configuration switch.
- Extracts the movement stated by each summary and displays it for the related currency.
- Uses Gemini context analysis to account for the complete summary, including negations and contrasts.
- Generates Word documents as the only final deliverable.
- Supports multiple indicators per country in the YAML configuration.

## Tech Stack

<p align="left">
  <img src="https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/Requests-222222?style=for-the-badge&logo=python&logoColor=white" alt="Requests">
  <img src="https://img.shields.io/badge/BeautifulSoup-8B5A2B?style=for-the-badge&logo=python&logoColor=white" alt="Beautiful Soup 4">
  <img src="https://img.shields.io/badge/Pydantic-E92063?style=for-the-badge&logo=pydantic&logoColor=white" alt="Pydantic">
  <img src="https://img.shields.io/badge/PyYAML-000000?style=for-the-badge&logo=yaml&logoColor=white" alt="PyYAML">
  <img src="https://img.shields.io/badge/Playwright-45BA4B?style=for-the-badge&logo=playwright&logoColor=white" alt="Playwright">
  <img src="https://img.shields.io/badge/python--docx-2F6DB2?style=for-the-badge&logo=microsoftword&logoColor=white" alt="python-docx">
  <img src="https://img.shields.io/badge/MyMemory%20Translation-4285F4?style=for-the-badge&logo=googletranslate&logoColor=white" alt="MyMemory Translation">
  <img src="https://img.shields.io/badge/Pytest-0A9EDC?style=for-the-badge&logo=pytest&logoColor=white" alt="Pytest">
</p>

## Project Structure

- `main.py`: root entry point for running the scraper.
- `src/config.py`: YAML configuration loading and validation.
- `src/fetcher.py`: HTTP requests for summary pages.
- `src/parser.py`: HTML parsing for summary extraction.
- `src/chart_capture.py`: Highcharts chart export via Playwright.
- `src/storage.py`: Word document creation.
- `config/targets.yaml`: scraping targets and global translation settings.
- `tests/`: automated tests for config and Word export.

## Requirements

- Python 3.11 or newer.
- A working virtual environment.
- Playwright browser binaries installed.

If you have not installed the browsers yet, run:

```bash
python -m playwright install
```

## Quick Start

1. Create and activate a virtual environment.
2. Install the project dependencies.
3. Install Playwright browser binaries.
4. Run the scraper from the project root.

Example:

```bash
python -m pip install -e .
python -m playwright install
python main.py
```

## Configuration

All runtime configuration lives in `config/targets.yaml`.

Example:

```yaml
targets:
  - country: united-states
    label: "United States"
    sections:
      economic:
        - retail-sales
      prices:
        - inflation-cpi
      employment:
        - unemployment-rate
      central_bank:
        - interest-rate
  - country: australia
    label: "Australia CPI"
    sections:
      economic:
        - retail-sales
      prices:
        - consumer-price-index-cpi
      employment: []
      central_bank: []

request:
  timeout: 15
  delay_seconds: 3
  user_agent: "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"

translation:
  enabled: on
  language: fr

playwright:
  timeout_ms: 45000
  viewport_width: 1280
  viewport_height: 900
  chart_container_selector: "#chart"
```

Notes:

- `indicator` can be a single value or a list of values.
- `sections` groups indicators for each country into `economic`, `prices`,
  `employment` and `central_bank`. These technical keys are displayed in
  French in the Word document.
- Each section can contain several indicators or be empty. The section order in
  `targets.yaml` is preserved in the Word document.
- `translation.enabled` controls translation for all summaries.
- `translation.language` defines the target language globally.
- `translation.email` is optional. When supplied, it is sent as MyMemory's `de` parameter and can provide a higher daily quota.
- Translation uses the keyless MyMemory online API. Each request is limited to 500 UTF-8 bytes, so long summaries are split into multiple requests, throttled, retried on temporary errors, and cached during the run.

Example:

```yaml
translation:
  enabled: on
  language: fr
  email: "ton@email.com"

analysis:
  enabled: on
  model: "gemini-3.1-flash"
  fallback_model: "gemini-2.5-flash"
  retry_attempts: 2
  timeout_seconds: 30
```

The email can also be supplied through the `MYMEMORY_EMAIL` environment variable.

Context analysis uses the Gemini API. Create a key in
[Google AI Studio](https://aistudio.google.com/app/apikey), copy
[.env.example](./.env.example) to `.env`, and replace the placeholder:

```text
GEMINI_API_KEY=your_real_key
```

`python-dotenv` loads this file automatically. Never commit `.env` or share
the key; it is excluded by `.gitignore`. The model receives the complete
original summary and must return the observed movement, a currency impact, and
an exact evidence quote. If the API is unavailable or returns invalid data,
the Word document contains an explicit analysis error instead of an invented
conclusion.

The default model is `gemini-3.1-flash`, which is better suited to the free
tier and repeated indicator analyses. If the selected model is temporarily
busy, the scraper retries it and then uses `fallback_model`. A `429 Too Many Requests` switches immediately to the
fallback without retrying the same model. Other temporary failures use
exponential backoff; set `retry_attempts` to `0` to disable retries. If maximum
reasoning quality is more important than volume or cost, set `model` to
`gemini-3.1-pro-preview` in `config/targets.yaml`; that model may require a
paid plan or an available Pro quota.

## Output

The scraper writes the final Word documents to `data/word/`.

Intermediate files are intentionally not kept as final deliverables.

## How It Works

1. Load the YAML configuration.
2. Expand any target that contains multiple indicators.
3. Fetch the TradingEconomics summary HTML.
4. Parse the summary text.
5. Export the chart with Highcharts through Playwright.
6. Translate summaries if global translation is enabled.
7. Analyze each original (English) summary with the configured context model.
8. Build one Word document per country, including the currency-specific movement after each summary.

## Testing

Run the test suite with:

```bash
python -m pytest
```

## License

TE Scraper is licensed under the MIT License. See [LICENSE](LICENSE).