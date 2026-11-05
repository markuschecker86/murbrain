"""The README and the examples must show what the code really prints."""
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAIR = re.compile(r"```python\n(.*?)```\n\nOutput:\n\n```text\n(.*?)```", re.S)


def run(code, cwd):
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                            encoding="utf-8", env=env, cwd=cwd, timeout=120)
    if result.returncode != 0:
        raise AssertionError(result.stderr)
    return result.stdout.strip()


class TestReadme(unittest.TestCase):
    def test_every_python_block_prints_the_documented_output(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        pairs = PAIR.findall(readme)
        self.assertEqual(len(pairs), readme.count("```python"), "Python block without an Output block")
        self.assertGreater(len(pairs), 0)
        for code, expected in pairs:
            self.assertEqual(run(code, ROOT), expected.strip())

    def test_quickstart_example_matches_its_output_comment(self):
        source = (ROOT / "examples" / "quickstart.py").read_text(encoding="utf-8")
        comment = source.split("# Output:\n", 1)[1]
        expected = "\n".join(line[2:] for line in comment.splitlines())
        self.assertEqual(run(source, ROOT), expected.strip())


if __name__ == "__main__":
    unittest.main()
