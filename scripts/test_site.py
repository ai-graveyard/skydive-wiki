"""Offline checks for the bilingual release, independent of any existing dist/."""
import contextlib
import io
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urljoin

from scripts import build


class SiteTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.out = Path(tmp.name) / "dist"
        with patch.object(build, "OUT", cls.out), contextlib.redirect_stdout(io.StringIO()):
            build.main()
        cls.pages = {build.clean_path(src): (cls.out / dest).read_text(encoding="utf-8")
                     for src, dest in build.PAGES.items()}

    def test_guide_steps_include_nested_plan_list(self):
        for lang in ("en", "zh"):
            page = self.pages[f"/{lang}/cases/missing-from-sidebar"]
            blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)
            steps = next(obj["step"] for obj in map(json.loads, blocks) if obj["@type"] == "HowTo")
            self.assertEqual(len(steps), 5)
            for term in ("Pro", "Business", "Premium", "Standard"):
                self.assertIn(term, steps[1]["text"])
            self.assertNotIn(steps[2]["name"], steps[1]["text"])

    def test_translation_links_and_fragment_targets(self):
        for src, versions in build.VERSIONS.items():
            page = self.pages[build.clean_path(src)]
            other = "en" if build.page_lang(src) == "zh-CN" else "zh-CN"
            target = build.clean_path(versions[other])
            link = f'href="{target}" hreflang="{other}" lang="{other}"'
            self.assertIn(link, page.partition("</header>")[0])
            self.assertIn(link, page.partition("<footer")[2])
            main = page.partition("<main")[2].partition("</main>")[0]
            for anchor in re.findall(r'\bid="([^"]+)"', main):
                self.assertIn(f'id="{anchor}"', self.pages[target], (src, anchor))

    def test_search_indexes_and_destinations(self):
        for home, slug in (("/", "en"), ("/zh/", "zh")):
            html = self.pages[home]
            inline = re.search(r'id="search-index">(.*?)</script>', html, re.S)
            items = json.loads(inline[1])
            for item in items:
                if item["url"]:
                    item["url"] = urljoin(home, item["url"])
            path = re.search(r'name="search-index" content="/([^"]+)"', html)[1]
            self.assertTrue(path.startswith(f"assets/search-{slug}."))
            self.assertNotIn(Path(path).name, build.RETAINED_ASSETS)
            self.assertEqual(items, json.loads((self.out / path).read_bytes()))
            for index in (self.out / "assets").glob(f"search-{slug}.*.json"):
                for row in json.loads(index.read_bytes()):
                    if not row["url"]:
                        continue
                    route, _, fragment = row["url"].partition("#")
                    self.assertIn(route, self.pages)
                    if fragment:
                        self.assertIn(f'id="{fragment}"', self.pages[route])

    def test_missing_or_empty_index_fails(self):
        for html in ('', '<script type="application/json" id="search-index">[]</script>'):
            with self.assertRaisesRegex(SystemExit, "search index"):
                build.build_search_index_json(build.EN_HOME, html)

    def test_official_artwork_is_linked_only(self):
        self.assertFalse((self.out / "assets/official").exists())
        self.assertNotIn("/assets/official/", (self.out / "_headers").read_text(encoding="utf-8"))
        for page in self.pages.values():
            self.assertNotIn('/assets/official/', page)
            self.assertNotIn('viewBox="107 108 809 809"', page)
        for home in ("/", "/zh/"):
            self.assertIn('href="https://learn.chatgpt.com/docs/features/skydive"', self.pages[home])
            self.assertIn('href="https://openai.com/index/meet-skydive/"', self.pages[home])
            for mode in ("day", "night"):
                self.assertRegex(self.pages[home], rf'src="/assets/{mode}\.[0-9a-f]{{8}}\.svg"')
