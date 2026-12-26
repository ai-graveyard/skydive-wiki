"""Offline checks for the bilingual release, independent of any existing dist/."""
import contextlib
import io
import json
import re
import tempfile
import unittest
import xml.etree.ElementTree as ET
from html import unescape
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

    def test_sitemap_matches_canonical_translations_and_schema(self):
        ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9",
              "x": "http://www.w3.org/1999/xhtml"}
        entries = ET.parse(self.out / "sitemap.xml").findall("s:url", ns)
        urls = [entry.findtext("s:loc", namespaces=ns) for entry in entries]
        self.assertCountEqual(urls, [build.ORIGIN + path for path in self.pages])
        for entry, url in zip(entries, urls):
            with self.subTest(url=url):
                page = self.pages[url.removeprefix(build.ORIGIN)]
                head = page.partition("</head>")[0]
                self.assertEqual(re.findall(r'<link rel="canonical" href="([^"]+)"', head), [url])
                links = [(a.get("hreflang"), a.get("href")) for a in
                         entry.findall('x:link[@rel="alternate"]', ns)]
                self.assertCountEqual([lang for lang, _ in links], ["en", "zh-CN", "x-default"])
                self.assertCountEqual(links, re.findall(
                    r'<link rel="alternate" hreflang="([^"]+)" href="([^"]+)"', head))
                self.assertEqual(dict(links)["en"], dict(links)["x-default"])
                self.assertTrue(all(href in urls for _, href in links))
                blocks = [json.loads(raw) for raw in re.findall(
                    r'<script type="application/ld\+json">(.*?)</script>', head, re.S)]
                by_type = {obj["@type"]: obj for obj in blocks}
                home = url.endswith("/")
                primary = by_type["WebSite" if home else "TechArticle"]
                self.assertIn("FAQPage" if home else "BreadcrumbList", by_type)
                self.assertEqual(primary["url"], url)
                self.assertEqual(primary["dateModified"], entry.findtext("s:lastmod", namespaces=ns))
                self.assertEqual(dict(links)[primary["inLanguage"]], url)

    def test_answers_match_visible_content_and_sources(self):
        mirror = (self.out / "llms-full.txt").read_text(encoding="utf-8")
        for lang in ("en", "zh"):
            for slug in ("cases/first-launch", "cases/missing-from-sidebar",
                         "cases/usage-and-credits", "open-source-alternatives"):
                path = f"/{lang}/{slug}"
                with self.subTest(path=path):
                    page = self.pages[path]
                    blocks = [json.loads(raw) for raw in re.findall(
                        r'<script type="application/ld\+json">(.*?)</script>', page, re.S)]
                    article = next(obj for obj in blocks if obj["@type"] == "TechArticle")
                    answer = page.split('<section id="answer"', 1)[1].split("</section>", 1)[0]
                    paragraph = re.search(r'<p\b[^>]*>(.*?)</p>', answer, re.S)[1]
                    self.assertEqual(article["abstract"], unescape(re.sub(r"<[^>]+>", "", paragraph)))
                    self.assertIn(f"<{build.ORIGIN}{path}#answer>", mirror)
                    sources = page.split('<section id="sources"', 1)[1].split("</section>", 1)[0]
                    self.assertTrue(article["citation"])
                    for citation in article["citation"]:
                        self.assertIn(citation["url"], sources)
                        self.assertIn(citation["url"], mirror)
                    if slug == "cases/first-launch":
                        guides = [obj for obj in blocks if obj["@type"] == "HowTo"]
                        self.assertEqual(len(guides), 2)
                        for guide, platform, prefix, count in zip(
                                guides, ("Mac", "Windows"), ("step-", "windows-"), (5, 3)):
                            self.assertIn(platform, guide["name"])
                            self.assertEqual(len(guide["step"]), count)
                            for step in guide["step"]:
                                self.assertTrue(step["url"].startswith(build.ORIGIN + path + "#" + prefix))
                                self.assertIn(f'id="{step["url"].split("#")[1]}"', page)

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

    def test_open_tabs_keep_production_indexes_while_new_pages_use_current_ones(self):
        # These URLs are embedded in tabs opened before the bilingual guide update.
        # Keep them independent of the build allowlist so removing a pin fails here.
        for lang, home, old_name in (
                ("en", "/", "search-en.3f02f863.json"),
                ("zh", "/zh/", "search-zh.e2fa37b5.json")):
            with self.subTest(lang=lang):
                old = self.out / "assets" / old_name
                self.assertTrue(old.is_file(), old)
                self.assertEqual(old.read_bytes(), (build.SRC / "assets/retained" / old_name).read_bytes())
                rows = json.loads(old.read_bytes())
                self.assertIsInstance(rows, list)
                self.assertTrue(rows)
                meta = r'<meta name="search-index" content="([^"]+)"'
                current = re.search(meta, self.pages[home])[1]
                self.assertNotEqual(current, f"/assets/{old_name}")
                for path, html in self.pages.items():
                    if path == home or path.startswith(f"/{lang}/"):
                        self.assertEqual(re.findall(meta, html), [current], path)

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
