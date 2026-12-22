# Agentic Code Reviewer

An AI-powered, agentic GitHub Pull Request (PR) code review system built with Python, FastAPI, Google Gemini, and LangGraph.

It combines LLM-based analysis with static code analysis to identify potential bugs and security vulnerabilities. Review findings are normalized, deduplicated, stored in PostgreSQL, and placed under human approval before GitHub publication.

The system also supports asynchronous review processing using Celery and Redis, Docker-based deployment, and automated CI checks through GitHub Actions.

## Key Features

- **GitHub PR Analysis:** Fetch pull request metadata, changed files, diffs, and source code at the exact PR commit.
- **AI-Powered Bug Detection:** Use Google Gemini to identify potential bugs and security issues.
- **Gemini Reliability:** Bounded retries and automatic escalation to a configured backup model after retryable primary-model failures.
- **Static Analysis:** Integrate Bandit and Semgrep.
- **Agent Orchestration:** Coordinate analysis tasks using LangGraph.
- **Finding Aggregation:** Normalize and deduplicate findings across analysis sources.
- **Source Attribution:** Preserve all tools responsible for identifying each finding.
- **Finding Policy:** Filter low-confidence findings and selected false positives.
- **Background Processing:** Process reviews asynchronously using Celery and Redis.
- **Review History:** Store and retrieve reviews and findings using PostgreSQL.
- **Human Approval:** Approve or reject individual findings before publication.
- **GitHub Review Publishing:** Publish eligible approved findings as pull request review comments.
- **Docker Support:** Run application services using Docker Compose.
- **Automated CI:** Run linting and automated tests using GitHub Actions.

## Architecture

```mermaid
flowchart TD
    A[GitHub Pull Request] --> B[FastAPI]
    B --> C{Review Mode}

    C -->|Synchronous| D[Review Service]
    C -->|Asynchronous| E[Redis Queue]
    E --> F[Celery Worker]
    F --> D

    D --> G[GitHub API Client]
    G --> H[PR Context Builder]
    H --> I[LangGraph Workflow]

    I --> J[Gemini Bug Analysis]
    I --> K[Bandit Analysis]
    I --> L[Semgrep Analysis]

    J --> M[Finding Aggregation]
    K --> M
    L --> M

    M --> N[Finding Policy]
    N --> O[Structured Review Results]
    O --> P[(PostgreSQL)]

    P --> Q[Human Approval]
    Q --> R[GitHub Review Publishing]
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
| Database | PostgreSQL 17 |
| ORM | SQLAlchemy |
| Database Migrations | Alembic |
| Background Tasks | Celery |
| Message Broker | Redis |
| Containerization | Docker, Docker Compose |
| Testing | Pytest, pytest-asyncio |
| Code Quality | Ruff |
| CI | GitHub Actions |
| Logging | Structlog |

## Project Structure

```text
agentic-code-reviewer/
|
+-- app/
|   +-- agents/
|   |   +-- bug_reviewer.py
|   |   +-- graph.py
|   |   +-- nodes.py
|   |   +-- state.py
|   |
|   +-- analysis/
|   |   +-- bandit_runner.py
|   |   +-- context_builder.py
|   |   +-- diff_parser.py
|   |   +-- finding_aggregator.py
|   |   +-- finding_policy.py
|   |   +-- semgrep_runner.py
|   |
|   +-- api/
|   |   +-- routes/
|   |       +-- reviews.py
|   |
|   +-- database/
|   |   +-- models.py
|   |   +-- session.py
|   |
|   +-- github/
|   |   +-- client.py
|   |   +-- repository_manager.py
|   |
|   +-- llm/
|   |   +-- gemini_client.py
|   |
|   +-- repositories/
|   |   +-- review_repository.py
|   |
|   +-- schemas/
|   |   +-- findings.py
|   |   +-- review.py
|   |
|   +-- services/
|   |   +-- publishing_service.py
|   |   +-- review_service.py
|   |
|   +-- tasks/
|   |   +-- review_tasks.py
|   |
|   +-- celery_app.py
|   +-- config.py
|   +-- logging_config.py
|   +-- main.py
|   +-- redis_client.py
|
+-- migrations/
|   +-- versions/
|   +-- env.py
|   +-- script.py.mako
|
+-- scripts/
|   +-- analyze_live_pr_diff.py
|   +-- build_live_pr_context.py
|   +-- test_gemini.py
|   +-- test_live_github_pr.py
|
+-- tests/
|   +-- integration/
|   +-- unit/
|
+-- .github/
|   +-- workflows/
|       +-- ci.yml
|
+-- .dockerignore
+-- .env.example
+-- .gitignore
+-- LICENSE
+-- Dockerfile
+-- compose.yaml
+-- alembic.ini
+-- pyproject.toml
+-- review_demo.py
+-- README.md
```

## Prerequisites

- Python 3.12
- PostgreSQL 17 or compatible version
- Git
- Google Gemini API key
- GitHub personal access token with appropriate repository permissions
- Docker Desktop and Docker Compose for containerized setup

## Installation and Setup

### Option 1: Local Development

#### 1. Clone the repository

```bash
git clone https://github.com/vidhansaundarmal1730-j/Agentic-Code-Reviewer.git
cd Agentic-Code-Reviewer
```

#### 2. Create a virtual environment

```bash
python -m venv venv
```

Activate on Windows PowerShell:

```powershell
.\venv\Scripts\Activate.ps1
```

#### 3. Install dependencies

```bash
python -m pip install -e ".[dev]"
```

#### 4. Configure environment variables

```powershell
Copy-Item .env.example .env
```

Configure your local `.env` file with your credentials and settings:

```env
APP_NAME=Agentic Code Reviewer
APP_ENV=development
DEBUG=true

API_HOST=127.0.0.1
API_PORT=8000

GEMINI_API_KEY=your_gemini_api_key
GEMINI_PRIMARY_MODEL=your_primary_model
GEMINI_ESCALATION_MODEL=your_backup_model

GITHUB_TOKEN=your_github_token
GITHUB_WEBHOOK_SECRET=

DATABASE_URL=postgresql+psycopg://postgres:your_password@localhost:5432/agentic_code_reviewer

LANGSMITH_TRACING=false
LANGSMITH_API_KEY=
LANGSMITH_PROJECT=agentic-code-reviewer
```

Keep `.env` private. Never commit API keys, tokens, or database credentials.

LangSmith tracing is optional and is not required to run the application.

#### 5. Set up PostgreSQL

Create a PostgreSQL database named `agentic_code_reviewer`.

Apply migrations:

```bash
alembic upgrade head
```

#### 6. Start the API

```bash
python -m uvicorn app.main:app --reload
```

Local API URLs:

| Service | URL |
|---|---|
| API | http://127.0.0.1:8000 |
| Swagger UI | http://127.0.0.1:8000/docs |
| Health Check | http://127.0.0.1:8000/health |

### Option 2: Docker Compose

Docker Compose runs the API, Celery worker, PostgreSQL, and Redis services.

Configure `.env.docker` locally with the required `POSTGRES_PASSWORD` and `REDIS_PASSWORD` values. Keep this file private and do not commit it.

Build the API and worker images:

```powershell
docker compose --env-file .env.docker -f compose.yaml build api worker
```

Start services:

```powershell
docker compose --env-file .env.docker -f compose.yaml up -d
```

Check service status:

```powershell
docker compose --env-file .env.docker -f compose.yaml ps
```

View API logs:

```powershell
docker compose --env-file .env.docker -f compose.yaml logs -f api
```

View worker logs:

```powershell
docker compose --env-file .env.docker -f compose.yaml logs -f worker
```

Stop services:

```powershell
docker compose --env-file .env.docker -f compose.yaml down
```

Development Docker endpoints:

| Service | Address |
|---|---|
| API | http://127.0.0.1:8001 |
| Swagger UI | http://127.0.0.1:8001/docs |
| Health Check | http://127.0.0.1:8001/health |
| PostgreSQL | localhost:5434 |
| Redis | Internal Docker network |

Redis is used internally by the API and Celery worker.

## API Endpoints

Base path:

```text
/api/v1/reviews
```

### 1. Synchronous GitHub PR Review

**POST** `/api/v1/reviews/github`

Example request:

```json
{
  "owner": "username",
  "repo": "repository-name",
  "pull_number": 1
}
```

Fetches the pull request, performs code analysis, and returns structured review results.

### 2. Submit a Background Review

**POST** `/api/v1/reviews/github/tasks`

Submits a review request to Celery for asynchronous processing.

Example request:

```json
{
  "owner": "username",
  "repo": "repository-name",
  "pull_number": 1
}
```

Returns a task ID that can be used to monitor processing.

### 3. Check Background Review Status

**GET** `/api/v1/reviews/tasks/{task_id}`

Returns the background task status, result, or error information.

Possible states:

- `PENDING`
- `STARTED`
- `SUCCESS`
- `FAILURE`

### 4. Approve or Reject a Finding

**PATCH** `/api/v1/reviews/findings/{finding_id}/approval`

Example request:

```json
{
  "approval_status": "approved"
}
```

Allowed values:

- `approved`
- `rejected`

### 5. Publish Approved Findings

**POST** `/api/v1/reviews/{review_id}/publish`

Publishes eligible, human-approved findings as GitHub pull request review comments.

### 6. Retrieve Review History

**GET** `/api/v1/reviews`

Optional query parameters:

| Parameter | Default | Description |
|---|---:|---|
| page | 1 | Page number |
| page_size | 10 | Number of records per page; maximum 100 |

Example:

```text
/api/v1/reviews?page=1&page_size=10
```

### 7. Retrieve Review Details

**GET** `/api/v1/reviews/{review_id}`

Returns saved review metadata and associated findings, including approval and publication status.

## Finding Structure

Each finding contains structured information:

| Field | Description |
|---|---|
| title | Short description of the issue |
| category | BUG, SECURITY, PERFORMANCE, or CODE_QUALITY |
| source | Primary analysis source |
| sources | All tools that identified the finding |
| severity | CRITICAL, HIGH, MEDIUM, or LOW |
| confidence | Confidence score between 0 and 1 |
| file_path | Affected source file |
| line_start | Starting line |
| line_end | Ending line |
| description | Explanation of the issue |
| evidence | Relevant code evidence |
| recommendation | Suggested remediation |
| is_actionable | Whether the finding is actionable |

The aggregator combines matching findings while preserving source attribution, severity, and confidence information.

## Gemini Reliability

The Gemini client implements bounded retries for temporary API failures.

- Retryable errors include HTTP 429, 500, 502, 503, and 504.
- The primary model is retried up to three times.
- If retryable failures persist, the configured escalation model is attempted.
- Non-retryable errors, such as authentication failures, are not automatically escalated.
- If AI analysis remains unavailable, static analysis can continue and return partial review results.

Primary and escalation model IDs are configured through environment variables.

## Human Approval and Publishing Safety

Findings are stored with an approval state.

- New findings are pending by default.
- Users can approve or reject individual findings.
- Published findings cannot be approved or rejected again.
- Only eligible approved and unpublished findings can be submitted for publication.
- Review comment locations are validated against added lines in the PR diff.
- The publishing workflow checks the current PR head commit before publication.

This ensures that GitHub review publication remains under human control.

## Running Tests

Run the complete test suite:

```bash
python -m pytest -v
```

Run tests with coverage:

```bash
python -m pytest --cov=app --cov-report=term-missing
```

Run a specific test module:

```bash
python -m pytest tests/unit/test_publishing_service.py -v
```

## Code Quality

Run Ruff:

```bash
ruff check .
```

Check Python compilation:

```bash
python -m compileall app
```

## Continuous Integration

GitHub Actions runs automated checks on configured pushes and pull requests.

The CI workflow includes:

1. Python 3.12 setup.
2. Dependency installation.
3. PostgreSQL service setup for integration tests.
4. Ruff code-quality checks.
5. Automated pytest execution.

Workflow configuration:

```text
.github/workflows/ci.yml
```

## Security Considerations

- Store API keys and tokens in environment variables.
- Exclude `.env` and `.env.docker` from version control.
- Use Pydantic `SecretStr` for sensitive configuration.
- Validate repository and pull request inputs.
- Analyze the exact pull request commit.
- Protect repository extraction against unsafe paths.
- Validate review comment locations against added PR lines.
- Require human approval before publishing findings.
- Avoid automatically publishing unapproved findings.
- Run application containers with restricted privileges.

## Development Status

### Implemented

- [x] FastAPI application and configuration
- [x] GitHub API client
- [x] Pull request metadata and file retrieval
- [x] Pull request diff parsing and context building
- [x] Gemini-based bug analysis
- [x] Gemini retry and escalation logic
- [x] LangGraph review orchestration
- [x] Bandit static analysis
- [x] Semgrep static analysis
- [x] Finding aggregation and cross-tool deduplication
- [x] Finding confidence and false-positive filtering
- [x] PostgreSQL database integration
- [x] SQLAlchemy models and Alembic migrations
- [x] Review history and detail APIs
- [x] Human approval workflow
- [x] GitHub review publishing service
- [x] Redis integration
- [x] Celery background review processing
- [x] Docker and Docker Compose
- [x] Structured logging
- [x] GitHub Actions CI workflow
- [x] Unit and integration tests
- [x] Live GitHub PR review validation

### Planned / Future Improvements

- [ ] Dedicated end-to-end test suite
- [ ] Benchmark dataset and evaluation metrics
- [ ] LangSmith tracing and observability
- [ ] Production deployment and operational monitoring
- [ ] Additional analysis and evaluation scenarios

## License

This project is licensed under the MIT License. See the [LICENSE](LICENSE) file for details.
