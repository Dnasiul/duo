"""Duo's runtime uses only the Python standard library."""
from __future__ import annotations

import ast
from pathlib import Path
import sys
import tomllib
import unittest

ROOT = Path(__file__).resolve().parents[1]


class StandardLibraryOnlyTests(unittest.TestCase):
    def test_package_declares_no_runtime_dependencies(self):
        project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
        self.assertEqual(project.get("dependencies", []), [])
        self.assertNotIn("optional-dependencies", project)

    def test_package_imports_only_the_standard_library(self):
        allowed = set(sys.stdlib_module_names) | {"duo"}
        sources = sorted((ROOT / "src" / "duo").rglob("*.py"))
        self.assertTrue(sources)
        for source in sources:
            for node in ast.walk(ast.parse(source.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Import):
                    names = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                    names = [node.module]
                else:
                    continue
                for name in names:
                    with self.subTest(source=source.name, module=name):
                        self.assertIn(name.split(".")[0], allowed)


if __name__ == "__main__":
    unittest.main()
