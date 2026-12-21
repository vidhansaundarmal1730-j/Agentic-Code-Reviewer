from app.analysis.context_builder import (
    build_file_context,
    build_pr_context,
)


def test_build_file_context():
    file_data = {
        "filename": "app/example.py",
        "status": "modified",
        "additions": 2,
        "deletions": 1,
        "patch": """@@ -1,2 +1,3 @@
 existing_line
-removed_line
+added_line
""",
    }

    result = build_file_context(file_data)

    assert result["filename"] == "app/example.py"
    assert result["status"] == "modified"
    assert result["additions"] == 2
    assert result["deletions"] == 1
    assert result["added_lines"] == [
        {"line_number": 2, "content": "added_line"}
    ]
    assert result["removed_lines"] == [
        {"line_number": 2, "content": "removed_line"}
    ]


def test_build_pr_context():
    pr_data = {
        "number": 1,
        "title": "Test PR",
        "body": "Testing context builder",
        "state": "open",
        "base": {"ref": "main"},
        "head": {"ref": "feature"},
    }

    files = [
        {
            "filename": "app/example.py",
            "status": "modified",
            "additions": 1,
            "deletions": 0,
            "patch": "@@ -1,1 +1,2 @@\n existing\n+new_line",
        }
    ]

    result = build_pr_context(pr_data, files)

    assert result["pull_request"]["number"] == 1
    assert result["pull_request"]["title"] == "Test PR"
    assert result["pull_request"]["description"] == (
        "Testing context builder"
    )
    assert result["pull_request"]["base_branch"] == "main"
    assert result["pull_request"]["head_branch"] == "feature"
    assert result["total_files"] == 1
    assert len(result["files"]) == 1


def test_build_pr_context_empty_description():
    pr_data = {
        "number": 2,
        "title": "Empty description PR",
        "body": None,
        "state": "open",
        "base": {"ref": "main"},
        "head": {"ref": "feature"},
    }

    result = build_pr_context(pr_data, [])

    assert result["pull_request"]["description"] == ""
    assert result["total_files"] == 0
    assert result["files"] == []


def test_build_pr_context_multiple_files():
    pr_data = {
        "number": 3,
        "title": "Multiple files PR",
        "body": "Two files changed",
        "state": "open",
        "base": {"ref": "main"},
        "head": {"ref": "feature"},
    }

    files = [
        {
            "filename": "app/one.py",
            "status": "modified",
            "additions": 1,
            "deletions": 0,
            "patch": "@@ -1 +1,2 @@\n old\n+new",
        },
        {
            "filename": "app/two.py",
            "status": "added",
            "additions": 2,
            "deletions": 0,
            "patch": "@@ -0,0 +1,2 @@\n+first\n+second",
        },
    ]

    result = build_pr_context(pr_data, files)

    assert result["total_files"] == 2
    assert result["files"][0]["filename"] == "app/one.py"
    assert result["files"][1]["filename"] == "app/two.py"