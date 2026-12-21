import re
from dataclasses import dataclass
from typing import Literal


@dataclass
class DiffLine:
    line_type: Literal["added", "removed", "context"]
    content: str
    old_line_number: int | None
    new_line_number: int | None


def parse_diff(patch: str) -> list[DiffLine]:
    """Parse a unified diff patch into structured lines."""

    parsed_lines: list[DiffLine] = []

    old_line = 0
    new_line = 0

    hunk_pattern = re.compile(
        r"@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@"
    )

    for line in patch.splitlines():

        hunk = hunk_pattern.match(line)

        if hunk:
            old_line = int(hunk.group(1))
            new_line = int(hunk.group(2))
            continue

        if line.startswith(("---", "+++", "diff ", "index ")):
            continue

        if line.startswith("+"):
            parsed_lines.append(
                DiffLine(
                    line_type="added",
                    content=line[1:],
                    old_line_number=None,
                    new_line_number=new_line,
                )
            )
            new_line += 1

        elif line.startswith("-"):
            parsed_lines.append(
                DiffLine(
                    line_type="removed",
                    content=line[1:],
                    old_line_number=old_line,
                    new_line_number=None,
                )
            )
            old_line += 1

        elif line.startswith(" "):
            parsed_lines.append(
                DiffLine(
                    line_type="context",
                    content=line[1:],
                    old_line_number=old_line,
                    new_line_number=new_line,
                )
            )
            old_line += 1
            new_line += 1

    return parsed_lines