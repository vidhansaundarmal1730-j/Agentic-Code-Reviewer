from dataclasses import dataclass

from app.rag.code_parser import CodeSymbol


@dataclass(frozen=True)
class CodeChunk:
    """A retrieval-ready section of source code."""

    symbol_name: str
    symbol_type: str
    qualified_name: str
    chunk_index: int
    start_line: int
    end_line: int
    content: str


class CodeChunker:
    """Split parsed code symbols into manageable retrieval chunks."""

    def __init__(
        self,
        max_chars: int = 2000,
        overlap_lines: int = 2,
    ) -> None:
        if max_chars <= 0:
            raise ValueError("max_chars must be greater than zero")

        if overlap_lines < 0:
            raise ValueError("overlap_lines cannot be negative")

        self.max_chars = max_chars
        self.overlap_lines = overlap_lines

    def chunk(self, symbols: list[CodeSymbol]) -> list[CodeChunk]:
        """Convert code symbols into retrieval-ready chunks."""

        chunks: list[CodeChunk] = []

        for symbol in symbols:
            lines = symbol.source_code.splitlines()

            if not lines:
                continue

            current_lines: list[str] = []
            current_start = 0
            chunk_index = 0

            for line_index, line in enumerate(lines):
                candidate = current_lines + [line]
                candidate_length = len("\n".join(candidate))

                if current_lines and candidate_length > self.max_chars:
                    chunks.append(
                        self._create_chunk(
                            symbol=symbol,
                            lines=current_lines,
                            chunk_index=chunk_index,
                            start_line=symbol.start_line + current_start,
                        )
                    )

                    chunk_index += 1

                    overlap = min(self.overlap_lines, len(current_lines))
                    current_start += len(current_lines) - overlap
                    current_lines = current_lines[-overlap:] if overlap else []

                current_lines.append(line)

                # A single oversized line is retained rather than discarded.
                if len(line) > self.max_chars and len(current_lines) == 1:
                    chunks.append(
                        self._create_chunk(
                            symbol=symbol,
                            lines=current_lines,
                            chunk_index=chunk_index,
                            start_line=symbol.start_line + current_start,
                        )
                    )

                    chunk_index += 1
                    current_start = line_index + 1
                    current_lines = []

            if current_lines:
                chunks.append(
                    self._create_chunk(
                        symbol=symbol,
                        lines=current_lines,
                        chunk_index=chunk_index,
                        start_line=symbol.start_line + current_start,
                    )
                )

        return chunks

    @staticmethod
    def _create_chunk(
        symbol: CodeSymbol,
        lines: list[str],
        chunk_index: int,
        start_line: int,
    ) -> CodeChunk:
        """Create a chunk with its source metadata."""

        return CodeChunk(
            symbol_name=symbol.name,
            symbol_type=symbol.kind,
            qualified_name=symbol.qualified_name,
            chunk_index=chunk_index,
            start_line=start_line,
            end_line=start_line + len(lines) - 1,
            content="\n".join(lines),
        )
