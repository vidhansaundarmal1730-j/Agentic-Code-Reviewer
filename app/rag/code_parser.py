from dataclasses import dataclass

import tree_sitter_python
from tree_sitter import Language, Parser


@dataclass(frozen=True)
class CodeSymbol:
    """Represents a function or class extracted from source code."""

    name: str
    kind: str
    qualified_name: str
    start_line: int
    end_line: int
    source_code: str


class PythonCodeParser:
    """Extract Python classes and functions using Tree-sitter."""

    def __init__(self) -> None:
        language = Language(tree_sitter_python.language())
        self.parser = Parser(language)

    def parse(self, source_code: str) -> list[CodeSymbol]:
        """Parse Python source and return its classes and functions."""

        if not isinstance(source_code, str):
            raise TypeError("source_code must be a string")

        if not source_code.strip():
            return []

        source_bytes = source_code.encode("utf-8")
        tree = self.parser.parse(source_bytes)

        symbols: list[CodeSymbol] = []

        def visit(node, scope: tuple[str, ...] = ()) -> None:
            current_scope = scope

            if node.type == "decorated_definition":
                definition = next(
                    (
                        child
                        for child in node.children
                        if child.type in {
                            "class_definition",
                            "function_definition",
                        }
                    ),
                    None,
                )

                if definition is not None:
                    visit_definition(definition, scope, node)

                return

            if node.type in {"class_definition", "function_definition"}:
                visit_definition(node, scope, node)
                return

            for child in node.children:
                visit(child, current_scope)

        def visit_definition(node, scope, wrapper) -> None:
            name_node = node.child_by_field_name("name")

            if name_node is None:
                return

            name = source_bytes[
                name_node.start_byte:name_node.end_byte
            ].decode("utf-8")

            kind = (
                "class"
                if node.type == "class_definition"
                else "function"
            )

            qualified_name = ".".join((*scope, name))

            symbols.append(
                CodeSymbol(
                    name=name,
                    kind=kind,
                    qualified_name=qualified_name,
                    start_line=wrapper.start_point.row + 1,
                    end_line=wrapper.end_point.row + 1,
                    source_code=source_bytes[
                        wrapper.start_byte:wrapper.end_byte
                    ].decode("utf-8"),
                )
            )

            current_scope = (*scope, name)

            for child in node.children:
                if child.type in {
                    "class_definition",
                    "function_definition",
                    "decorated_definition",
                }:
                    visit(child, current_scope)
                else:
                    for nested in child.children:
                        visit(nested, current_scope)

        visit(tree.root_node)

        return symbols
