"""Keep the scripts loadable on Python 3.9, the version that macOS ships as python3."""
import ast
import io
import tokenize
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
START, END = getattr(tokenize, "FSTRING_START", None), getattr(tokenize, "FSTRING_END", None)


def old_syntax_faults(source: str) -> list[int]:
    """Lines whose f-string expressions only Python 3.12 or newer can read."""
    ast.parse(source, feature_version=(3, 9))
    if START is None:  # This Python already refused such a line above.
        return []
    faults, quotes = [], []
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type == START:
            quote = token.string.lstrip("rRfFbBuU")
            if quotes and quote[0] == quotes[-1][0]:
                faults.append(token.start[0])
            quotes.append(quote)
        elif token.type == END:
            quotes.pop()
        elif quotes and token.type != tokenize.FSTRING_MIDDLE:
            same = token.type == tokenize.STRING and token.string.lstrip("rRfFbBuU").startswith(quotes[-1])
            if "\\" in token.string or same or token.type == tokenize.COMMENT:
                faults.append(token.start[0])
    return faults


class TestOlderPython(unittest.TestCase):
    def test_scripts_load_on_python_3_9(self):
        for path in sorted([*(ROOT / "scripts").glob("*.py"), *(ROOT / "maintenance").glob("*.py")]):
            with self.subTest(path=path.name):
                self.assertEqual(old_syntax_faults(path.read_text(encoding="utf-8")), [])

    @unittest.skipIf(START is None, "this Python refuses such lines itself")
    def test_the_check_finds_new_syntax_and_allows_old(self):
        self.assertEqual(old_syntax_faults("x = f\"{re.findall(r'\\w', y)}\"\n"), [1])
        self.assertEqual(old_syntax_faults('x = f"{d["key"]}"\n'), [1])
        self.assertEqual(old_syntax_faults("x = f\"{d['key']}\\n {a:>{b}}\"\ny = f'''{d['k']}'''\n"), [])


if __name__ == "__main__":
    unittest.main()
