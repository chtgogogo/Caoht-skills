"""Release checks that compare independent parts of the public tree."""
import importlib.util
from pathlib import Path
import re
import unittest
from urllib.parse import unquote


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("published_library", ROOT / "library_check.py")
if SPEC is None or SPEC.loader is None:
    raise ImportError("Missing library_check.py")
lib = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(lib)


def read(path):
    return path.read_text(encoding="utf-8-sig")


class PublicTree(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows, errors = lib.readme_rows(read(ROOT / "README.md"))
        if errors or not cls.rows:
            raise ValueError(errors or "Empty catalog")

    def test_frontmatter_and_public_changelog(self):
        """A name and version must survive an independent installation."""
        for row in self.rows:
            folder = ROOT / row["dir"]
            with self.subTest(package=folder.name):
                front = lib.FM_RE.match(read(folder / "SKILL.md"))
                self.assertIsNotNone(front)
                data, errors = lib.parse_frontmatter(front[1], False)
                self.assertEqual(errors, [])
                self.assertEqual(data["name"], folder.name)
                self.assertRegex(data["name"], lib.NAME_RE)
                self.assertTrue(0 < len(data["description"].strip()) <= 1024)
                self.assertLessEqual(len(data["name"]), 64)
                self.assertTrue(all(isinstance(x, str) for x in data["metadata"].values()))
                version = data["metadata"]["version"]
                self.assertEqual(row["ver"], version)
                note = read(folder / "CHANGELOG.md")
                latest = re.search(r"^##\s+([^（(\s]+)", note, re.M)
                self.assertIsNotNone(latest)
                self.assertEqual(latest[1], version)

    def test_guides_follow_catalog_order_and_point_to_own_package(self):
        self.assertEqual(len({r["doc"] for r in self.rows}), len(self.rows))
        for index, row in enumerate(self.rows):
            with self.subTest(package=row["dir"]):
                guide = ROOT / row["doc"]
                text = read(guide)
                self.assertIn(f"（{row['dir']} · {row['ver']}）", text.splitlines()[0])
                links = [unquote(link) for link in lib.md_links(text)]
                self.assertGreaterEqual(links.count("../README.md#skills-index"), 2)
                self.assertIn(f"../{row['dir']}/SKILL.md", links)
                following = self.rows[(index + 1) % len(self.rows)]
                self.assertEqual(links[-1], Path(following["doc"]).name)

    def test_public_navigation_uses_exact_case(self):
        """A Windows checkout can conceal a link that breaks on a GitHub tree."""
        pages = [ROOT / f for f in ("README.md", "ARCHITECTURE.md", "AGENTS.md",
                                    "CHANGELOG.md", "CONTRIBUTING.md")]
        pages += [ROOT / row["doc"] for row in self.rows]
        pages += [ROOT / row["dir"] / "SKILL.md" for row in self.rows]
        for page in pages:
            for raw in lib.md_links(read(page)):
                if raw.startswith(("#", "https://", "http://", "mailto:")):
                    continue
                path = unquote(raw.split("#", 1)[0])
                with self.subTest(page=page.name, target=path):
                    cursor = page.parent
                    for part in Path(path).parts:
                        if part == "..":
                            cursor = cursor.parent
                            self.assertTrue(cursor.is_relative_to(ROOT))
                        else:
                            self.assertIn(part, {p.name for p in cursor.iterdir()})
                            cursor = cursor / part
                        self.assertTrue(cursor.resolve().is_relative_to(ROOT))

    def test_required_fixture_is_included(self):
        log = ROOT / "llmwiki-knowledge-base-intake/templates/最小可运行库/6-outputs/usage.log"
        self.assertTrue(log.is_file())
        self.assertTrue(any(line.strip() and not line.startswith("#") for line in read(log).splitlines()))


if __name__ == "__main__":
    unittest.main()
