import pathlib, warnings, unittest
class NoEscapeWarnings(unittest.TestCase):
    def test_scripts_compile_without_syntax_warnings(self):
        root = pathlib.Path(__file__).resolve().parents[1]
        for path in sorted(root.glob("*.py")):
            with self.subTest(path=path.name), warnings.catch_warnings():
                warnings.simplefilter("error")
                compile(path.read_text(encoding="utf-8"), str(path), "exec")
if __name__ == "__main__":
    unittest.main()
