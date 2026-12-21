from pathlib import PurePosixPath

from app.schemas.findings import CodeFinding


class FindingPolicy:
    """Apply configurable rules to code review findings."""

    def __init__(
        self,
        minimum_confidence: float = 0.50,
        ignore_bandit_asserts_in_tests: bool = True,
    ):
        if not 0.0 <= minimum_confidence <= 1.0:
            raise ValueError(
                "Minimum confidence must be between 0 and 1."
            )

        self.minimum_confidence = minimum_confidence
        self.ignore_bandit_asserts_in_tests = (
            ignore_bandit_asserts_in_tests
        )

    def should_keep(self, finding: CodeFinding) -> bool:
        """Determine whether a finding should be retained."""

        if finding.confidence < self.minimum_confidence:
            return False

        if self._is_test_assertion(finding):
            return False

        return True

    def filter_findings(
        self,
        findings: list[CodeFinding],
    ) -> list[CodeFinding]:
        """Return findings that pass the configured policy."""

        return [
            finding
            for finding in findings
            if self.should_keep(finding)
        ]

    def _is_test_assertion(self, finding: CodeFinding) -> bool:
        """Identify Bandit B101 findings in test files."""

        if not self.ignore_bandit_asserts_in_tests:
            return False

        is_bandit_assert = finding.title.strip().lower() == "assert_used"

        if not is_bandit_assert:
            return False

        path = PurePosixPath(
            finding.file_path.replace("\\", "/")
        )

        return (
            path.name.startswith("test_")
            or path.name.endswith("_test.py")
            or "tests" in path.parts
        )