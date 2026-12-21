
import json

import pytest

from app.agents.bug_reviewer import BugReviewer, BugReviewerError


class FakeGeminiClient:
    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.last_prompt = None

    async def generate(self, prompt):
        self.last_prompt = prompt

        if self.error:
            raise self.error

        return self.response


@pytest.fixture
def valid_response():
    return json.dumps(
        {
            "findings": [
                {
                    "title": "Missing null validation",
                    "category": "bug",
                    "severity": "medium",
                    "confidence": 0.92,
                    "file_path": "app/example.py",
                    "line_start": 10,
                    "line_end": 12,
                    "description": (
                        "A null value may cause an attribute error."
                    ),
                    "evidence": (
                        "The object is accessed without a null check."
                    ),
                    "recommendation": (
                        "Validate the object before accessing it."
                    ),
                    "is_actionable": True,
                }
            ],
            "summary": "One potential bug was identified.",
        }
    )


@pytest.fixture
def sample_context():
    return {
        "pull_request": {
            "number": 1,
            "title": "Test PR",
        },
        "files": [
            {
                "filename": "app/example.py",
                "added_lines": [
                    {"line_number": 10, "content": "value = obj.name"},
                    {"line_number": 12, "content": "print(value)"},
                ],
            }
        ],
        "total_files": 1,
    }


@pytest.mark.asyncio
async def test_review_returns_valid_findings(
    valid_response,
    sample_context,
):
    client = FakeGeminiClient(response=valid_response)
    reviewer = BugReviewer(gemini_client=client)

    result = await reviewer.review(sample_context)

    assert len(result.findings) == 1
    assert result.findings[0].title == "Missing null validation"
    assert result.summary == "One potential bug was identified."
    assert "Test PR" in client.last_prompt


@pytest.mark.asyncio
async def test_review_handles_empty_findings(sample_context):
    response = json.dumps(
        {
            "findings": [],
            "summary": "No bugs identified.",
        }
    )

    reviewer = BugReviewer(
        gemini_client=FakeGeminiClient(response=response)
    )

    result = await reviewer.review(sample_context)

    assert result.findings == []
    assert result.summary == "No bugs identified."


@pytest.mark.asyncio
async def test_review_rejects_invalid_json(sample_context):
    reviewer = BugReviewer(
        gemini_client=FakeGeminiClient(response="not valid json")
    )

    with pytest.raises(BugReviewerError):
        await reviewer.review(sample_context)


@pytest.mark.asyncio
async def test_review_handles_gemini_failure(sample_context):
    reviewer = BugReviewer(
        gemini_client=FakeGeminiClient(
            error=RuntimeError("API unavailable")
        )
    )

    with pytest.raises(BugReviewerError):
        await reviewer.review(sample_context)


@pytest.mark.asyncio
async def test_review_rejects_unknown_file(
    valid_response,
    sample_context,
):
    response = json.loads(valid_response)
    response["findings"][0]["file_path"] = "app/unknown.py"

    reviewer = BugReviewer(
        gemini_client=FakeGeminiClient(
            response=json.dumps(response)
        )
    )

    with pytest.raises(BugReviewerError, match="unknown file"):
        await reviewer.review(sample_context)


@pytest.mark.asyncio
async def test_review_rejects_unchanged_line(
    valid_response,
    sample_context,
):
    response = json.loads(valid_response)
    response["findings"][0]["line_start"] = 20
    response["findings"][0]["line_end"] = 22

    reviewer = BugReviewer(
        gemini_client=FakeGeminiClient(
            response=json.dumps(response)
        )
    )

    with pytest.raises(BugReviewerError, match="added line"):
        await reviewer.review(sample_context)
