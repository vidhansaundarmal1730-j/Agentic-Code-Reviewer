from app.analysis.diff_parser import parse_diff


def test_parse_added_lines():
    patch = """@@ -1,2 +1,3 @@
 existing_line
+new_line
 another_line"""

    result = parse_diff(patch)

    added_lines = [line for line in result if line.line_type == "added"]

    assert len(added_lines) == 1
    assert added_lines[0].content == "new_line"
    assert added_lines[0].new_line_number == 2
    assert added_lines[0].old_line_number is None


def test_parse_removed_lines():
    patch = """@@ -1,3 +1,2 @@
 existing_line
-removed_line
 another_line"""

    result = parse_diff(patch)

    removed_lines = [
        line for line in result if line.line_type == "removed"
    ]

    assert len(removed_lines) == 1
    assert removed_lines[0].content == "removed_line"
    assert removed_lines[0].old_line_number == 2
    assert removed_lines[0].new_line_number is None


def test_parse_context_lines():
    patch = """@@ -5,2 +5,2 @@
 first_line
 second_line"""

    result = parse_diff(patch)

    assert len(result) == 2
    assert result[0].line_type == "context"
    assert result[0].old_line_number == 5
    assert result[0].new_line_number == 5
    assert result[1].old_line_number == 6
    assert result[1].new_line_number == 6


def test_parse_mixed_diff():
    patch = """@@ -10,3 +10,3 @@
 before
-old_value
+new_value
 after"""

    result = parse_diff(patch)

    assert len(result) == 4
    assert result[1].line_type == "removed"
    assert result[1].content == "old_value"
    assert result[2].line_type == "added"
    assert result[2].content == "new_value"
    assert result[2].new_line_number == 11