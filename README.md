# Agentic Code Reviewer

An AI-powered, agentic GitHub Pull Request (PR) code review system built with Python, FastAPI, Google Gemini and LangGraph.

It combines LLM-based analysis with static code analysis to identify potential bugs, security vulnerabilities and code quality issues.

The system generates structured findings, stores review history in PostgreSQL, and supports human approval before publishing review comments to GitHub.

## Key Features

- **GitHub PR Analysis:** Fetch pull request metadata, changed files and diffs.
- **AI-Powered Bug Detection:** Use Google Gemini to identify potential code issues.
- **Static Analysis:** Integrate Bandit and Semgrep for additional security and code analysis.
- **Agent Orchestration:** Coordinate analysis tasks using LangGraph.
- **Finding Aggregation:** Combine and deduplicate findings from multiple analysis sources.
- **Finding Policy:** Filter low-confidence and selected false-positive findings.
- **Human Approval:** Approve or reject individual findings before publication.
- **GitHub Review Publishing:** Publish approved findings as pull request review comments.
- **Review History:** Store and retrieve previous reviews and findings using PostgreSQL.
- **Automated Testing:** Validate application functionality with pytest.

## Architecture

```mermaid
flowchart TD
    A[GitHub Pull Request] --> B[FastAPI]
    B --> C[GitHub API Client]
    C --> D[PR Context Builder]
    D --> E[LangGraph Workflow]

    E --> F[Gemini Bug Analysis]
    E --> G[Bandit Static Analysis]
    E --> H[Semgrep Static Analysis]

    F --> I[Finding Aggregation]
    G --> I
    H --> I

    I --> J[Finding Policy]
    J --> K[Structured Review Results]
    K --> L[(PostgreSQL)]

    L --> M[Human Approval]
    M --> N[GitHub Review Publishing]
```

## Technology Stack

| Component | Technology |
|---|---|
| Language | Python 3.12 |
| Backend API | FastAPI |
| AI Model | Google Gemini |
| Agent Orchestration | LangGraph |
| GitHub Integration | GitHub REST API |
| HTTP Client | HTTPX |
| Validation | Pydantic |
| Static Analysis | Bandit, Semgrep |
| Database | PostgreSQL |
| ORM | SQLAlchemy |
| Database Migrations | Alembic |
| Testing | Pytest, pytest-asyncio |
| Code Quality | Ruff |

## Project Structure

```text
agentic-code-reviewer/
│
├── app/
│   ├── agents/
│   │   ├── bug_reviewer.py
│   │   ├── graph.py
│   │   ├── nodes.py
│   │   └── state.py
│   │
│   ├── analysis/
│   │   ├── bandit_runner.py
│   │   ├── context_builder.py
│   │   ├── diff_parser.py
│   │   ├── finding_aggregator.py
│   │   ├── finding_policy.py
│   │   └── semgrep_runner.py
│   │
│   ├── api/
│   │   └── routes/
│   │       └── reviews.py
│   │
│   ├── database/
│   │   ├── models.py
│   │   └── session.py
│   │
│   ├── github/
│   │   ├── client.py
│   │   └── repository_manager.py
│   │
│   ├── llm/
│   │   └── gemini_client.py
│   │
│   ├── repositories/
│   │   └── review_repository.py
│   │
│   ├── schemas/
│   │   ├── findings.py
│   │   └── review.py
│   │
│   ├── services/
│   │   ├── publishing_service.py
│   │   └── review_service.py
│   │
│   ├── config.py
│   └── main.py
│
├── migrations/
│   ├── versions/
│   └── env.py
│
├── scripts/
│   ├── analyze_live_pr_diff.py
│   ├── build_live_pr_context.py
│   ├── test_gemini.py
│   └── test_live_github_pr.py
│
├── evaluation/
│   ├── benchmarks/
│   └── dataset/
│
├── tests/
│   ├── e2e/
│   ├── integration/
│   └── unit/
│
├── docker/
├── docs/
├── .env.example
├── .gitignore
├── alembic.ini
├── pyproject.toml
└── README.md
```

## Prerequisites

- Python 3.12
- PostgreSQL 17 or compatible version
- Git
- Google Gemini API key
- GitHub personal access token with appropriate repository permissions

## Installation and Setup

### 1. Clone the Repository

```bash
git clone <repository-url>
cd agentic-code-reviewer
```

### 2. Create a Virtual Environment

```bash
python -m venv venv
```

Activate on Windows PowerShell:

```powershell
.\venv\Scripts\Activate.ps1
```

### 3. Install Dependencies

```bash
python -m pip install -e ".[dev]"
```

### 4. Configure Environment Variables

Create a local environment file:

```powershell
Copy-Item .env.example .env
```

Configure the required values in `.env`:

```env
# Application
APP_NAME=Agentic Code Reviewer
APP_ENV=development
DEBUG=true

# API
API_HOST=127.0.0.1
API_PORT=8000

# Google Gemini
GEMINI_API_KEY=your_gemini_api_key
GEMINI_PRIMARY_MODEL=your_primary_model
GEMINI_ESCALATION_MODEL=your_escalation_model

# GitHub
GITHUB_TOKEN=your_github_token
GITHUB_WEBHOOK_SECRET=

# Database
DATABASE_URL=postgresql+psycopg://postgres:your_password@localhost:5432/agentic_code_reviewer

# Observability
LANGSMITH_TRACING=false
LANGSMITH_API_KEY=
LANGSMITH_PROJECT=agentic-code-reviewer
```

Keep `.env` private. Never commit API keys, tokens or database credentials to Git.

### 5. Set Up the Database

Create a PostgreSQL database named:

```text
agentic_code_reviewer
```

Apply database migrations:

```bash
alembic upgrade head
```

### 6. Start the Application

```bash
python -m uvicorn app.main:app --reload
```

The API will be available at:

| Service | URL |
|---|---|
| API | http://127.0.0.1:8000 |
| Swagger UI | http://127.0.0.1:8000/docs |
| Health Check | http://127.0.0.1:8000/health |

## API Endpoints

Base URL:

```text
/api/v1/reviews
```

### 1. Analyze a GitHub Pull Request

**POST** `/api/v1/reviews/github`

Request:

```json
{
  "owner": "username",
  "repo": "repository-name",
  "pull_number": 1
}
```

The application fetches the pull request, analyzes its changes and saves the structured review results.

### 2. Approve or Reject a Finding

**PATCH** `/api/v1/reviews/findings/{finding_id}/approval`

Request:

```json
{
  "approval_status": "approved"
}
```

Allowed values:

- `approved`
- `rejected`

### 3. Publish Approved Findings

**POST** `/api/v1/reviews/{review_id}/publish`

Publishes eligible, human-approved findings as GitHub pull request review comments.

### 4. Retrieve Review History

**GET** `/api/v1/reviews`

Optional query parameters:

| Parameter | Default | Description |
|---|---:|---|
| page | 1 | Page number |
| page_size | 10 | Number of records per page (maximum 100) |

Example:

```text
/api/v1/reviews?page=1&page_size=10
```

### 5. Retrieve Review Details

**GET** `/api/v1/reviews/{review_id}`

Returns saved review metadata and associated findings, including approval and publication status.

## Review Workflow

1. Submit a GitHub pull request for analysis.
2. Fetch PR metadata, changed files and source code at the relevant commit.
3. Run Gemini, Bandit and Semgrep analysis through the review workflow.
4. Aggregate and filter the findings.
5. Save review results in PostgreSQL.
6. Retrieve the review and inspect its findings.
7. Approve or reject findings individually.
8. Publish approved findings to GitHub.
9. Retrieve review history whenever required.

## Running Tests

Run the complete test suite:

```bash
pytest -v
```

Run tests with coverage:

```bash
pytest --cov=app --cov-report=term-missing
```

Run a specific test module:

```bash
pytest tests/unit/test_publishing_service.py -v
```

## Code Quality

Run Ruff:

```bash
ruff check app tests
```

Check Python compilation:

```bash
python -m compileall app
```

## Security Considerations

- Store credentials in environment variables.
- Exclude `.env` from version control.
- Use Pydantic `SecretStr` for sensitive configuration.
- Validate GitHub repository and pull request inputs.
- Check out the exact pull request commit for analysis.
- Validate review comment locations against added lines in the PR diff.
- Require human approval before publishing findings.
- Avoid automatically publishing unapproved findings.

## Development Status

### Implemented

- [x] FastAPI application and configuration
- [x] GitHub API client
- [x] Pull request metadata and file retrieval
- [x] Pull request diff parsing and context building
- [x] Gemini-based bug analysis
- [x] LangGraph review orchestration
- [x] Bandit static analysis
- [x] Semgrep static analysis
- [x] Finding aggregation and deduplication
- [x] Finding confidence and false-positive filtering
- [x] PostgreSQL database integration
- [x] SQLAlchemy models and Alembic migrations
- [x] Review history and detail APIs
- [x] Human approval workflow
- [x] GitHub review publishing service
- [x] Unit tests

### Planned

- [ ] Docker and Docker Compose setup
- [ ] Dedicated integration and end-to-end tests
- [ ] Benchmark dataset and evaluation framework
- [ ] Expanded documentation and API examples
- [ ] LangSmith tracing integration
- [ ] Production deployment and operational monitoring

## License

This project is licensed under the MIT License.