
# Agentic Code Reviewer

An agentic AI-powered code review system that analyzes GitHub pull requests, identifies potential bugs and security issues, and generates structured, actionable review feedback.

## Project Goals

- Analyze GitHub pull request changes.
- Identify bugs, security vulnerabilities, and code quality issues.
- Use AI-powered analysis with structured findings.
- Combine AI analysis with static code analysis.
- Support manual and automatic pull request reviews.
- Require human approval before publishing review comments.
- Evaluate review quality using a benchmark dataset.

## Technology Stack

| Component | Technology |
|---|---|
| Language | Python 3.12 |
| API | FastAPI |
| AI Model | Google Gemini |
| Orchestration | LangGraph |
| GitHub Integration | GitHub REST API |
| HTTP Client | HTTPX |
| Validation | Pydantic |
| Static Analysis | Semgrep, Bandit |
| Database | PostgreSQL |
| ORM | SQLAlchemy |
| Migrations | Alembic |
| Testing | Pytest |
| Code Quality | Ruff |
| Observability | LangSmith |

## Project Structure

```text
agentic-code-reviewer/
├── app/
│   ├── agents/
│   ├── analysis/
│   ├── api/
│   │   └── routes/
│   ├── database/
│   ├── github/
│   ├── llm/
│   ├── schemas/
│   ├── services/
│   ├── config.py
│   └── main.py
├── docker/
├── docs/
├── evaluation/
│   ├── benchmarks/
│   └── dataset/
├── tests/
│   ├── e2e/
│   ├── integration/
│   └── unit/
├── .env.example
├── .gitignore
├── pyproject.toml
└── README.md
```

## Setup

### 1. Clone the repository

```bash
git clone <repository-url>
cd agentic-code-reviewer
```

### 2. Create a virtual environment

```bash
python -m venv venv
```

Activate on Windows PowerShell:

```powershell
.\venv\Scripts\Activate.ps1
```

### 3. Install dependencies

```bash
python -m pip install -e ".[dev]"
```

### 4. Configure environment variables

```powershell
Copy-Item .env.example .env
```

Add the required credentials to `.env` when the integrations are implemented.

### 5. Run the API

```bash
uvicorn app.main:app --reload
```

API: http://127.0.0.1:8000

Swagger documentation: http://127.0.0.1:8000/docs

Health check: http://127.0.0.1:8000/health

## Run Tests

```bash
pytest -v
```

## Run Code Quality Checks

```bash
ruff check app tests
```

## Current Development Status

- [x] Initial project structure
- [x] Python environment and dependency configuration
- [x] Environment settings with Pydantic
- [x] FastAPI application setup
- [x] Root and health endpoints
- [x] Initial automated tests
- [ ] GitHub API integration
- [ ] Pull request diff processing
- [ ] AI-powered code analysis
- [ ] LangGraph review workflow
- [ ] Static analysis integration
- [ ] Structured review reports
- [ ] GitHub review publishing
- [ ] Evaluation and benchmarking

## Security

- Secrets are stored in local environment variables.
- `.env` files are excluded from Git.
- GitHub review publication will require human approval.

## License

MIT License
