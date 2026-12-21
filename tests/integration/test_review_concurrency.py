
import asyncio
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy import select

from app.database.models import Finding, Review
from app.repositories.review_repository import ReviewRepository
from app.services.publishing_service import PublishingService


def test_postgresql_row_lock_blocks_second_transaction(
    independent_session_factory,
):
    """Verify that a second transaction waits for a PostgreSQL row lock."""

    session_factory = independent_session_factory

    with session_factory() as setup_session:
        review = Review(
            repository="owner/concurrency-test",
            pull_number=201,
            pull_request_title="Concurrency Test PR",
            base_branch="main",
            head_branch="feature/concurrency",
            head_sha="b" * 40,
            findings_count=0,
            review_summary="Concurrency test review.",
        )

        setup_session.add(review)
        setup_session.commit()
        review_id = review.id

    session_a = session_factory()

    try:
        locked_review = session_a.scalars(
            select(Review)
            .where(Review.id == review_id)
            .with_for_update()
        ).one()

        assert locked_review.id == review_id

        second_transaction_started = Event()

        def acquire_lock_in_second_transaction():
            with session_factory() as session_b:
                second_transaction_started.set()

                result = session_b.scalars(
                    select(Review)
                    .where(Review.id == review_id)
                    .with_for_update()
                ).one()

                return result.id

        with ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(
                acquire_lock_in_second_transaction
            )

            assert second_transaction_started.wait(timeout=5)

            # Transaction B should remain blocked while A holds the lock.
            assert not future.done()

            session_a.commit()

            # Transaction B should now acquire the lock.
            assert future.result(timeout=5) == review_id

    finally:
        session_a.close()


@pytest.mark.asyncio
async def test_approval_change_waits_for_publication_and_is_rejected(
    independent_session_factory,
):
    """Verify approval cannot change while publication holds the review lock."""

    session_factory = independent_session_factory
    repository = ReviewRepository()

    # Create an approved finding for the publication test.
    with session_factory() as setup_session:
        review = Review(
            repository="owner/concurrency-test",
            pull_number=202,
            pull_request_title="Approval Publication Race",
            base_branch="main",
            head_branch="feature/concurrency",
            head_sha="a" * 40,
            findings_count=1,
            review_summary="Concurrency publication test.",
        )

        setup_session.add(review)
        setup_session.flush()

        finding = Finding(
            review_id=review.id,
            title="Potential SQL injection",
            category="security",
            source="gemini",
            sources='["gemini"]',
            severity="high",
            confidence=0.95,
            file_path="app/database.py",
            line_start=10,
            line_end=12,
            description="Potential unsafe SQL construction.",
            evidence="User input may enter a SQL query.",
            recommendation="Use parameterized queries.",
            is_actionable=True,
            approval_status="approved",
            published=False,
        )

        setup_session.add(finding)
        setup_session.commit()

        review_id = review.id
        finding_id = finding.id

    # Pause the mocked GitHub publication request while the database
    # transaction continues holding the parent review lock.
    github_call_started = asyncio.Event()
    release_github_call = asyncio.Event()

    github = MagicMock()

    github.get_pull_request = AsyncMock(
        return_value={"head": {"sha": "a" * 40}}
    )

    github.list_pull_request_files = AsyncMock(
        return_value=[
            {
                "filename": "app/database.py",
                "status": "modified",
                "additions": 3,
                "deletions": 0,
                "patch": (
                    "@@ -8,0 +9,3 @@\n"
                    "+line 9\n"
                    "+line 10\n"
                    "+line 11"
                ),
            }
        ]
    )

    async def pause_github_publication(**kwargs):
        github_call_started.set()
        await release_github_call.wait()
        return {"id": 12345}

    github.create_pull_request_review = AsyncMock(
        side_effect=pause_github_publication
    )

    github_context = MagicMock()
    github_context.__aenter__ = AsyncMock(return_value=github)
    github_context.__aexit__ = AsyncMock(return_value=None)

    publishing_service = PublishingService(repository=repository)

    approval_started = Event()

    def change_approval():
        with session_factory() as approval_session:
            approval_started.set()

            return repository.update_finding_approval(
                db=approval_session,
                finding_id=finding_id,
                approval_status="rejected",
            )

    publishing_session = session_factory()

    with patch(
        "app.services.publishing_service.GitHubClient",
        return_value=github_context,
    ):
        try:
            with ThreadPoolExecutor(max_workers=1) as executor:
                # Start publication and wait until it reaches GitHub.
                publishing_task = asyncio.create_task(
                    publishing_service.publish(
                        db=publishing_session,
                        review_id=review_id,
                    )
                )

                await asyncio.wait_for(
                    github_call_started.wait(),
                    timeout=5,
                )

                # Start a second transaction attempting to change approval.
                approval_future = executor.submit(change_approval)

                assert await asyncio.to_thread(
                    approval_started.wait, 5
                )

                # It must wait because publication holds the review lock.
                await asyncio.sleep(0.3)
                assert not approval_future.done()

                # Allow the mocked GitHub request to succeed.
                release_github_call.set()

                publication_result = await asyncio.wait_for(
                    publishing_task,
                    timeout=10,
                )

                assert publication_result["published_count"] == 1
                assert publication_result["github_review_id"] == 12345

                # Approval update resumes but must now be rejected.
                with pytest.raises(
                    ValueError,
                    match="Published findings cannot have their approval changed.",
                ):
                    await asyncio.to_thread(
                        approval_future.result, 5
                    )

        finally:
            release_github_call.set()
            publishing_session.close()

    # Confirm the final persisted database state.
    with session_factory() as verification_session:
        saved_finding = verification_session.get(Finding, finding_id)

        assert saved_finding is not None
        assert saved_finding.approval_status == "approved"
        assert saved_finding.published is True
        assert saved_finding.github_review_id == 12345

    github.create_pull_request_review.assert_awaited_once()
