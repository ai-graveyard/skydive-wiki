#!/usr/bin/env python3
"""Build the public upload folder for https://skydive.wiki from src/.

Usage: python3 scripts/build.py
Output: dist/ (replaced only after a successful build and validation).

URL map (Cloudflare static assets, html_handling auto-trailing-slash):
  /                              English home   (source en/index.html)
  /zh/                           Chinese home
  /en/cases/<slug>, /zh/cases/<slug>
  /en/, /en, /en/index.html      301 -> /  (_redirects; en/index.html is a fallback stub)

Only standard library. Internal files (SOURCES.md, .DS_Store) are not copied.
"""
import datetime as dt
import hashlib
from html import unescape
from html.parser import HTMLParser
import json
import posixpath
import re
import shutil
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

ORIGIN = "https://skydive.wiki"
REPO_URL = "https://github.com/ai-graveyard/skydive-wiki"
DEFAULT_LASTMOD = "2026-12-17"

# Published cutoff: Jan 2 at 10 a.m. PT (Jan 3 at 02:00 UTC+8).
PROMO_CUTOFF = dt.datetime(2027, 1, 2, 18, tzinfo=dt.timezone.utc)


def promo_notice(now):
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("promo check requires a timezone-aware timestamp")
    remaining = PROMO_CUTOFF - now
    if remaining <= dt.timedelta(0):
        return "EXPIRED PROMO: holiday trial ended 2027-01-02 18:00 UTC (2027-01-03 02:00 UTC+8); dated historical terms retained."
    if remaining <= dt.timedelta(days=10):
        return f"EXPIRING SOON: holiday trial ends 2027-01-02 18:00 UTC (2027-01-03 02:00 UTC+8; {remaining} left)"
    return None

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
OUT = ROOT / "dist"

EN_HOME = "en/index.html"
ZH_HOME = "zh/index.html"
EN_CASE = "en/cases/edit-a-slide-chart.html"
ZH_CASE = "zh/cases/edit-a-slide-chart.html"
EN_ALT = "en/open-source-alternatives.html"
ZH_ALT = "zh/open-source-alternatives.html"
EN_PRODUCTS = "en/voice-control.html"
ZH_PRODUCTS = "zh/voice-control.html"

# Keep sitemap dates tied to content edits, independent of rebuild time.
LASTMOD = {
    EN_HOME: "2027-01-02",
    ZH_HOME: "2027-01-02",
    "en/cases/first-launch.html": "2027-01-02",
    "zh/cases/first-launch.html": "2027-01-02",
    "en/cases/usage-and-credits.html": "2027-01-02",
    "zh/cases/usage-and-credits.html": "2027-01-02",
    "en/cases/missing-from-sidebar.html": "2027-01-02",
    "zh/cases/missing-from-sidebar.html": "2027-01-02",
    "en/cases/show-me-where.html": "2026-12-30",
    "zh/cases/show-me-where.html": "2026-12-30",
    "en/cases/custom-instructions.html": "2026-12-30",
    "zh/cases/custom-instructions.html": "2026-12-30",
    "en/cases/safety-and-privacy.html": "2026-12-30",
    "zh/cases/safety-and-privacy.html": "2026-12-30",
    "en/cases/cross-app-research.html": "2026-12-30",
    "zh/cases/cross-app-research.html": "2026-12-30",
    "en/cases/organize-downloads.html": "2027-01-02",
    "zh/cases/organize-downloads.html": "2027-01-02",
    "en/cases/plan-your-week.html": "2027-01-02",
    "zh/cases/plan-your-week.html": "2027-01-02",
    "en/cases/draft-an-email.html": "2027-01-02",
    "zh/cases/draft-an-email.html": "2027-01-02",
    EN_CASE: "2026-12-30",
    ZH_CASE: "2026-12-30",
    EN_ALT: "2027-01-02",
    EN_PRODUCTS: "2027-01-02",
    ZH_ALT: "2027-01-02",
    ZH_PRODUCTS: "2027-01-02",
}

# source page in src/ -> file in dist/
PAGES = {
    EN_HOME: "index.html",
    ZH_HOME: "zh/index.html",
    EN_CASE: EN_CASE,
    ZH_CASE: ZH_CASE,
    EN_ALT: EN_ALT,
    ZH_ALT: ZH_ALT,
    EN_PRODUCTS: EN_PRODUCTS,
    ZH_PRODUCTS: ZH_PRODUCTS,
}
STATIC_ASSETS = [
    "favicon.ico",
    "favicon.svg",
    "llms.txt",
    "assets/og-image.png",
]
FINGERPRINTED_ASSETS = [
    "assets/analytics.js",
    "assets/analytics.css",
    "assets/site.css",
    "assets/site.js",
    "assets/day.svg",
    "assets/night.svg",
]

# Old tabs still request these exact paths. Never point new HTML at them.
RETAINED_ASSETS = {
    # From 18c470a, before publishing the office exercises.
    "site.dbf54a1c.js": "dbf54a1c67d0b1960ad345565a04470e2a578c0b72e75fbb3eb34989c20a76a8",
    "site.cd2cc7cb.css": "cd2cc7cbfdbb040ec3582745500e5ba4ea0c91856c8751c37e8517be378328fc",
    "search-en.8e87b55b.json": "8e87b55b241bdbd44a6057d9566389da28b1e83c510d6820868aca265470d243",
    "search-zh.28efe9cb.json": "28efe9cb719b219a33b8a10f6fc7d86a353f292416de969f5d51ecb95d311363",
    # Previous release ac2c822, including the indexes loaded on demand by open tabs.
    "site.b46d3b54.js": "b46d3b5460a92fa5d4ff9e75e3dacfc186081355c67f02e8763ec4e66f832587",
    "site.de2b61b8.css": "de2b61b8eb16215f4f35ec7a26f8a7dc4ec16baf23b2d25527e55d321078fce8",
    "search-en.d5e567b3.json": "d5e567b342f8ee4c5741e4c34a4c32b5d69e6aa4c29939cb5829b643002c805d",
    "search-zh.a6beed91.json": "a6beed91cd30eb14f6fd8bfd729aa936d993973c7ae40214b0487ee86d1f03f8",
    # Verified against the deployed build of 83a7924 on 2026-12-30.
    "site.21b7888f.js": "21b7888fc671c333ddc2ed6627a84548138c3abfdcd39f2898555663a3f1b30e",
    "search-en.d6e78dc1.json": "d6e78dc1c0d1995196edeb1b79f816946a5eaec8d228efb17f3f05b699f6bd95",
    "search-zh.85b5bcdb.json": "85b5bcdb4c9e92c9a20a82d1c83a6590adc8b8e5f2fe5d1e5c4b2be0f7402ce2",
    # Rebuilt from 2d4d662 and checked against two production snapshots.
    "site.d17a41f1.css": "d17a41f145006ce23227a8f6f442ec9f2a422d0045e2474f98de5e4e151667bc",
    "site.cf719e9c.js": "cf719e9cb58b4951bdc783f29c143dcac75cd9f4fb93a9d3690a9a57b6d1c4ff",
    "search-en.1cbe68cf.json": "1cbe68cf26ef84d4d7d2f243c02ea25689dde33a2582e3851f887ad8cf424f6f",
    "search-zh.fe6c807b.json": "fe6c807babd003f5ef380ea7f63e8c185e013853a65f363d22e1e1eb84671a6a",
    # Production indexes fetched before the bilingual guide update (2026-12-27).
    "search-en.3f02f863.json": "3f02f8636d6ef6dd60f07f9e6b8c4cbf1ca55a2a4b253293a3447cbee93cb9a3",
    "search-zh.e2fa37b5.json": "e2fa37b540640eaba0f8da5e3b6cd1290fd32f79d2aa14a68abc61c972999c94",
    # Exact local build indexes from 1fb8da1 before promo wording update.
    "search-en.38259a36.json": "38259a3658b4a9468db50951de2799a6d82d46b3af07cdb068a092ceb7348501",
    "search-zh.2c241a96.json": "2c241a963de0028d42fe25f32474be12decba36088475cd7dd9a2b0fcacd2658",
    # Exact local build of a75304f before search ranking changes.
    "site.36918c24.js": "36918c2444088ac0c8c1146a5e6dc9e961bb46dbb377a203b3cccc36fc18254e",
    "search-en.f0059968.json": "f0059968462e04f7274b0f96b58300a02832450d528764322b09ec0668216412",
    "search-zh.3075ce9e.json": "3075ce9e27c1110b216d91eace7f95102bbb456370b3ca6942f1f26ee90cfd92",
    # Indexes used by the be85d81 release before adding downloads and official docs.
    "search-en.762381a0.json": "762381a031a4bc40fb3b6cd8ce58359c55baa89959a45f301aa360458906f397",
    "search-zh.619bc19e.json": "619bc19e7fd689ccc4bff7ca41defe5d4a9592481b92733bc8ce72c474a88cc5",
    # Local search indexes from 6a2b87e before adding third-party voice controls.
    "search-en.e32776fe.json": "e32776fe8581d6ff8a3e9a46441669383feecf51a8d967683ea83b5af3298007",
    "search-zh.282d9eab.json": "282d9eabd2f06466220c7863f120afced8471b67eaec0705cff85efafdd20589",
}

# source page -> language versions; x-default is always the English version
VERSIONS = {
    EN_HOME: {"en": EN_HOME, "zh-CN": ZH_HOME},
    ZH_HOME: {"en": EN_HOME, "zh-CN": ZH_HOME},
    EN_CASE: {"en": EN_CASE, "zh-CN": ZH_CASE},
    ZH_CASE: {"en": EN_CASE, "zh-CN": ZH_CASE},
    EN_ALT: {"en": EN_ALT, "zh-CN": ZH_ALT},
    ZH_ALT: {"en": EN_ALT, "zh-CN": ZH_ALT},
    EN_PRODUCTS: {"en": EN_PRODUCTS, "zh-CN": ZH_PRODUCTS},
    ZH_PRODUCTS: {"en": EN_PRODUCTS, "zh-CN": ZH_PRODUCTS},
}

GUIDES = [
    "first-launch",
    "missing-from-sidebar",
    "usage-and-credits",
    "show-me-where",
    "custom-instructions",
    "safety-and-privacy",
    "cross-app-research",
    "organize-downloads",
    "plan-your-week",
    "draft-an-email",
]
for slug in GUIDES:
    en, zh = f"en/cases/{slug}.html", f"zh/cases/{slug}.html"
    PAGES[en], PAGES[zh] = en, zh
    VERSIONS[en] = VERSIONS[zh] = {"en": en, "zh-CN": zh}

REDIRECTS = [
    ("/en/", "/", 301),
    ("/en", "/", 301),
    ("/en/index.html", "/", 301),
    ("/index.html", "/", 301),
    ("/en/usage-and-credits", "/en/cases/usage-and-credits", 301),
    ("/en/usage-and-credits/", "/en/cases/usage-and-credits", 301),
    ("/zh/usage-and-credits", "/zh/cases/usage-and-credits", 301),
    ("/zh/usage-and-credits/", "/zh/cases/usage-and-credits", 301),
]

ABOUT_SKYDIVE = {
    "@type": "SoftwareApplication",
    "name": "ChatGPT Skydive",
    "applicationCategory": "UtilitiesApplication",
    "operatingSystem": "macOS 26+, Windows 10 (2004+), Windows 11",
    "creator": {
        "@type": "Organization",
        "name": "OpenAI",
        "url": "https://openai.com/",
    },
}


def clean_path(site_path):
    """Source path -> public URL path."""
    if site_path in ("index.html", EN_HOME):
        return "/"
    if site_path.endswith("/index.html"):
        return "/" + site_path[: -len("index.html")]
    if site_path.endswith(".html"):
        return "/" + site_path[: -len(".html")]
    return "/" + site_path


# Exported for aeo-monitor/monitor.py so both stay in sync.
PUBLIC_PAGES = [clean_path(p) for p in PAGES]


def rewrite_ref(ref, page, asset_map=None):
    link = urlsplit(ref)
    if link.scheme or link.netloc or not link.path:
        return ref
    path = link.path
    if not path.startswith("/"):
        path = clean_path(posixpath.normpath(posixpath.join(posixpath.dirname(page), path)))
    if asset_map:
        path = asset_map.get(path, path)
    return link._replace(path=path).geturl()


def strip_tags(fragment):
    text = re.sub(r"<svg\b[^>]*>.*?</svg>", " ", fragment, flags=re.S)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", unescape(text)).strip()


def json_ld_script(data):
    payload = json.dumps(data, ensure_ascii=False).replace("<", r"\u003c")
    return '<script type="application/ld+json">' + payload + "</script>"


def page_lang(page):
    return "zh-CN" if page.startswith("zh/") else "en"


def short_hash(data_bytes):
    return hashlib.sha256(data_bytes).hexdigest()[:8]


def extract_faq_ld(html):
    """Build FAQPage JSON-LD from visible #facts cards on the home page."""
    sec = re.search(r'<section id="facts"[^>]*>(.*?)</section>', html, re.S)
    if not sec:
        return None
    items = []
    for art in re.findall(r'<article[^>]*class="fact"[^>]*>(.*?)</article>', sec.group(1), re.S):
        q_m = re.search(r"<h3[^>]*>(.*?)</h3>", art, re.S)
        if not q_m:
            continue
        question = strip_tags(q_m.group(1))
        # Remove the tag pill and source citation line from answer body.
        body = re.sub(r'<span class="tag[^"]*"[^>]*>.*?</span>', "", art, flags=re.S)
        body = re.sub(r"<h3[^>]*>.*?</h3>", "", body, count=1, flags=re.S)
        body = re.sub(r'<p class="fact__src"[^>]*>.*?</p>', "", body, flags=re.S)
        answer = strip_tags(body)
        if question and answer:
            items.append({
                "@type": "Question",
                "name": question,
                "acceptedAnswer": {"@type": "Answer", "text": answer},
            })
    if not items:
        return None
    return {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": items,
    }


def extract_steps(page, list_html):
    steps = []
    # A step can contain a list of its own, e.g. the supported plans.
    step = r'<li class="step"(?:\s+id="([^"]*)")?[^>]*>(.*?)</li>(?=\s*(?:<li class="step"|\Z))'
    for m in re.finditer(step, list_html, re.S):
        step_id, inner = m.group(1), m.group(2)
        h3_m = re.search(r"<h3[^>]*>(.*?)</h3>", inner, re.S)
        if not h3_m:
            continue
        name = strip_tags(h3_m.group(1))
        body = re.sub(r"<h3[^>]*>.*?</h3>", "", inner, count=1, flags=re.S)
        # Keep visible qualifiers (especially advice and untested prompts) in HowToStep.
        body = re.sub(
            r'<div class="step__tags"[^>]*>(.*?)</div>',
            lambda tag: "[" + strip_tags(tag.group(1)) + "] ",
            body, flags=re.S,
        )
        body = re.sub(r"<button[^>]*>.*?</button>", "", body, flags=re.S)
        text = strip_tags(body)
        if not (name and text):
            continue
        step_obj = {"@type": "HowToStep", "name": name, "text": text}
        if step_id:
            step_obj["url"] = ORIGIN + clean_path(page) + "#" + step_id
        steps.append(step_obj)
    return steps


def extract_howtos(page, html, article):
    """A labelled list describes its own procedure, e.g. only the Windows setup."""
    for attrs, body in re.findall(r'<ol class="steps"([^>]*)>(.*?)</ol>', html, re.S):
        steps = extract_steps(page, body)
        if not steps:
            continue
        data = {
            "@context": "https://schema.org",
            "@type": "HowTo",
            "inLanguage": page_lang(page),
            "step": steps,
        }
        label = re.search(r'aria-labelledby="([^"]+)"', attrs)
        if label:
            heading = re.search(r'<h2 id="' + re.escape(label[1]) + r'"[^>]*>(.*?)</h2>', html, re.S)
            if not heading:
                raise ValueError(f"{page}: no heading for step list {label[1]}")
            data["name"] = strip_tags(heading[1])
            data["url"] = article["url"] + "#" + label[1]
        else:
            data["name"] = article["headline"]
            data["description"] = article["description"]
        yield data


def article_evidence(html):
    """Use only the visible answer and the external references in the sources list."""
    fields = {}
    answer = re.search(r'<section id="answer"[^>]*>(.*?)</section>', html, re.S)
    if answer:
        paragraph = re.search(r'<p\b[^>]*>(.*?)</p>', answer[1], re.S)
        if paragraph:
            # Inline emphasis and links don't add spaces around Chinese punctuation.
            fields["abstract"] = unescape(re.sub(r"<[^>]+>", "", paragraph[1])).strip()
    sources = re.search(r'<ul class="sources">(.*?)</ul>', html, re.S)
    if sources:
        links = re.findall(r'<a href="(https://[^"]+)"[^>]*>(.*?)</a>', sources[1], re.S)
        if links:
            fields["citation"] = [
                {"@type": "WebPage", "url": unescape(url), "name": strip_tags(name)}
                for url, name in links
            ]
    return fields


def build_head(page, html, search_index_url):
    versions = VERSIONS[page]
    url = ORIGIN + clean_path(page)
    lang = page_lang(page)
    lastmod = LASTMOD.get(page, DEFAULT_LASTMOD)
    lines = ['<link rel="canonical" href="%s" />' % url]
    for alt_lang, target in versions.items():
        lines.append('<link rel="alternate" hreflang="%s" href="%s%s" />' % (alt_lang, ORIGIN, clean_path(target)))
    lines.append('<link rel="alternate" hreflang="x-default" href="%s%s" />' % (ORIGIN, clean_path(versions["en"])))
    lines.append('<link rel="icon" href="/favicon.svg" type="image/svg+xml" />')
    lines.append('<link rel="icon" href="/favicon.ico" sizes="any" />')
    lines.append('<meta name="search-index" content="%s" />' % search_index_url)
    lines.append('<link rel="stylesheet" href="/assets/analytics.css" />')
    lines.append('<script defer src="/assets/analytics.js"></script>')

    if page in (EN_HOME, ZH_HOME):
        search_target = url + "?q={search_term_string}"
        lines.append(json_ld_script({
            "@context": "https://schema.org",
            "@type": "WebSite",
            "name": "Skydive Wiki",
            "url": url,
            "inLanguage": lang,
            "dateModified": lastmod,
            "about": ABOUT_SKYDIVE,
            "potentialAction": {
                "@type": "SearchAction",
                "target": {
                    "@type": "EntryPoint",
                    "urlTemplate": search_target,
                },
                "query-input": "required name=search_term_string",
            },
        }))
        faq = extract_faq_ld(html)
        if faq:
            lines.append(json_ld_script(faq))
    else:
        title_m = re.search(r"<title>(.*?)</title>", html, re.S)
        h1_m = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.S)
        desc_m = re.search(r'<meta name="description" content="([^"]*)"', html)
        article = {
            "@context": "https://schema.org",
            "@type": "TechArticle",
            "url": url,
            "mainEntityOfPage": {"@type": "WebPage", "@id": url},
            "inLanguage": lang,
            "dateModified": lastmod,
            "about": ABOUT_SKYDIVE,
            "isPartOf": {"@type": "WebSite", "name": "Skydive Wiki", "url": ORIGIN + "/"},
        }
        if h1_m:
            article["headline"] = strip_tags(h1_m.group(1))
        if title_m:
            article["name"] = unescape(title_m.group(1).strip())
        if desc_m:
            article["description"] = unescape(desc_m.group(1).strip())
        article.update(article_evidence(html))
        lines.append(json_ld_script(article))
        lines.extend(json_ld_script(howto) for howto in extract_howtos(page, html, article))
    return lines


def breadcrumb_json(page, html):
    """Read the visible breadcrumb list after its internal links have been rewritten."""
    nav = re.search(r'<nav class="crumbs"[^>]*>(.*?)</nav>', html, re.S)
    if not nav:
        return ""
    trail = ET.fromstring(nav.group(1).strip())
    items = []
    for position, li in enumerate(trail.findall("li"), 1):
        link = li.find("a")
        path = link.attrib["href"] if link is not None else clean_path(page)
        items.append({
            "@type": "ListItem", "position": position,
            "name": "".join(li.itertext()).strip(), "item": ORIGIN + path,
        })
    data = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": items}
    return "  " + json_ld_script(data) + "\n"


def transform_page(page, html, asset_map, search_index_url):
    html = re.sub(r'\n\s*<link rel="alternate" hreflang="[^"]+" href="[^"]*" />', "", html)
    indent = "  "
    head = "\n".join(indent + line for line in build_head(page, html, search_index_url))
    html = re.sub(r'(<meta name="description" content="[^"]*" />)', lambda m: m.group(1) + "\n" + head, html, count=1)
    html = html.replace(
        '<meta name="theme-color" content="#ffffff" />',
        '<meta name="theme-color" content="#ffffff" media="(prefers-color-scheme: light)" />\n'
        + indent + '<meta name="theme-color" content="#0b0b0b" media="(prefers-color-scheme: dark)" />',
        1,
    )
    if 'property="og:type"' in html:
        zh = page_lang(page) == "zh-CN"
        image_alt = (
            "Skydive Wiki 非官方中英文指南，介绍 ChatGPT Skydive 在 Mac 与 Windows 上的语音操控功能"
            if zh else "Skydive Wiki — unofficial bilingual guide to ChatGPT Skydive on Mac and Windows"
        )
        og_extra = [
            '<meta property="og:url" content="%s%s" />' % (ORIGIN, clean_path(page)),
            '<meta property="og:image" content="%s/assets/og-image.png" />' % ORIGIN,
            '<meta property="og:image:width" content="1200" />',
            '<meta property="og:image:height" content="630" />',
            '<meta property="og:image:alt" content="%s" />' % image_alt,
            '<meta property="og:locale:alternate" content="%s" />' % ("en_US" if zh else "zh_CN"),
            '<meta name="twitter:card" content="summary_large_image" />',
            '<meta property="og:site_name"',
        ]
        html = html.replace('<meta property="og:site_name"', ("\n" + indent).join(og_extra), 1)
    html = re.sub(
        r'((?:href|src|action)=")([^"]*)(")',
        lambda m: m.group(1) + rewrite_ref(m.group(2), page, asset_map) + m.group(3),
        html,
    )
    html = re.sub(
        r'("url": ")([^"]*)(")',
        lambda m: m.group(1) + rewrite_ref(m.group(2), page, asset_map) + m.group(3),
        html,
    )
    return html.replace("</head>", breadcrumb_json(page, html) + "</head>", 1)


def build_search_index_json(home_page, home_html):
    """Extract the home page's #search-index and normalize URLs to site-root paths."""
    m = re.search(r'<script type="application/json" id="search-index">(.*?)</script>', home_html, re.S)
    if not m:
        sys.exit(f"ERROR: {home_page}: missing search index")
    items = json.loads(m.group(1))
    if not isinstance(items, list) or not items:
        sys.exit(f"ERROR: {home_page}: expected a nonempty search index")
    base = clean_path(home_page)
    fields = ("title", "desc", "cat", "keywords", "url")
    for number, item in enumerate(items, 1):
        if (not isinstance(item, dict) or any(not isinstance(item.get(k), str) for k in fields)
                or not item["title"].strip()):
            sys.exit(f"ERROR: {home_page}: invalid search index entry #{number}")
        url = item["url"]
        if not url:  # Planned entries have no destination yet.
            continue
        if (url != url.strip() or "\\" in url or url.startswith("//")
                or re.search(r"[\x00-\x1f]", url) or urlsplit(url).scheme):
            sys.exit(f"ERROR: {home_page}: expected a local search index URL at #{number}")
        item["url"] = base + url if url.startswith(("#", "?")) else rewrite_ref(url, home_page)
    return json.dumps(items, ensure_ascii=False, separators=(",", ":"))


class _MainTextExtractor(HTMLParser):
    """Convert <main> HTML into clean Markdown-flavored plain text for llms-full.txt."""

    SKIP_TAGS = {"svg", "script", "style", "button", "aside", "form"}
    BLOCK_TAGS = {"p", "li", "h1", "h2", "h3", "h4", "tr", "dt", "dd", "figcaption"}

    def __init__(self, url):
        super().__init__(convert_charrefs=True)
        self.url = url
        self.in_main = False
        self.skip_depth = 0
        self.lines = []
        self.buf = []
        self.in_li = False
        self.external_href = None
        self.heading_level = 0
        self.row_cells = None
        self.in_cell = False

    def _flush(self, prefix=""):
        text = re.sub(r"\s+", " ", "".join(self.buf)).strip()
        self.buf = []
        if text:
            self.lines.append(prefix + text)

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        if tag == "main":
            self.in_main = True
            return
        if not self.in_main:
            return
        cls = set((attr.get("class") or "").split())
        if self.skip_depth > 0:
            self.skip_depth += 1
            return
        if (
            tag in self.SKIP_TAGS
            or attr.get("aria-hidden") == "true"
            or "crumbs" in cls
            or "next" in cls
            or "topics" in cls
            or "search" in cls
            or "scene__frame" in cls
            or "picker" in cls
            or "credit-tool" in cls
            or (tag == "nav" and attr.get("aria-label") in ("Keep reading", "继续阅读", "Breadcrumb", "面包屑"))
        ):
            self.skip_depth = 1
            return
        # Keep direct links to the concise answer and high-value reference sections.
        anchor = attr.get("id")
        if anchor in {"answer", "official-docs", "download-mac", "hours", "promo", "notices", "example",
                      "calculator", "reset-periods", "out-of-usage", "comparison", "shortcut-help", "lost-access"}:
            self._flush()
            self.lines.append(f"<{self.url}#{anchor}>")
        elif tag == "small":
            self.buf.append(" ")
        elif tag == "a":
            href = attr.get("href") or ""
            self.external_href = href if href.startswith(("https://", "http://")) else None
        elif tag in ("h1", "h2", "h3", "h4"):
            self._flush()
            self.heading_level = int(tag[1])
        elif tag == "tr":
            self._flush()
            self.row_cells = []
        elif tag in ("th", "td") and self.row_cells is not None:
            self.buf = []
            self.in_cell = True
        elif tag == "li":
            self._flush()
            self.in_li = True
        elif tag == "br":
            self.buf.append(" ")
        elif tag in ("p", "dt", "dd", "figcaption"):
            self._flush()

    def handle_endtag(self, tag):
        if tag == "main":
            self._flush()
            self.in_main = False
            return
        if not self.in_main:
            return
        if self.skip_depth > 0:
            self.skip_depth -= 1
            return
        # Preserve external source destinations next to their visible labels.
        if tag == "a" and self.external_href:
            self.buf.append(" <" + self.external_href + "> ")
            self.external_href = None
        elif tag in ("span", "a", "strong", "code", "kbd"):
            self.buf.append(" ")
        elif tag in ("h1", "h2", "h3", "h4"):
            prefix = "#" * min(self.heading_level + 1, 5) + " "
            self._flush(prefix)
            self.heading_level = 0
        elif tag in ("th", "td") and self.row_cells is not None:
            cell = re.sub(r"\s+", " ", "".join(self.buf)).strip()
            self.buf = []
            self.row_cells.append(cell)
            self.in_cell = False
        elif tag == "tr" and self.row_cells is not None:
            if any(self.row_cells):
                self.lines.append("| " + " | ".join(self.row_cells) + " |")
            self.row_cells = None
        elif tag == "li":
            self._flush("- ")
            self.in_li = False
        elif tag == "dt":
            self._flush("**")
            if self.lines and self.lines[-1].startswith("**"):
                self.lines[-1] += ":**"
        elif tag in ("p", "dd", "figcaption"):
            self._flush()

    def handle_data(self, data):
        if self.in_main and self.skip_depth == 0:
            self.buf.append(data)


def build_llms_full(built_pages):
    """Compile a full plain-text/Markdown mirror of all pages for LLM ingestion."""
    sections = [
        "# Skydive Wiki (Unofficial) — Full Content Mirror",
        "",
        "> Canonical origin: %s/" % ORIGIN,
        "> Unofficial bilingual guide to ChatGPT Skydive (Mac & Windows desktop voice control, not skydiving). Not affiliated with or endorsed by OpenAI.",
        "",
    ]
    for src, html in built_pages.items():
        url = ORIGIN + clean_path(src)
        title_m = re.search(r"<title>(.*?)</title>", html, re.S)
        title = unescape(title_m.group(1).strip()) if title_m else url
        extractor = _MainTextExtractor(url)
        extractor.feed(html)
        sections.append("---")
        sections.append("")
        sections.append("## %s" % title)
        sections.append("URL: %s | Language: %s | Last modified: %s" % (url, page_lang(src), LASTMOD.get(src, DEFAULT_LASTMOD)))
        sections.append("")
        sections.extend(extractor.lines)
        sections.append("")
    return "\n".join(sections).strip() + "\n"


def build_headers(assets):
    # Workers applies _headers by request path, even on a custom 404.
    # Only the security headers should match a path absent from this build.
    rules = ["""/*
  X-Content-Type-Options: nosniff
  Referrer-Policy: strict-origin-when-cross-origin
  X-Frame-Options: DENY
  Permissions-Policy: camera=(), microphone=(), geolocation=()"""]
    for rel in sorted(assets):
        if re.fullmatch(
            r"assets/(?:(?:site|analytics)\.[0-9a-f]{8}\.(?:css|js)|search-(?:en|zh)\.[0-9a-f]{8}\.json"
            r"|(?:day|night)\.[0-9a-f]{8}\.svg)", rel
        ):
            rules.append(f"/{rel}\n  Cache-Control: public, max-age=31536000, immutable")

    for rel in sorted(STATIC_ASSETS):
        if len("/" + rel) > 2000 or not re.fullmatch(r"[\w./-]+", rel):
            sys.exit(f"ERROR: unsafe cache rule path: {rel!r}")
        if rel in ("assets/og-image.png", "favicon.svg", "favicon.ico"):
            rules.append(f"/{rel}\n  Cache-Control: public, max-age=604800")
    for rel in ("llms.txt", "llms-full.txt"):
        rules.append(f"/{rel}\n  Content-Type: text/plain; charset=utf-8\n  Cache-Control: public, max-age=3600")

    headers = "\n\n".join(rules) + "\n"
    if len(rules) > 100 or any(len(line) > 2000 for line in headers.splitlines()):
        sys.exit("ERROR: Workers _headers exceeds 100 rules or 2,000 characters per line")
    return headers


LEGACY_EN_HOME = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <title>Skydive Wiki (Unofficial)</title>
  <link rel="canonical" href="%(origin)s/" />
  <meta http-equiv="refresh" content="0; url=/" />
  <script>location.replace("/" + location.search + location.hash);</script>
</head>
<body>
  <p>The English home of Skydive Wiki (unofficial) is now at <a href="/">%(origin)s/</a>.</p>
</body>
</html>
""" % {"origin": ORIGIN}


def not_found_html(css_url):
    return """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Page not found · 页面不存在 · Skydive Wiki (Unofficial)</title>
  <meta name="robots" content="noindex" />
  <meta name="theme-color" content="#ffffff" media="(prefers-color-scheme: light)" />
  <meta name="theme-color" content="#0b0b0b" media="(prefers-color-scheme: dark)" />
  <link rel="icon" href="/favicon.svg" type="image/svg+xml" />
  <link rel="icon" href="/favicon.ico" sizes="any" />
  <link rel="stylesheet" href="%(css)s" />
  <style>
    .choose { min-height: 100vh; display: grid; place-items: center; text-align: center; padding: 48px var(--gutter); }
    .choose h1 { font-size: clamp(36px, 6vw, 64px); letter-spacing: -0.04em; }
    .choose p { color: var(--ink-2); margin: 20px auto 0; max-width: 34em; }
    .choose .btn-row { justify-content: center; margin-top: 40px; }
    .choose small { display: block; margin-top: 40px; color: var(--ink-3); font-size: 14px; }
  </style>
</head>
<body>
  <main class="choose">
    <div>
      <h1>Page not found</h1>
      <p>This page doesn’t exist on Skydive Wiki, an unofficial guide to ChatGPT Skydive.</p>
      <p lang="zh-CN">Skydive Wiki 上没有这个页面。本站是 ChatGPT Skydive 的非官方指南。</p>
      <div class="btn-row">
        <a class="btn" href="/" hreflang="en">English home</a>
        <a class="btn btn--ghost" href="/zh/" hreflang="zh-CN" lang="zh-CN">中文首页</a>
      </div>
      <small>Not affiliated with OpenAI · <span lang="zh-CN">本站与 OpenAI 无关联</span></small>
    </div>
  </main>
</body>
</html>
""" % {"css": css_url}


def sitemap():
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">']
    for page in PAGES:
        versions = VERSIONS[page]
        out.append("  <url>")
        out.append("    <loc>%s%s</loc>" % (ORIGIN, clean_path(page)))
        out.append("    <lastmod>%s</lastmod>" % LASTMOD.get(page, DEFAULT_LASTMOD))
        for lang, target in versions.items():
            out.append('    <xhtml:link rel="alternate" hreflang="%s" href="%s%s" />' % (lang, ORIGIN, clean_path(target)))
        out.append('    <xhtml:link rel="alternate" hreflang="x-default" href="%s%s" />' % (ORIGIN, clean_path(versions["en"])))
        out.append("  </url>")
    out.append("</urlset>")
    return "\n".join(out) + "\n"


def validate_page_dates(src, html, footer):
    """Check editorial dates independently of the history list and promo deadlines."""
    pub = clean_path(src)
    updated = LASTMOD[src]
    zh = page_lang(src) == "zh-CN"
    update_label = "内容更新日期" if zh else "Content updated"
    source_label = "官方来源核对日期" if zh else "Official sources checked"
    if src in (EN_PRODUCTS, ZH_PRODUCTS):
        source_label = "资料核对日期" if zh else "Sources checked"
    home = src in (EN_HOME, ZH_HOME)
    section = "facts" if home else "sources"
    intro = html.partition(f'<section id="{section}"')[2].partition("</section>")[0]
    errors = []

    # The source note records the last actual review, even after later copy edits.
    checked = re.search(r'<time datetime="(\d{4}-\d{2}-\d{2})">\1</time>', intro)
    if not checked:
        return [f"{pub}: missing or inconsistent source review date in #{section}"]
    try:
        dt.date.fromisoformat(checked[1])
        dt.date.fromisoformat(updated)
    except ValueError:
        return [f"{pub}: invalid calendar date in #{section} or LASTMOD"]

    update_time = f'<time datetime="{updated}">{updated}</time>'
    if f"{update_label} {update_time}" not in footer:
        errors.append(f"{pub}: footer content update must match LASTMOD {updated}")
    if f"{source_label} {checked[0]}" not in footer:
        errors.append(f"{pub}: footer source review must match #{section} {checked[1]}")
    if not home:
        meta = html.partition('<dl class="case-meta">')[2].partition("</dl>")[0]
        if f"<dt>{update_label}</dt><dd>{update_time}</dd>" not in meta:
            errors.append(f"{pub}: case metadata must show content update {updated}")
    return errors


def validate_build(built_pages, output_dir):
    """Check links, anchors, JSON-LD, hreflang and promo dates in the staged site."""
    errors = []
    warnings = []

    # Validate against the current staged files only, including same-origin URLs.
    files = {"/" + f.relative_to(output_dir).as_posix() for f in output_dir.rglob("*") if f.is_file()}
    origin = urlsplit(ORIGIN)
    aliases = {"/" + dest: clean_path(src) for src, dest in PAGES.items()}
    aliases.update({old: new for old, new, _ in REDIRECTS})
    url_to_ids = {}
    for src, html in built_pages.items():
        pub = clean_path(src)
        ids = set()
        for anchor in re.findall(r'\sid="([^"]+)"', html):
            if anchor in ids:
                errors.append(f"{pub}: duplicate id={anchor!r}")
            ids.add(anchor)
        url_to_ids[pub] = ids

    def check_link(pub, attr, ref):
        if not ref:
            return
        link = urlsplit(urljoin(ORIGIN + pub, ref))
        if link.scheme != origin.scheme or link.hostname != origin.hostname or link.port not in (None, 443):
            return
        path = unquote(link.path) or "/"
        target = aliases.get(path, path)
        if target + "/" in url_to_ids:
            target += "/"
        if target not in url_to_ids:
            if attr == "search result" or (path not in files and path + ".html" not in files):
                errors.append(f"{pub}: broken {attr} -> {ref}")
            return
        fragment = unquote(link.fragment)
        if fragment and fragment not in url_to_ids[target]:
            errors.append(f"{pub}: broken anchor {ref} in {attr} (missing id={fragment!r} on {target})")

    for src, html in built_pages.items():
        pub = clean_path(src)

        # 1. JSON-LD validation
        ld_blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
        if not ld_blocks:
            errors.append(f"{pub}: missing JSON-LD")
        for idx, raw in enumerate(ld_blocks, 1):
            try:
                obj = json.loads(raw)
                if "@context" not in obj or "@type" not in obj:
                    errors.append(f"{pub}: JSON-LD #{idx} missing @context or @type")
            except json.JSONDecodeError as e:
                errors.append(f"{pub}: invalid JSON-LD #{idx}: {e}")

        # 2. Internal href/src & anchor validation
        for attr, ref in re.findall(r'\s(href|src|action)="([^"]*)"', html):
            check_link(pub, attr, unescape(ref))

        # Check only the current index advertised by each language's homepage.
        if src in (EN_HOME, ZH_HOME):
            index = re.search(r'<meta name="search-index" content="(/assets/search-(?:en|zh)\.[0-9a-f]{8}\.json)"', html)
            if not index or index[1] not in files:
                errors.append(f"{pub}: missing search index")
            else:
                for row in json.loads((output_dir / index[1].lstrip("/")).read_bytes()):
                    check_link(pub, "search result", row["url"])

        # The external repository link is shared across all static footers.
        footer = html.partition('<footer class="site-footer">')[2].partition("</footer>")[0]
        if footer.count(f'href="{REPO_URL}"') != 1:
            errors.append(f"{pub}: expected one link to {REPO_URL} in the footer")

        # Check the actual head, including duplicate links and reciprocal translations.
        head = html.partition("</head>")[0]
        canonical = re.findall(r'<link rel="canonical" href="([^"]*)"', head)
        if canonical != [ORIGIN + pub]:
            errors.append(f"{pub}: expected one self-referencing canonical URL")
        versions = VERSIONS.get(src, {})
        if set(versions) != {"en", "zh-CN"} or versions.get(page_lang(src)) != src:
            errors.append(f"{pub}: missing language or self reference in VERSIONS")
        else:
            expected = {lang: ORIGIN + clean_path(target) for lang, target in versions.items()}
            expected["x-default"] = expected["en"]
            links = re.findall(r'<link rel="alternate" hreflang="([^"]+)" href="([^"]*)"', head)
            if len(links) != len(expected) or dict(links) != expected:
                errors.append(f"{pub}: missing, duplicate or incorrect hreflang links")
            for lang, target in versions.items():
                if target not in built_pages or VERSIONS.get(target) != versions or page_lang(target) != lang:
                    errors.append(f"{pub}: missing or nonreciprocal translation for {lang}")

        # 4. LASTMOD covers content updates. A source review has its own date.
        if src not in LASTMOD:
            errors.append(f"{pub}: missing explicit LASTMOD entry in scripts/build.py")
        elif any(label in footer for label in ("Content updated", "Official sources checked",
                                              "内容更新日期", "官方来源核对日期")):
            errors.extend(validate_page_dates(src, html, footer))
        else:
            # Older guides still use one date for both events.
            footer_m = re.search(r"(?:Facts checked:|事实核对日期：)\s*(\d{4}-\d{2}-\d{2})", footer)
            if footer_m and footer_m.group(1) != LASTMOD[src]:
                warnings.append(
                    f"{pub}: footer date {footer_m.group(1)} != LASTMOD {LASTMOD[src]}"
                )

    # 5. llms.txt coverage check (every public page should be indexed in src/llms.txt)
    llms_text = (SRC / "llms.txt").read_text(encoding="utf-8")
    llms_links = set(re.findall(r"\]\((https?://[^)\s]+)\)", llms_text))
    for link in sorted(llms_links):
        check_link("/llms.txt", "Markdown link", link)
    for src in PAGES:
        full_url = ORIGIN + clean_path(src)
        if full_url not in llms_links:
            errors.append(f"src/llms.txt: missing link to {full_url}")

    # 6. Promo freshness check
    notice = promo_notice(dt.datetime.now(dt.timezone.utc))
    if notice:
        warnings.append(notice)

    return errors, warnings


def write(output_dir, rel, text):
    dest = output_dir / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(text.encode("utf-8"))


def add_retained_assets(assets):
    for name, digest in RETAINED_ASSETS.items():
        src = SRC / "assets" / "retained" / name
        if src.is_symlink() or not src.is_file():
            sys.exit(f"ERROR: missing or invalid retained asset: {name}")
        data = src.read_bytes()
        if hashlib.sha256(data).hexdigest() != digest or not Path(name).stem.endswith("." + digest[:8]):
            sys.exit(f"ERROR: retained asset fingerprint mismatch: {name}")
        rel = "assets/" + name
        if rel in assets and assets[rel] != data:
            sys.exit(f"ERROR: conflicting bytes for immutable path: {rel}")
        assets[rel] = data


def build_into(output_dir):
    # Prepare immutable paths before touching the previous output directory.
    assets = {}
    asset_map = {}
    for asset in FINGERPRINTED_ASSETS:
        data = (SRC / asset).read_bytes()
        h = short_hash(data)
        p = Path(asset)
        hashed_rel = p.with_name(f"{p.stem}.{h}{p.suffix}").as_posix()
        assets[hashed_rel] = data
        asset_map["/" + asset] = "/" + hashed_rel

    # Generate fingerprinted standalone search indices for EN and ZH
    search_urls = {}
    for lang, home_src in (("en", EN_HOME), ("zh-CN", ZH_HOME)):
        idx_json = build_search_index_json(home_src, (SRC / home_src).read_text(encoding="utf-8"))
        idx_bytes = idx_json.encode("utf-8")
        slug = "zh" if lang == "zh-CN" else "en"
        rel = f"assets/search-{slug}.{short_hash(idx_bytes)}.json"
        assets[rel] = idx_bytes
        search_urls[lang] = "/" + rel

    add_retained_assets(assets)
    headers = build_headers(assets)
    for rel, data in assets.items():
        if rel in STATIC_ASSETS and (SRC / rel).read_bytes() != data:
            sys.exit(f"ERROR: conflicting bytes for immutable path: {rel}")
        dest = OUT / rel
        if dest.is_symlink() or (dest.exists() and (not dest.is_file() or dest.read_bytes() != data)):
            sys.exit(f"ERROR: conflicting bytes at {dest}, leaving dist untouched")

    for rel, data in assets.items():
        dest = output_dir / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)

    # Transform and write HTML pages
    built_pages = {}
    for src, dest in PAGES.items():
        raw = (SRC / src).read_text(encoding="utf-8")
        rendered = transform_page(src, raw, asset_map, search_urls[page_lang(src)])
        built_pages[src] = rendered
        write(output_dir, dest, rendered)

    # Copy non-fingerprinted static assets
    for asset in STATIC_ASSETS:
        (output_dir / asset).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(SRC / asset, output_dir / asset)

    write(output_dir, EN_HOME, LEGACY_EN_HOME)
    write(output_dir, "_redirects", "".join("%s %s %d\n" % r for r in REDIRECTS))
    write(output_dir, "_headers", headers)
    write(output_dir, "404.html", not_found_html(asset_map["/assets/site.css"]))
    write(output_dir, "robots.txt", "User-agent: *\nAllow: /\n\nSitemap: %s/sitemap.xml\n" % ORIGIN)
    write(output_dir, "sitemap.xml", sitemap())
    write(output_dir, "llms-full.txt", build_llms_full(built_pages))

    errors, warnings = validate_build(built_pages, output_dir)
    for w in warnings:
        print(f"WARNING: {w}", file=sys.stderr)
    if errors:
        for e in errors:
            print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)
    return len(built_pages)


def main():
    if OUT.is_symlink() or (OUT.exists() and not OUT.is_dir()):
        sys.exit(f"ERROR: expected a regular output directory at {OUT}")

    # Keep both renames on one filesystem. Manage cleanup explicitly so a failed
    # rollback can never delete the only copy of the previous build.
    work = Path(tempfile.mkdtemp(prefix=f".{OUT.name}-", dir=OUT.parent))
    staged, previous = work / "new", work / "previous"
    published = False
    try:
        page_count = build_into(staged)
        if OUT.exists():
            OUT.rename(previous)
        staged.rename(OUT)
        published = True
    finally:
        if not published and previous.exists():
            try:
                previous.rename(OUT)
            except OSError as exc:
                raise RuntimeError(f"Cannot restore {OUT}. Previous build preserved at {previous}") from exc
        shutil.rmtree(work)

    for f in sorted(OUT.rglob("*")):
        if f.is_file():
            print(f.relative_to(OUT))
    print(f"Build OK: {page_count} pages validated, 0 errors.", file=sys.stderr)


if __name__ == "__main__":
    main()
