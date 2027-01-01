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
from urllib.parse import unquote, urljoin, urlsplit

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

    def test_analytics_only_on_content_pages(self):
        for path, html in self.pages.items():
            with self.subTest(path=path):
                self.assertEqual(html.count('class="site-footer__repo"'), 1)
                for ext in ("js", "css"):
                    asset = (build.SRC / f"assets/analytics.{ext}").read_bytes()
                    url = f"/assets/analytics.{build.short_hash(asset)}.{ext}"
                    self.assertEqual(html.count(url), 1)
                    self.assertEqual((self.out / url[1:]).read_bytes(), asset)
                self.assertNotIn("googletagmanager.com", html)
        for name in ("404.html", build.EN_HOME):
            self.assertNotIn("/assets/analytics.", (self.out / name).read_text(encoding="utf-8"))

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

    def test_usage_shortcuts_redirect_to_canonical_guides(self):
        rules = (self.out / "_redirects").read_text(encoding="utf-8").splitlines()
        for lang in ("en", "zh"):
            target = f"/{lang}/cases/usage-and-credits"
            self.assertIn(target, self.pages)
            for suffix in ("", "/"):
                source = f"/{lang}/usage-and-credits{suffix}"
                with self.subTest(source=source):
                    self.assertNotIn(source, self.pages)
                    self.assertIn(f"{source} {target} 301", rules)

    def test_answers_match_visible_content_and_sources(self):
        mirror = (self.out / "llms-full.txt").read_text(encoding="utf-8")
        for lang in ("en", "zh"):
            for slug in ("cases/edit-a-slide-chart", "open-source-alternatives", "voice-control",
                         *(f"cases/{name}" for name in build.GUIDES)):
                path = f"/{lang}/{slug}"
                with self.subTest(path=path):
                    page = self.pages[path]
                    blocks = [json.loads(raw) for raw in re.findall(
                        r'<script type="application/ld\+json">(.*?)</script>', page, re.S)]
                    article = next(obj for obj in blocks if obj["@type"] == "TechArticle")
                    self.assertEqual(page.count('<section id="answer"'), 1)
                    answer = page.split('<section id="answer"', 1)[1].split("</section>", 1)[0]
                    paragraph = re.search(r'<p\b[^>]*>(.*?)</p>', answer, re.S)[1]
                    self.assertTrue(article["abstract"].strip())
                    self.assertEqual(article["abstract"], unescape(re.sub(r"<[^>]+>", "", paragraph)).strip())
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

    def test_official_directory_and_reference_sections(self):
        index = (self.out / "llms.txt").read_text(encoding="utf-8")
        mirror = (self.out / "llms-full.txt").read_text(encoding="utf-8")
        for home, prefix in (("/", "/en/cases/"), ("/zh/", "/zh/cases/")):
            docs = self.pages[home].split('id="official-docs"', 1)[1].split("</nav>", 1)[0]
            launch = self.pages[prefix + "first-launch"]
            usage = self.pages[prefix + "usage-and-credits"]
            for html in (docs, launch.split('<section id="download-mac"', 1)[1].split("</section>", 1)[0]):
                self.assertIn('href="https://chatgpt.com/download/"', html)
            for source in ("learn.chatgpt.com/docs/features/skydive", "20001745-", "12642688-", "20001753-"):
                self.assertIn(source, docs)
            for page in (docs, launch, self.pages[prefix + "missing-from-sidebar"]):
                self.assertIn(f'href="{prefix}usage-and-credits#hours"', page)
            for ref in (home + "#official-docs", prefix + "first-launch#download-mac",
                        prefix + "usage-and-credits#hours", prefix + "cross-app-research#example"):
                self.assertIn(f"({build.ORIGIN}{ref})", index)
                self.assertIn(f"<{build.ORIGIN}{ref}>", mirror)
            answer = usage.split('<section id="answer"', 1)[1].split("</section>", 1)[0]
            for term in ("Pro 100", "Pro 200", "Pro 500", "Business Premium", "Settings", "Usage",
                         'href="#hours"', 'href="#promo"', 'href="#notices"', 'href="#credits"'):
                self.assertIn(term, answer)

    def test_article_contents_match_sections_on_desktop_and_mobile(self):
        for route, page in self.pages.items():
            if route.endswith("/"):
                continue
            with self.subTest(route=route):
                toc = page.split('<aside class="case-toc"', 1)[1].split("</aside>", 1)[0]
                sections = re.findall(r'<section id="([^"]+)"', page.split('<article class="prose">', 1)[1])
                self.assertEqual(sections[0], "answer")
                self.assertEqual(re.findall(r'href="#([^"]+)"', toc), sections * 2)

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

    def test_link_rewriting_preserves_queries_and_fragments(self):
        assets = {"/assets/site.css": "/assets/site.12345678.css"}
        for raw, expected in (
                ("?q=dark#steps", "?q=dark#steps"),
                ("../index.html?q=dark+mode#facts", "/zh/?q=dark+mode#facts"),
                ("./first-launch.html?from=nav#answer", "/zh/cases/first-launch?from=nav#answer"),
                ("../../assets/site.css?v=2#x", "/assets/site.12345678.css?v=2#x"),
                ("/assets/site.css?v=2", "/assets/site.12345678.css?v=2")):
            with self.subTest(raw=raw):
                self.assertEqual(build.rewrite_ref(raw, build.ZH_CASE, assets), expected)

    def test_link_validation_checks_same_origin_fragments_and_duplicate_ids(self):
        pages = {src: self.pages[build.clean_path(src)] for src in build.PAGES}
        pages[build.ZH_CASE] += (
            '<a href="?q=dark#steps">local</a><a href="/zh/?q=dark#%66acts">home</a>'
            '<a href="https://example.org/elsewhere#external">offsite</a>'
            f'<a href="{build.ORIGIN}/absent?q=dark">missing</a>'
            f'<a href="{build.ORIGIN}/zh/?q=dark#missing">invalid fragment</a>'
            '<div id="steps"></div>')
        errors, _ = build.validate_build(pages, self.out)
        self.assertEqual(len(errors), 3, errors)
        for problem in ("duplicate id='steps'", "broken href", "broken anchor"):
            self.assertTrue(any(problem in error for error in errors), errors)

    def test_build_checks_current_search_result_pages_and_anchors_only(self):
        pages = {src: self.pages[build.clean_path(src)] for src in build.PAGES}
        current = re.search(r'name="search-index" content="/([^"]+)"', pages[build.EN_HOME])[1]
        rows = json.loads((self.out / current).read_bytes())
        for row, url in zip(rows, ("/absent", "/?q=dark#absent", "/favicon.svg", "/?q=dark#facts")):
            row["url"] = url
        data = json.dumps(rows).encode()
        candidate = f"assets/search-en.{build.short_hash(data)}.json"
        path = self.out / candidate
        self.assertFalse(path.exists())
        path.write_bytes(data)
        self.addCleanup(path.unlink)
        self.assertEqual(build.validate_build(pages, self.out)[0], [])
        pages[build.EN_HOME] = pages[build.EN_HOME].replace(current, candidate)
        errors, _ = build.validate_build(pages, self.out)
        self.assertEqual(len(errors), 3, errors)
        for bad in ("/absent", "/?q=dark#absent", "/favicon.svg"):
            self.assertTrue(any(bad in error and "search result" in error for error in errors), errors)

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
                    link = urlsplit(row["url"])
                    route, fragment = unquote(link.path), unquote(link.fragment)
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

    def test_content_updates_and_source_reviews_are_distinct(self):
        mirror = (self.out / "llms-full.txt").read_text(encoding="utf-8")
        for lang, updated_label, checked_label in (
                ("en", "Content updated", "Official sources checked"),
                ("zh", "内容更新日期", "官方来源核对日期")):
            for slug, checked in (
                    ("index", "2026-12-30"), ("cases/usage-and-credits", "2027-01-02"),
                    ("cases/edit-a-slide-chart", "2026-12-27"), ("cases/first-launch", "2026-12-27"),
                    ("cases/missing-from-sidebar", "2026-12-27"), ("cases/show-me-where", "2026-12-16"),
                    ("cases/safety-and-privacy", "2026-12-30"), ("cases/custom-instructions", "2026-12-25"),
                    ("cases/cross-app-research", "2026-12-25"),
                    ("cases/organize-downloads", "2027-01-02"), ("cases/plan-your-week", "2027-01-02"),
                    ("cases/draft-an-email", "2027-01-02")):
                src = f"{lang}/{slug}.html"
                path = build.clean_path(src)
                with self.subTest(path=path):
                    page = self.pages[path]
                    updated = build.LASTMOD[src]
                    update_time = f'<time datetime="{updated}">{updated}</time>'
                    check_time = f'<time datetime="{checked}">{checked}</time>'
                    footer = page.split('<footer class="site-footer">')[1].split('</footer>')[0]
                    self.assertIn(f"{updated_label} {update_time}", footer)
                    self.assertIn(f"{checked_label} {check_time}", footer)
                    section = "facts" if slug == "index" else "sources"
                    note = page.split(f'<section id="{section}"')[1].split("</section>")[0]
                    self.assertIn(check_time, note)
                    if slug != "index":
                        self.assertIn(f"<dt>{updated_label}</dt><dd>{update_time}</dd>", page)
                    self.assertNotRegex(page, r"Facts checked|事实核对日期|<dt>事实核对</dt>")
                    entry = mirror.split(f"URL: {build.ORIGIN}{path} | ", 1)[1].split("\n---\n", 1)[0]
                    self.assertIn(f"Last modified: {updated}", entry)
                    review_prefix = "本站于" if lang == "zh" else "on"
                    self.assertIn(f"{review_prefix} {checked}", entry)

    def test_editorial_date_mismatches_are_rejected(self):
        src = "en/cases/first-launch.html"
        page = self.pages[build.clean_path(src)]
        footer = page.partition('<footer class="site-footer">')[2].partition("</footer>")[0]
        self.assertEqual(build.validate_page_dates(src, page, footer), [])
        for field, bad_page, bad_footer in (
                ("case metadata", page.replace("Content updated", "Facts checked", 1), footer),
                ("footer content", page, footer.replace(build.LASTMOD[src], "2026-12-26")),
                ("footer source", page, footer.replace("2026-12-27", "2026-12-26")),
                ("source review", page.replace('datetime="2026-12-27"', 'datetime="2026-12-26"', 1), footer)):
            with self.subTest(field=field):
                errors = build.validate_page_dates(src, bad_page, bad_footer)
                self.assertTrue(any(field in error for error in errors), errors)

    def test_promo_cutoff_copy_survives_in_html_search_and_llm_mirror(self):
        full = (self.out / "llms-full.txt").read_text(encoding="utf-8")
        index = (self.out / "llms.txt").read_text(encoding="utf-8")
        for lang, home, cutoff, ended, previous in (
                ("en", "/", "18:00 UTC", "no longer have Skydive access", "search-en.38259a36.json"),
                ("zh", "/zh/", "2027-01-03 02:00", "不再享有这项 Skydive 试用", "search-zh.2c241a96.json")):
            with self.subTest(lang=lang):
                page = self.pages[f"/{lang}/cases/usage-and-credits"]
                self.assertIn('id="promo"', page)
                self.assertIn('datetime="2027-01-02T18:00:00Z"', page)
                self.assertIn(ended, page)
                self.assertIn(ended, full)
                self.assertIn(cutoff, index)
                self.assertIn(cutoff, self.pages[home])
                path = re.search(r'name="search-index" content="/([^"]+)"', self.pages[home])[1]
                self.assertIn(cutoff, (self.out / path).read_text(encoding="utf-8"))
                self.assertNotEqual(Path(path).name, previous)
                self.assertEqual((self.out / "assets" / previous).read_bytes(),
                                 (build.SRC / "assets/retained" / previous).read_bytes())

    def test_new_guides_are_linked_and_readable_without_script(self):
        full = (self.out / "llms-full.txt").read_text(encoding="utf-8")
        directory = (self.out / "llms.txt").read_text(encoding="utf-8")
        for lang, home in (("en", "/"), ("zh", "/zh/")):
            usage = f"/{lang}/cases/usage-and-credits"
            page = self.pages[usage]
            for ref in (usage + "#calculator", usage + "#reset-periods",
                        f"/{lang}/cases/first-launch#shortcut-help",
                        f"/{lang}/cases/missing-from-sidebar#lost-access",
                        f"/{lang}/voice-control#comparison"):
                self.assertIn(f"({build.ORIGIN}{ref})", directory)
                self.assertIn(f"<{build.ORIGIN}{ref}>", full)
                self.assertIn(f'"url": "{ref}"', self.pages[home])
            calculator = page.split('<section id="calculator"', 1)[1].split("</section>", 1)[0]
            self.assertIn('class="credit-tool" hidden', calculator)
            for rate in ("50", "500"):
                self.assertIn(f'<option value="{rate}">', calculator)
                self.assertIn(rate, calculator.split("</output>", 1)[1])
            table = self.pages[f"/{lang}/voice-control"].split('id="comparison"', 1)[1].split("</table>", 1)[0]
            self.assertEqual(table.count('scope="row"'), 5)
            self.assertEqual(table.count('scope="col"'), 5)
            for url in (home, usage, f"/{lang}/cases/missing-from-sidebar"):
                self.assertIn("data-trial-ended=", self.pages[url])
                self.assertIn('datetime="2027-01-02T18:00:00Z"', self.pages[url])

    def test_office_cases_have_worked_examples_prompts_and_steps(self):
        directory = (self.out / "llms.txt").read_text(encoding="utf-8")
        mirror = (self.out / "llms-full.txt").read_text(encoding="utf-8")
        for lang, home in (("en", "/"), ("zh", "/zh/")):
            self.assertNotIn("case-row--planned", self.pages[home])
            for slug, rows in (("organize-downloads", 4), ("plan-your-week", 5), ("draft-an-email", 3)):
                path = f"/{lang}/cases/{slug}"
                with self.subTest(path=path):
                    page = self.pages[path]
                    self.assertIn(f'class="case-row" href="{path}"', self.pages[home])
                    self.assertIn(f'({build.ORIGIN}{path}#example)', directory)
                    self.assertIn(f'<{build.ORIGIN}{path}#example>', mirror)
                    self.assertIn('<details class="practice-check">', page)
                    self.assertEqual(page.count('scope="row"'), rows)
                    self.assertEqual(re.findall(r'data-copy="([^"]+)"', page),
                                     ["practice-data", "prompt-1", "prompt-2"])
                    for target in ("practice-data", "prompt-1", "prompt-2"):
                        self.assertEqual(page.count(f'id="{target}"'), 1)
                    blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)
                    steps = next(obj["step"] for obj in map(json.loads, blocks) if obj["@type"] == "HowTo")
                    self.assertEqual([step["url"] for step in steps],
                                     [f"{build.ORIGIN}{path}#step-{i}" for i in range(1, 6)])

    def test_missing_or_empty_index_fails(self):
        for html in ('', '<script type="application/json" id="search-index">[]</script>'):
            with self.assertRaisesRegex(SystemExit, "search index"):
                build.build_search_index_json(build.EN_HOME, html)

    def test_search_entries_match_the_dialog_contract(self):
        def build_index(row):
            html = f'<script type="application/json" id="search-index">{json.dumps([row])}</script>'
            return json.loads(build.build_search_index_json(build.ZH_HOME, html))[0]

        entry = dict(title="Guide", desc="", cat="Setup", url="", keywords="start")
        self.assertEqual(build_index(entry), entry)
        self.assertEqual(build_index(dict(entry, url="?q=test#search"))["url"], "/zh/?q=test#search")
        for bad in (None, {}, dict(entry, title=" "), dict(entry, keywords=[]), dict(entry, url=None),
                    dict(entry, url="https://example.org/"), dict(entry, url="//example.org/"),
                    dict(entry, url="/\\example.org/"), dict(entry, url="java\nscript:void(0)")):
            with self.subTest(row=bad), self.assertRaisesRegex(SystemExit, "search index"):
                build_index(bad)

    def test_old_tabs_keep_pre_ranking_assets(self):
        for name in ("site.36918c24.js", "search-en.f0059968.json", "search-zh.3075ce9e.json",
                     "search-en.762381a0.json", "search-zh.619bc19e.json"):
            with self.subTest(name=name):
                self.assertEqual((self.out / "assets" / name).read_bytes(),
                                 (build.SRC / "assets/retained" / name).read_bytes())
                for page in self.pages.values():
                    self.assertNotIn(f"/assets/{name}", page)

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
