from typing import Any

from app.analysis.diff_parser import DiffLine, parse_diff


def build_file_context(file_data: dict[str, Any]) -> dict[str, Any]:
    """Build structured review context for one changed file."""

    patch = file_data.get("patch", "")
    parsed_lines: list[DiffLine] = parse_diff(patch)

    added_lines = [
        {
            "line_number": line.new_line_number,
            "content": line.content,
        }
        for line in parsed_lines
        if line.line_type == "added"
    ]

    removed_lines = [
        {
            "line_number": line.old_line_number,
            "content": line.content,
        }
        for line in parsed_lines
        if line.line_type == "removed"
    ]

    return {
        "filename": file_data["filename"],
        "status": file_data["status"],
        "additions": file_data["additions"],
        "deletions": file_data["deletions"],
        "added_lines": added_lines,
        "removed_lines": removed_lines,
    }


def build_pr_context(
    pr_data: dict[str, Any],
    files: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build structured context for an entire pull request."""

    return {
        "pull_request": {
            "number": pr_data["number"],
            "title": pr_data["title"],
            "description": pr_data.get("body") or "",
            "state": pr_data["state"],
            "base_branch": pr_data["base"]["ref"],
            "head_branch": pr_data["head"]["ref"],
        },
        "files": [
            build_file_context(file_data)
            for file_data in files
        ],
        "total_files": len(files),
    }