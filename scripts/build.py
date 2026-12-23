#!/usr/bin/env python3
"""Build the public upload folder for https://skydive.wiki from src/.

Usage: python3 scripts/build.py
Output: dist/ (wiped and rebuilt each run).

URL map (Cloudflare static assets, html_handling auto-trailing-slash):
  /                              English home   (source en/index.html)
  /zh/                           Chinese home
  /en/cases/<slug>, /zh/cases/<slug>
  /en/, /en, /en/index.html      301 -> /  (_redirects; en/index.html is a fallback stub)

Only standard library. Internal files (SOURCES.md, .DS_Store) are not copied.
"""
import json
from html import unescape
import posixpath
import re
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

ORIGIN = "https://skydive.wiki"
DEFAULT_LASTMOD = "2026-12-17"

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
OUT = ROOT / "dist"

EN_HOME = "en/index.html"
ZH_HOME = "zh/index.html"
EN_CASE = "en/cases/edit-a-slide-chart.html"
ZH_CASE = "zh/cases/edit-a-slide-chart.html"
EN_ALT = "en/open-source-alternatives.html"
ZH_ALT = "zh/open-source-alternatives.html"

# Keep sitemap dates tied to content edits, independent of rebuild time.
LASTMOD = {
    EN_HOME: "2026-12-23",
    ZH_HOME: "2026-12-23",
    "en/cases/usage-and-credits.html": "2026-12-23",
    "zh/cases/usage-and-credits.html": "2026-12-23",
    "en/cases/missing-from-sidebar.html": "2026-12-23",
    "zh/cases/missing-from-sidebar.html": "2026-12-23",
    EN_CASE: "2026-12-22",
    ZH_CASE: "2026-12-22",
    EN_ALT: "2026-12-22",
    ZH_ALT: "2026-12-22",
}

# source page in src/ -> file in dist/
PAGES = {
    EN_HOME: "index.html",
    ZH_HOME: "zh/index.html",
    EN_CASE: EN_CASE,
    ZH_CASE: ZH_CASE,
    EN_ALT: EN_ALT,
    ZH_ALT: ZH_ALT,
}
ASSETS = [
    "favicon.ico",
    "llms.txt",
    "assets/og-image.png",
    "assets/site.css",
    "assets/site.js",
    "assets/official/skydive-macos-dock-hover.jpg",
]

# source page -> language versions; x-default is always the English version
VERSIONS = {
    EN_HOME: {"en": EN_HOME, "zh-CN": ZH_HOME},
    ZH_HOME: {"en": EN_HOME, "zh-CN": ZH_HOME},
    EN_CASE: {"en": EN_CASE, "zh-CN": ZH_CASE},
    ZH_CASE: {"en": EN_CASE, "zh-CN": ZH_CASE},
    EN_ALT: {"en": EN_ALT, "zh-CN": ZH_ALT},
    ZH_ALT: {"en": EN_ALT, "zh-CN": ZH_ALT},
}

GUIDES = ["first-launch", "missing-from-sidebar", "usage-and-credits", "show-me-where"]
for slug in GUIDES:
    en, zh = f"en/cases/{slug}.html", f"zh/cases/{slug}.html"
    PAGES[en], PAGES[zh] = en, zh
    VERSIONS[en] = VERSIONS[zh] = {"en": en, "zh-CN": zh}

REDIRECTS = [
    ("/en/", "/", 301),
    ("/en", "/", 301),
    ("/en/index.html", "/", 301),
    ("/index.html", "/", 301),
]


def clean_path(site_path):
    """Source path -> public URL path."""
    if site_path in ("index.html", EN_HOME):
        return "/"
    if site_path.endswith("/index.html"):
        return "/" + site_path[: -len("index.html")]
    if site_path.endswith(".html"):
        return "/" + site_path[: -len(".html")]
    return "/" + site_path


def rewrite_ref(ref, page):
    if not ref or ref.startswith(("/", "#", "http://", "https://", "mailto:", "data:")):
        return ref
    path, hash_, frag = ref.partition("#")
    resolved = posixpath.normpath(posixpath.join(posixpath.dirname(page), path))
    return clean_path(resolved) + (hash_ + frag if hash_ else "")


def json_ld_script(data):
    payload = json.dumps(data, ensure_ascii=False).replace("<", r"\u003c")
    return '<script type="application/ld+json">' + payload + '</script>'


def page_lang(page):
    return "zh-CN" if page.startswith("zh/") else "en"


def build_head(page, html):
    versions = VERSIONS[page]
    url = ORIGIN + clean_path(page)
    lines = ['<link rel="canonical" href="%s" />' % url]
    for lang, target in versions.items():
        lines.append('<link rel="alternate" hreflang="%s" href="%s%s" />' % (lang, ORIGIN, clean_path(target)))
    lines.append('<link rel="alternate" hreflang="x-default" href="%s%s" />' % (ORIGIN, clean_path(versions["en"])))
    lines.append('<link rel="icon" href="/favicon.ico" />')
    if page in (EN_HOME, ZH_HOME):
        lines.append(json_ld_script({
            "@context": "https://schema.org",
            "@type": "WebSite",
            "name": "Skydive Wiki",
            "url": url,
            "inLanguage": page_lang(page),
            "dateModified": LASTMOD.get(page, DEFAULT_LASTMOD),
        }))
    else:
        title_m = re.search(r"<title>(.*?)</title>", html, re.S)
        desc_m = re.search(r'<meta name="description" content="([^"]*)"', html)
        webpage = {
            "@context": "https://schema.org",
            "@type": "WebPage",
            "url": url,
            "inLanguage": page_lang(page),
            "dateModified": LASTMOD.get(page, DEFAULT_LASTMOD),
        }
        if title_m:
            webpage["name"] = unescape(title_m.group(1).strip())
        if desc_m:
            webpage["description"] = unescape(desc_m.group(1).strip())
        lines.append(json_ld_script(webpage))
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
    payload = json.dumps(data, ensure_ascii=False).replace("<", r"\u003c")
    return '  <script type="application/ld+json">' + payload + '</script>\n'


def transform_page(page, html):
    html = re.sub(r'\n\s*<link rel="alternate" hreflang="[^"]+" href="[^"]*" />', "", html)
    indent = "  "
    head = "\n".join(indent + line for line in build_head(page, html))
    html = re.sub(r'(<meta name="description" content="[^"]*" />)', lambda m: m.group(1) + "\n" + head, html, count=1)
    if 'property="og:type"' in html:
        zh = page_lang(page) == "zh-CN"
        image_alt = (
            "Skydive Wiki 非官方中英文指南，介绍 ChatGPT Skydive 在 Mac 上的语音操控功能"
            if zh else "Skydive Wiki — unofficial bilingual guide to ChatGPT Skydive on Mac"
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
    html = re.sub(r'((?:href|src|action)=")([^"]*)(")', lambda m: m.group(1) + rewrite_ref(m.group(2), page) + m.group(3), html)
    html = re.sub(r'("url": ")([^"]*)(")', lambda m: m.group(1) + rewrite_ref(m.group(2), page) + m.group(3), html)
    return html.replace("</head>", breadcrumb_json(page, html) + "</head>", 1)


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


NOT_FOUND = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Page not found · 页面不存在 · Skydive Wiki (Unofficial)</title>
  <meta name="robots" content="noindex" />
  <meta name="theme-color" content="#ffffff" />
  <link rel="stylesheet" href="/assets/site.css" />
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
"""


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


def write(rel, text):
    dest = OUT / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(text, encoding="utf-8")


def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    for src, dest in PAGES.items():
        write(dest, transform_page(src, (SRC / src).read_text(encoding="utf-8")))
    for asset in ASSETS:
        (OUT / asset).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(SRC / asset, OUT / asset)
    write(EN_HOME, LEGACY_EN_HOME)
    write("_redirects", "".join("%s %s %d\n" % r for r in REDIRECTS))
    write("404.html", NOT_FOUND)
    write("robots.txt", "User-agent: *\nAllow: /\n\nSitemap: %s/sitemap.xml\n" % ORIGIN)
    write("sitemap.xml", sitemap())
    for f in sorted(OUT.rglob("*")):
        if f.is_file():
            print(f.relative_to(OUT))


if __name__ == "__main__":
    main()
