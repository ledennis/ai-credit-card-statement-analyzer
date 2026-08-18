# AI Credit Card Statement Analyzer

A FastAPI service that accepts PDF credit card statements and returns an organized JSON overview using LLM-powered extraction.

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

cp .env.example .env
# Edit .env with your OPENAI_API_KEY
```

## Run

```bash
uvicorn statement_analyzer.main:app --reload
```

OpenAPI docs: http://localhost:8000/docs

## Usage

```bash
curl -X POST http://localhost:8000/analyze \
  -F "file=@statement.pdf"
```

## Response

Returns a `StatementOverview` JSON with statement metadata, summary balances, and a transaction list.

## Privacy Note

PDFs are sent to the configured LLM provider (OpenAI by default) for parsing. No data is persisted by this service.

## Tests

```bash
pytest
```
