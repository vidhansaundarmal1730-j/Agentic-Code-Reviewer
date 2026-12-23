from app.rag.code_chunker import CodeChunker
from app.rag.code_parser import PythonCodeParser


def test_extracts_classes_and_functions():
    source = """
class UserService:
    def get_user(self):
        return "user"

def calculate_total(price, quantity):
    return price * quantity
"""

    parser = PythonCodeParser()
    symbols = parser.parse(source)

    assert len(symbols) == 3
    assert symbols[0].name == "UserService"
    assert symbols[0].kind == "class"
    assert symbols[1].qualified_name == "UserService.get_user"
    assert symbols[2].name == "calculate_total"


def test_extracts_nested_functions():
    source = """
def outer():
    def inner():
        return True
    return inner()
"""

    symbols = PythonCodeParser().parse(source)

    assert len(symbols) == 2
    assert symbols[1].qualified_name == "outer.inner"


def test_empty_source_returns_empty_list():
    assert PythonCodeParser().parse("") == []


def test_preserves_source_code():
    source = "def hello():\n    return 'hello'\n"

    symbols = PythonCodeParser().parse(source)

    assert symbols[0].source_code == "def hello():\n    return 'hello'"

def test_extracts_decorated_function():
    source = """
class UserService:
    @staticmethod
    def validate(user_id):
        return user_id > 0
"""

    symbols = PythonCodeParser().parse(source)

    method = symbols[1]

    assert method.qualified_name == "UserService.validate"
    assert "@staticmethod" in method.source_code
    assert "def validate" in method.source_code


def test_extracts_async_function():
    source = """
async def fetch_user():
    return {"id": 1}
"""

    symbols = PythonCodeParser().parse(source)

    assert len(symbols) == 1
    assert symbols[0].name == "fetch_user"
    assert symbols[0].kind == "function"
    assert "async def fetch_user" in symbols[0].source_code



def test_small_function_creates_one_chunk():
    symbols = PythonCodeParser().parse(
        "def hello():\n    return 'hello'\n"
    )

    chunks = CodeChunker().chunk(symbols)

    assert len(chunks) == 1
    assert chunks[0].qualified_name == "hello"


def test_large_function_splits_into_multiple_chunks():
    source = """
def calculate():
    price = 100
    tax = 18
    discount = 10
    total = price + tax - discount
    return total
"""

    symbols = PythonCodeParser().parse(source)
    chunks = CodeChunker(max_chars=45, overlap_lines=1).chunk(symbols)

    assert len(chunks) > 1


def test_chunks_preserve_overlap():
    source = """
def calculate():
    price = 100
    tax = 18
    discount = 10
    return price + tax - discount
"""

    symbols = PythonCodeParser().parse(source)
    chunks = CodeChunker(max_chars=45, overlap_lines=1).chunk(symbols)

    assert chunks[0].end_line == chunks[1].start_line


def test_chunk_preserves_original_line_numbers():
    source = "\n\ndef hello():\n    return 'hello'\n"

    symbols = PythonCodeParser().parse(source)
    chunks = CodeChunker().chunk(symbols)

    assert chunks[0].start_line == 3
    assert chunks[0].end_line == 4
