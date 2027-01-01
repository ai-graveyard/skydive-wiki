#!/usr/bin/env python3
"""Skydive Wiki AEO monitor. Standard library only.

Commands
  site     Snapshot what crawlers get from skydive.wiki (no API keys needed).
  ask      Send the prompt panel to AI engines; record answers and citations.
  manual   Create today's hand-check sheet for engines without an API,
           plus the weekly dashboard sheet (Cloudflare, GSC, Bing numbers).
  report   Aggregate everything in the data directory into a Markdown report.

API keys are read from the environment only and never written to disk:
  OPENAI_API_KEY, PERPLEXITY_API_KEY, GEMINI_API_KEY
Model overrides: OPENAI_MODEL, PERPLEXITY_MODEL, GEMINI_MODEL.

30-day schedule: run `site`, `ask`, `manual` on day 0, 7, 14, 21 and 28,
then `report`. Day 0 must be captured before the optimized site is deployed.

Examples
  python3 monitor.py site
  python3 monitor.py ask --engines openai,perplexity,gemini --samples 3
  python3 monitor.py --data /tmp/aeo-test ask --mock      # offline pipeline test
  python3 monitor.py --data /tmp/aeo-test report --mock  # simulated API report
  python3 monitor.py manual --engines doubao,kimi,yuanbao
  python3 monitor.py report
"""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
import datetime as dt
import hashlib
import html
import importlib.util
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SITE = "https://skydive.wiki"
OWN_DOMAINS = ("skydive.wiki",)
OWN_NAMES = ("skydive.wiki", "skydive wiki")
# An answer that uses these words without mentioning ChatGPT/OpenAI is
# probably about skydiving or the unrelated skydive.com agent platform.
# Note: keep "free fall" (with space) rather than "freefall", which is the name
# of the popular open-source Skydive alternative (walidboulanouar/freefall).
CONFUSION_TERMS = ("parachut", "free fall", "dropzone", "drop zone",
                   "跳伞", "降落伞", "skydive.com", "getskydive")
BROWSER_UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")
AI_UAS = {
    "GPTBot": "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; GPTBot/1.2; +https://openai.com/gptbot",
    "OAI-SearchBot": "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; OAI-SearchBot/1.0; +https://openai.com/searchbot",
    "ChatGPT-User": "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; ChatGPT-User/1.0; +https://openai.com/bot",
    "PerplexityBot": "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; PerplexityBot/1.0; +https://perplexity.ai/perplexitybot",
    "Perplexity-User": "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; Perplexity-User/1.0; +https://perplexity.ai/perplexity-user",
    "ClaudeBot": "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; ClaudeBot/1.0; +claudebot@anthropic.com",
    "Googlebot": "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)",
    "bingbot": "Mozilla/5.0 (compatible; bingbot/2.0; +http://www.bing.com/bingbot.htm)",
    "Bytespider": "Mozilla/5.0 (compatible; Bytespider; spider-feedback@bytedance.com)",
    "Baiduspider": "Mozilla/5.0 (compatible; Baiduspider/2.0; +http://www.baidu.com/search/spider.html)",
}
def _load_public_pages():
    build_py = ROOT.parent / "scripts" / "build.py"
    if build_py.is_file():
        spec = importlib.util.spec_from_file_location("_skydive_build", build_py)
        if spec and spec.loader:
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            if hasattr(mod, "PUBLIC_PAGES"):
                return list(mod.PUBLIC_PAGES)
    return [
        "/",
        "/zh/",
        "/en/cases/first-launch",
        "/zh/cases/first-launch",
        "/en/cases/missing-from-sidebar",
        "/zh/cases/missing-from-sidebar",
        "/en/cases/usage-and-credits",
        "/zh/cases/usage-and-credits",
        "/en/cases/show-me-where",
        "/zh/cases/show-me-where",
        "/en/cases/custom-instructions",
        "/zh/cases/custom-instructions",
        "/en/cases/safety-and-privacy",
        "/zh/cases/safety-and-privacy",
        "/en/cases/cross-app-research",
        "/zh/cases/cross-app-research",
        "/en/cases/organize-downloads",
        "/zh/cases/organize-downloads",
        "/en/cases/plan-your-week",
        "/zh/cases/plan-your-week",
        "/en/cases/draft-an-email",
        "/zh/cases/draft-an-email",
        "/en/cases/edit-a-slide-chart",
        "/zh/cases/edit-a-slide-chart",
        "/en/open-source-alternatives",
        "/zh/open-source-alternatives",
        "/en/voice-control",
        "/zh/voice-control",
    ]


PAGES = _load_public_pages()
REDIRECTS = {
    "http_to_https": ("http://skydive.wiki/", "https://skydive.wiki/"),
    "www_to_apex": ("https://www.skydive.wiki/", "https://skydive.wiki/"),
    "http_www_to_apex": ("http://www.skydive.wiki/", "https://skydive.wiki/"),
    "legacy_en": ("https://skydive.wiki/en/", "https://skydive.wiki/"),
}
MANUAL_FIELDS = ["date", "engine", "prompt_id", "prompt", "mentioned", "cited",
                 "cited_urls", "accurate", "confused", "screenshot", "notes"]
DASHBOARD_FIELDS = ["week_start", "source", "metric", "value", "notes"]
DASHBOARD_HINTS = [
    ("cloudflare_ai_crawl", "requests:GPTBot"), ("cloudflare_ai_crawl", "requests:OAI-SearchBot"),
    ("cloudflare_ai_crawl", "requests:ChatGPT-User"), ("cloudflare_ai_crawl", "requests:PerplexityBot"),
    ("cloudflare_ai_crawl", "requests:Perplexity-User"), ("cloudflare_ai_crawl", "requests:Google"),
    ("cloudflare_web_analytics", "visits:chatgpt.com"), ("cloudflare_web_analytics", "visits:perplexity.ai"),
    ("cloudflare_web_analytics", "visits:gemini.google.com"), ("cloudflare_web_analytics", "visits:copilot.microsoft.com"),
    ("google_search_console", "impressions"), ("google_search_console", "clicks"),
    ("google_search_console", "indexed_pages"), ("bing_webmaster", "impressions"),
    ("bing_webmaster", "clicks"), ("bing_webmaster", "indexed_pages"),
]


# ---------- HTTP ----------

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def fetch(url, ua=BROWSER_UA, follow=True, timeout=30, retries=3):
    opener = urllib.request.build_opener() if follow else urllib.request.build_opener(_NoRedirect)
    for attempt in range(retries):
        req = urllib.request.Request(url, headers={"User-Agent": ua})
        try:
            with opener.open(req, timeout=timeout) as r:
                return {"status": r.status, "url": r.geturl(), "headers": dict(r.headers), "body": r.read()}
        except urllib.error.HTTPError as e:
            return {"status": e.code, "url": url, "headers": dict(e.headers), "body": e.read()}
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            error = str(e)
            time.sleep(2 * (attempt + 1))
    return {"status": None, "url": url, "headers": {}, "body": b"", "error": error}


class _APIError(RuntimeError):
    """Only safe diagnostics for the answer log, never response or request text."""


def post_json(url, body, headers, retries=3, timeout=180):
    data = json.dumps(body).encode()
    # Authenticated API calls must never forward headers to a redirect target.
    opener = urllib.request.build_opener(_NoRedirect)
    last = None
    for attempt in range(retries):
        req = urllib.request.Request(url, data=data, method="POST",
                                     headers={"Content-Type": "application/json", **headers})
        try:
            with opener.open(req, timeout=timeout) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            # A provider may echo credentials in the response body or reason.
            e.close()
            last = f"HTTP {e.code}"
            if e.code not in (408, 409, 429) and e.code < 500:
                break
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            last = type(e).__name__
        time.sleep(5 * (attempt + 1))
    raise _APIError(last)


# ---------- site snapshot ----------

def _first(pattern, text):
    m = re.search(pattern, text, re.I | re.S)
    return html.unescape(re.sub(r"\s+", " ", m.group(1)).strip()) if m else None


def page_facts(body):
    text = body.decode("utf-8", "replace")
    h1 = _first(r"<h1[^>]*>(.*?)</h1>", text)
    ld = re.findall(r'<script type="application/ld\+json">(.*?)</script>', text, re.S)
    return {
        "title": _first(r"<title>(.*?)</title>", text),
        "description": _first(r'<meta\s+name="description"\s+content="([^"]*)"', text),
        "canonical": _first(r'<link\s+rel="canonical"\s+href="([^"]*)"', text),
        "h1": re.sub(r"<[^>]+>", " ", h1).replace("  ", " ").strip() if h1 else None,
        "ld_types": sorted(set(re.findall(r'"@type"\s*:\s*"([^"]+)"', " ".join(ld)))),
        "og_image": 'property="og:image"' in text,
        "date_modified": "dateModified" in text,
        "bytes": len(body),
    }


def cmd_site(args):
    snap = {"date": args.date, "taken_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
            "pages": {}, "redirects": {}, "files": {}, "ai_access": {}}
    for path in PAGES:
        r = fetch(SITE + path)
        snap["pages"][path] = {"status": r["status"], **(page_facts(r["body"]) if r["status"] == 200 else {})}
    for name, (src, want) in REDIRECTS.items():
        r = fetch(src, follow=False)
        loc = r["headers"].get("Location") or r["headers"].get("location")
        if loc:
            loc = urllib.parse.urljoin(src, loc)
        snap["redirects"][name] = {"from": src, "status": r["status"], "location": loc,
                                   "ok": r["status"] in (301, 308) and loc == want}
    robots = fetch(SITE + "/robots.txt")
    snap["files"]["robots.txt"] = {"status": robots["status"],
                                   "text": robots["body"].decode("utf-8", "replace")[:4000]}
    sitemap = fetch(SITE + "/sitemap.xml")
    snap["files"]["sitemap.xml"] = {"status": sitemap["status"],
                                    "urls": re.findall(r"<loc>(.*?)</loc>", sitemap["body"].decode("utf-8", "replace"))}
    llms = fetch(SITE + "/llms.txt")
    snap["files"]["llms.txt"] = {"status": llms["status"],
                                 "is_text": "text/plain" in (llms["headers"].get("Content-Type") or "")}
    llms_full = fetch(SITE + "/llms-full.txt")
    snap["files"]["llms-full.txt"] = {"status": llms_full["status"],
                                      "is_text": "text/plain" in (llms_full["headers"].get("Content-Type") or ""),
                                      "bytes": len(llms_full["body"])}
    for name, ua in AI_UAS.items():
        r = fetch(SITE + "/", ua=ua)
        snap["ai_access"][name] = r["status"]
    out = Path(args.data) / "site" / f"{args.date}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(snap, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    blocked = [k for k, v in snap["ai_access"].items() if v != 200]
    bad = [k for k, v in snap["redirects"].items() if not v["ok"]]
    print(f"site snapshot -> {out}")
    print(f"  home title: {snap['pages']['/'].get('title')}")
    print(f"  redirects not ok: {', '.join(bad) or 'none'}")
    print(f"  AI crawlers not getting 200: {', '.join(blocked) or 'none'}")
    print(f"  llms.txt: {snap['files']['llms.txt']['status']} | llms-full.txt: {snap['files']['llms-full.txt']['status']}")


# ---------- engines ----------

def _key(name):
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"{name} is not set")
    return value


def _cite(url, title, kind):
    host = (urllib.parse.urlsplit(url or "").hostname or "").lower()
    # Gemini returns redirect URLs and puts the source domain in the title.
    if "vertexaisearch.cloud.google.com" in host and title and re.fullmatch(r"[\w.-]+\.[a-z]{2,}", title.strip(), re.I):
        host = title.strip().lower()
    return {"url": url, "title": title, "domain": host.removeprefix("www."), "kind": kind}


def ask_openai(prompt, mock):
    model = os.environ.get("OPENAI_MODEL", "gpt-5-mini")
    body = {"model": model, "input": prompt, "tools": [{"type": "web_search"}],
            "include": ["web_search_call.action.sources"]}
    raw = _mock("openai", prompt) if mock else post_json(
        "https://api.openai.com/v1/responses", body, {"Authorization": f"Bearer {_key('OPENAI_API_KEY')}"})
    texts, cites, searched = [], [], False
    for item in raw.get("output") or []:
        if item.get("type") == "web_search_call":
            searched = True
            for s in (item.get("action") or {}).get("sources") or []:
                cites.append(_cite(s.get("url"), s.get("title"), "consulted"))
        elif item.get("type") == "message":
            for c in item.get("content") or []:
                if c.get("type") == "output_text":
                    texts.append(c.get("text") or "")
                    for a in c.get("annotations") or []:
                        if a.get("type") == "url_citation":
                            cites.append(_cite(a.get("url"), a.get("title"), "shown"))
    return {"model": raw.get("model", model), "text": "\n".join(texts), "citations": cites, "searched": searched}


def ask_perplexity(prompt, mock):
    model = os.environ.get("PERPLEXITY_MODEL", "sonar")
    body = {"model": model, "messages": [{"role": "user", "content": prompt}]}
    raw = _mock("perplexity", prompt) if mock else post_json(
        "https://api.perplexity.ai/chat/completions", body, {"Authorization": f"Bearer {_key('PERPLEXITY_API_KEY')}"})
    text = ((raw.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
    results = raw.get("search_results") or []
    cites = [_cite(u, None, "shown") for u in raw.get("citations") or []]
    kind = "consulted" if cites else "shown"
    cites += [_cite(r.get("url"), r.get("title"), kind) for r in results]
    return {"model": raw.get("model", model), "text": text, "citations": cites, "searched": bool(cites)}


def ask_gemini(prompt, mock):
    model = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
    body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}], "tools": [{"google_search": {}}]}
    raw = _mock("gemini", prompt) if mock else post_json(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        body, {"x-goog-api-key": _key("GEMINI_API_KEY")})
    cand = (raw.get("candidates") or [{}])[0]
    text = "".join(p.get("text") or "" for p in (cand.get("content") or {}).get("parts") or [])
    meta = cand.get("groundingMetadata") or {}
    cites = [_cite((c.get("web") or {}).get("uri"), (c.get("web") or {}).get("title"), "shown")
             for c in meta.get("groundingChunks") or []]
    return {"model": raw.get("modelVersion", model), "text": text, "citations": cites,
            "searched": bool(meta.get("webSearchQueries") or cites)}


ENGINES = {"openai": (ask_openai, "OPENAI_API_KEY"),
           "perplexity": (ask_perplexity, "PERPLEXITY_API_KEY"),
           "gemini": (ask_gemini, "GEMINI_API_KEY")}


def _mock(engine, prompt):
    """Provider-shaped fake payloads so `--mock` exercises the real parsers."""
    h = int(hashlib.sha256((engine + prompt + str(time.time_ns())).encode()).hexdigest(), 16)
    urls = ["https://help.openai.com/en/articles/20001745-using-skydive-on-your-mac",
            "https://flaviocopes.com/skydive/"]
    if h % 3 == 0:
        urls.append("https://skydive.wiki/en/cases/edit-a-slide-chart")
    text = ("Skydive is a feature of the ChatGPT desktop app for Mac and Windows (Windows 10/11) that sees your screen. "
            "Press Esc twice or select Stop. Included with Pro and Business Premium, plus a Holiday Promo giving Plus 1 hour/week free.")
    if h % 5 == 0:
        text = "Skydiving means jumping with a parachute from a plane."
    if engine == "openai":
        return {"model": "mock", "output": [
            {"type": "web_search_call", "action": {"sources": [{"url": u} for u in urls]}},
            {"type": "message", "content": [{"type": "output_text", "text": text, "annotations": [
                {"type": "url_citation", "url": u + "?utm_source=openai", "title": u} for u in urls[::2]]}]}]}
    if engine == "perplexity":
        return {"model": "mock", "choices": [{"message": {"content": text}}],
                "search_results": [{"url": u, "title": u} for u in urls]}
    return {"modelVersion": "mock", "candidates": [{"content": {"parts": [{"text": text}]}, "groundingMetadata": {
        "webSearchQueries": [prompt],
        "groundingChunks": [{"web": {"uri": "https://vertexaisearch.cloud.google.com/grounding-api-redirect/x",
                                     "title": urllib.parse.urlsplit(u).hostname}} for u in urls]}}]}


def evaluate(prompt, text, cites, asked_at=None):
    # Time-sensitive answers are graded against the actual observation time,
    # not the report date or the (possibly backdated) run label.
    low = text.lower()

    def own(c):
        return any(c["domain"] == d or c["domain"].endswith("." + d) for d in OWN_DOMAINS)

    groups = prompt.get("expect") or []
    forbid = prompt.get("forbid") or []
    known_phase = True
    if prompt.get("promo_cutoff"):
        try:
            when = dt.datetime.fromisoformat(asked_at) if isinstance(asked_at, str) else asked_at
            if not isinstance(when, dt.datetime) or when.utcoffset() is None:
                raise ValueError("missing timezone-aware asked_at")
            cutoff = dt.datetime.fromisoformat(prompt["promo_cutoff"])
            if when >= cutoff:
                groups = prompt["expect_after"]
                forbid = prompt.get("forbid_after") or []
        except (TypeError, ValueError):
            # Legacy records without an absolute observation timestamp are
            # deliberately ungraded; guessing from a date can cross the cutoff.
            known_phase = False
    accurate = None
    if known_phase and (groups or forbid):
        ok_expect = all(any(a.lower() in low for a in g) for g in groups) if groups else True
        ok_forbid = not any(bad.lower() in low for bad in forbid)
        accurate = ok_expect and ok_forbid
    return {
        "cited": any(own(c) for c in cites if c["kind"] == "shown"),
        "consulted": any(own(c) for c in cites),
        "mentioned": any(n in low for n in OWN_NAMES),
        "accurate": accurate,
        "confused": any(t in low for t in CONFUSION_TERMS) and not ("chatgpt" in low or "openai" in low),
    }


def load_prompts(selection):
    prompts = json.loads((ROOT / "prompts.json").read_text(encoding="utf-8"))
    if selection and selection != "all":
        wanted = set(selection.split(","))
        prompts = [p for p in prompts if p["id"] in wanted or p["lang"] in wanted]
    return prompts


def is_mock_record(rec):
    """Return True/False for known mock/live records, None for ambiguous legacy failures."""
    marker = rec.get("mock")
    if isinstance(marker, bool):
        return marker
    model = rec.get("model")
    if model:
        return model == "mock"
    return None


def _has_answer(rec):
    return isinstance(rec.get("text"), str) and bool(rec["text"].strip())


def _reportable(rec):
    """Check the fields consumed by the per-engine, citation and question tables."""
    if rec.get("error"):
        return True
    scores = rec.get("eval")
    citations = rec.get("citations")
    return (
        isinstance(rec.get("prompt_id"), str) and isinstance(rec.get("prompt"), str)
        and isinstance(rec.get("searched"), bool)
        and isinstance(scores, dict) and isinstance(scores.get("accurate"), (bool, type(None)))
        and all(isinstance(scores.get(k), bool) for k in ("cited", "consulted", "mentioned", "confused"))
        and isinstance(citations, list)
        and all(isinstance(c, dict) and isinstance(c.get("domain"), str)
                and isinstance(c.get("kind"), str) for c in citations)
    )


def _answer_rows(path, validate, *, mock, skipped=None):
    # Split only at physical line endings. Unicode separators such as U+2028
    # are valid inside JSON strings, and a truncated UTF-8 tail can be skipped.
    with path.open("rb") as f:
        for number, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                rec = json.loads(line.decode("utf-8"))
                if not isinstance(rec, dict):
                    raise ValueError
                # Keep known simulations out of live diagnostics, and vice versa.
                if is_mock_record(rec) != mock:
                    continue
                if not isinstance(rec.get("engine"), str):
                    raise ValueError
                # Some legacy records omit text entirely. An explicitly empty
                # answer is a failed attempt even when an old client saved error=null.
                if not rec.get("error") and "text" in rec and not _has_answer(rec):
                    rec.update(error="Empty answer", eval=None)
                rec.setdefault("error", None)
                if not validate(rec):
                    raise ValueError
            except ValueError:
                # No exception text or provider payload in diagnostics.
                location = f"{path.name}:{number}"
                print(f"Skipping invalid answer at {location}", file=sys.stderr)
                if skipped is not None:
                    skipped.append(location)
                continue
            yield rec


def cmd_ask(args):
    prompts = load_prompts(args.prompts)
    engines = []
    for name in args.engines.split(","):
        fn, env = ENGINES[name]
        if not args.mock and not os.environ.get(env):
            print(f"skip {name}: {env} is not set", file=sys.stderr)
            continue
        engines.append((name, fn))
    if not engines:
        sys.exit("no engine to run")
    out = Path(args.data) / "answers" / f"{args.date}.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)

    completed = set()
    if args.resume and out.exists():
        def has_sample(rec):
            if not isinstance(rec.get("prompt_id"), str) or type(rec.get("sample")) is not int:
                return False
            # Older model-only logs may predate the report fields. Modern
            # successes should count as complete only if the report can use them.
            return not isinstance(rec.get("mock"), bool) or (rec.get("date") == args.date and _reportable(rec))

        for rec in _answer_rows(out, has_sample, mock=args.mock):
            if not rec["error"]:
                completed.add((rec["engine"], rec["prompt_id"], rec["sample"]))

    tasks = []
    for p in prompts:
        for name, fn in engines:
            for sample in range(1, args.samples + 1):
                if (name, p["id"], sample) in completed:
                    continue
                tasks.append((p, name, fn, sample))

    total = len(tasks)
    if completed:
        print(f"resume: skipping {len(completed)} completed records, {total} remaining", flush=True)
    if not total:
        print(f"answers -> {out} (nothing to run)")
        return

    engine_locks = {name: threading.Lock() for name, _ in engines}
    engine_last = {name: 0.0 for name, _ in engines}
    write_lock = threading.Lock()
    done = errors = 0

    def run_one(task):
        p, name, fn, sample = task
        with engine_locks[name]:
            if not args.mock and args.pause > 0:
                wait = args.pause - (time.monotonic() - engine_last[name])
                if wait > 0:
                    time.sleep(wait)
            started = time.time()
            rec = {"date": args.date, "engine": name, "prompt_id": p["id"], "lang": p["lang"],
                   "intent": p.get("intent"), "sample": sample, "prompt": p["prompt"], "mock": args.mock,
                   "asked_at": dt.datetime.now().astimezone().isoformat(timespec="seconds")}
            try:
                res = fn(p["prompt"], args.mock)
                if not _has_answer(res):
                    raise _APIError("Empty answer")
                res.setdefault("searched", bool(res["citations"]))
                rec.update(res, eval=evaluate(p, res["text"], res["citations"], rec["asked_at"]), error=None)
            except Exception as e:  # keep the run going; the error is recorded
                reason = str(e) if isinstance(e, _APIError) else type(e).__name__
                rec.update(model=None, text="", citations=[], searched=False, eval=None, error=reason)
            rec["latency_s"] = round(time.time() - started, 1)
            engine_last[name] = time.monotonic()
            return rec

    workers = max(1, min(args.concurrency, len(engines) if not args.mock else args.concurrency))
    with out.open("a", encoding="utf-8", newline="\n") as f:
        # Preserve an unterminated last record, valid or not, before appending.
        if f.tell():
            with out.open("rb") as prior:
                prior.seek(-1, os.SEEK_END)
                if prior.read(1) != b"\n":
                    f.write("\n")
        if workers == 1:
            for task in tasks:
                rec = run_one(task)
                if rec["error"]:
                    errors += 1
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                f.flush()
                done += 1
                mark = "E" if rec["error"] else ("C" if rec["eval"]["cited"] else ".")
                print(f"[{done}/{total}] {rec['engine']:<10} {rec['prompt_id']:<16} #{rec['sample']} {mark}", flush=True)
        else:
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futs = [pool.submit(run_one, t) for t in tasks]
                for fut in as_completed(futs):
                    rec = fut.result()
                    with write_lock:
                        if rec["error"]:
                            errors += 1
                        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                        f.flush()
                        done += 1
                        mark = "E" if rec["error"] else ("C" if rec["eval"]["cited"] else ".")
                        print(f"[{done}/{total}] {rec['engine']:<10} {rec['prompt_id']:<16} #{rec['sample']} {mark}", flush=True)
    print(f"answers -> {out} ({errors} errors)")


# ---------- manual sheets ----------

def cmd_manual(args):
    base = Path(args.data) / "manual"
    base.mkdir(parents=True, exist_ok=True)
    sheet = base / f"{args.date}.csv"
    if sheet.exists() and not args.force:
        print(f"keep existing {sheet} (use --force to recreate)")
    else:
        prompts = [p for p in load_prompts("all") if p.get("manual")]
        with sheet.open("w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=MANUAL_FIELDS)
            w.writeheader()
            for engine in args.engines.split(","):
                for p in prompts:
                    w.writerow({"date": args.date, "engine": engine, "prompt_id": p["id"], "prompt": p["prompt"]})
        print(f"hand-check sheet -> {sheet}  (fill Y/N; leave blank if not checked)")
    dash = Path(args.data) / "dashboard.csv"
    week = args.date
    rows = []
    if dash.exists():
        with dash.open(encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))
    if not any(r["week_start"] == week for r in rows):
        rows += [{"week_start": week, "source": s, "metric": m, "value": "", "notes": ""} for s, m in DASHBOARD_HINTS]
        with dash.open("w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=DASHBOARD_FIELDS)
            w.writeheader()
            w.writerows(rows)
        print(f"dashboard rows for {week} -> {dash}")


# ---------- report ----------

def _pct(n, d):
    return "–" if not d else f"{100 * n / d:.0f}%"


def _load_answers(data, mock=False, *, for_report=False, skipped=None):
    # Older logs can support historical regrading without every dashboard field.
    def valid(rec):
        return isinstance(rec.get("date"), str) and (not for_report or _reportable(rec))

    runs = defaultdict(list)
    time_sensitive = {p["id"]: p for p in load_prompts("all") if p.get("promo_cutoff")}
    for path in sorted((data / "answers").glob("*.jsonl")):
        for rec in _answer_rows(path, valid, mock=mock, skipped=skipped):
            # Regrade only time-sensitive answers for this view; the raw
            # JSONL and the original observation stay unchanged.
            if not rec["error"] and isinstance(rec.get("eval"), dict):
                rec["eval"].setdefault("accurate", None)
                pid = rec.get("prompt_id")
                if isinstance(pid, str) and pid in time_sensitive:
                    rec["eval"]["accurate"] = evaluate(
                        time_sensitive[pid], rec.get("text", ""), [], rec.get("asked_at"))["accurate"]
            runs[rec["date"]].append(rec)
    return dict(sorted(runs.items()))


def _yes(v):
    return (v or "").strip().upper() in ("Y", "YES", "是", "1")


def cmd_report(args):
    data = Path(args.data)
    mock = getattr(args, "mock", False)
    skipped = []
    runs = _load_answers(data, mock=mock, for_report=True, skipped=skipped)
    label = "（模拟 API 数据，不代表线上表现）" if mock else "（真实 API 数据，不含模拟记录）"
    lines = [f"# Skydive Wiki AEO 监控报告（生成于 {args.date}）", "", label, ""]
    if skipped:
        lines += [f"> 读取日志时跳过了 {len(skipped)} 条损坏的回答记录。文件名和行号见命令行提示。", ""]
    lines += ["自动检查是关键词启发式，“准确”“疑似混淆”需要抽样人工复核。“展示引用”指用户在回答里能看到的来源链接；"
              "“检索到”还包括模型查过但没展示的来源。", ""]

    lines += ["Plus 限时优惠按每条回答的实际观测时间判断；没有可靠时区时间戳的历史回答不计入准确率；无法辨别真实或模拟来源的旧记录不纳入 API 统计。", ""]
    lines += ["## AI 回答（模拟 API）" if mock else "## AI 回答（API）", ""]
    if not runs:
        lines += ["还没有模拟 API 数据。" if mock else "还没有真实 API 数据。", ""]
    else:
        lines += ["| 日期 | 引擎 | 有效回答 | 联网搜索 | 展示引用本站 | 检索到本站 | 提及本站 | 关键事实正确 | 疑似混淆 | 失败 |",
                  "|---|---|---|---|---|---|---|---|---|---|"]
        for date, recs in runs.items():
            for engine in sorted({r["engine"] for r in recs}):
                rs = [r for r in recs if r["engine"] == engine]
                ok = [r for r in rs if not r["error"]]
                acc = [r for r in ok if r["eval"]["accurate"] is not None]
                lines.append("| {} | {} | {} | {} | {} | {} | {} | {} | {} | {} |".format(
                    date, engine, len(ok), _pct(sum(r["searched"] for r in ok), len(ok)),
                    _pct(sum(r["eval"]["cited"] for r in ok), len(ok)),
                    _pct(sum(r["eval"]["consulted"] for r in ok), len(ok)),
                    _pct(sum(r["eval"]["mentioned"] for r in ok), len(ok)),
                    _pct(sum(r["eval"]["accurate"] for r in acc), len(acc)),
                    _pct(sum(r["eval"]["confused"] for r in ok), len(ok)),
                    len(rs) - len(ok)))
        lines.append("")

        if len(runs) >= 2:
            prev_date, prev = list(runs.items())[-2]
            latest_date, latest = list(runs.items())[-1]
            lines += [f"### 趋势对比（{prev_date} → {latest_date}）", "",
                      "| 引擎 | 展示引用变化 | 关键事实正确变化 |", "|---|---|---|"]
            all_engines = sorted({r["engine"] for r in prev + latest})
            for eng in all_engines:
                def _rate(recs, key, only_non_none=False):
                    ok_r = [r for r in recs if r["engine"] == eng and not r["error"]]
                    if only_non_none:
                        ok_r = [r for r in ok_r if r["eval"][key] is not None]
                    return None if not ok_r else 100.0 * sum(r["eval"][key] for r in ok_r) / len(ok_r)

                def _delta(a, b):
                    if a is None or b is None:
                        return "–"
                    diff = b - a
                    sign = "+" if diff > 0 else ""
                    return f"{a:.0f}% → {b:.0f}% ({sign}{diff:.0f}pp)"

                lines.append(f"| {eng} | {_delta(_rate(prev, 'cited'), _rate(latest, 'cited'))} | "
                             f"{_delta(_rate(prev, 'accurate', True), _rate(latest, 'accurate', True))} |")
            lines.append("")

        latest_date, latest = list(runs.items())[-1]
        ok = [r for r in latest if not r["error"]]
        domains = Counter()
        for r in ok:
            for d in {c["domain"] for c in r["citations"] if c["kind"] == "shown" and c["domain"]}:
                domains[d] += 1
        lines += [f"### 最近一次（{latest_date}）最常被展示引用的域名", "",
                  "| 域名 | 出现在多少条回答里 | 占比 |", "|---|---|---|"]
        for d, n in domains.most_common(15):
            star = " ← 本站" if d in OWN_DOMAINS else ""
            lines.append(f"| {d}{star} | {n} | {_pct(n, len(ok))} |")
        lines.append("")

        engines = sorted({r["engine"] for r in ok})
        lines += [f"### 最近一次（{latest_date}）逐题结果", "",
                  "格式：展示引用本站次数 / 样本数，后面的 ✗ 表示关键事实没答对的次数，? 表示疑似混淆次数。", "",
                  "| 问题 | " + " | ".join(engines) + " |", "|---|" + "---|" * len(engines)]
        by_prompt = defaultdict(list)
        for r in ok:
            by_prompt[r["prompt_id"]].append(r)
        for pid, rs in by_prompt.items():
            cells = []
            for e in engines:
                er = [r for r in rs if r["engine"] == e]
                cell = f"{sum(r['eval']['cited'] for r in er)}/{len(er)}" if er else "–"
                wrong = sum(1 for r in er if r["eval"]["accurate"] is False)
                conf = sum(r["eval"]["confused"] for r in er)
                cell += (f" ✗{wrong}" if wrong else "") + (f" ?{conf}" if conf else "")
                cells.append(cell)
            lines.append(f"| `{pid}` {rs[0]['prompt']} | " + " | ".join(cells) + " |")
        lines.append("")

    lines += ["## 国内引擎（人工抽查）", ""]
    sheets = sorted((data / "manual").glob("*.csv")) if (data / "manual").exists() else []
    filled = []
    for s in sheets:
        with s.open(encoding="utf-8-sig") as f:
            filled += [r for r in csv.DictReader(f) if any((r.get(k) or "").strip() for k in ("mentioned", "cited", "accurate"))]
    if not filled:
        lines += ["还没有填写的人工记录。", ""]
    else:
        lines += ["| 日期 | 引擎 | 已查 | 提及本站 | 引用本站 | 正确 | 混淆 |", "|---|---|---|---|---|---|---|"]
        groups = defaultdict(list)
        for r in filled:
            groups[(r["date"], r["engine"])].append(r)
        for (date, engine), rs in sorted(groups.items()):
            lines.append(f"| {date} | {engine} | {len(rs)} | {sum(_yes(r['mentioned']) for r in rs)} | "
                         f"{sum(_yes(r['cited']) for r in rs)} | {sum(_yes(r['accurate']) for r in rs)} | "
                         f"{sum(_yes(r['confused']) for r in rs)} |")
        lines.append("")

    lines += ["## 后台数据（Cloudflare / Search Console / Bing）", ""]
    dash = data / "dashboard.csv"
    rows = []
    if dash.exists():
        with dash.open(encoding="utf-8-sig") as f:
            rows = [r for r in csv.DictReader(f) if (r.get("value") or "").strip()]
    if not rows:
        lines += ["还没有填写的后台数据。", ""]
    else:
        weeks = sorted({r["week_start"] for r in rows})
        metrics = sorted({(r["source"], r["metric"]) for r in rows})
        table = {(r["week_start"], r["source"], r["metric"]): r["value"] for r in rows}
        lines += ["| 来源 | 指标 | " + " | ".join(weeks) + " |", "|---|---|" + "---|" * len(weeks)]
        for s, m in metrics:
            lines.append(f"| {s} | {m} | " + " | ".join(table.get((w, s, m), "") for w in weeks) + " |")
        lines.append("")

    lines += ["## 站点状态快照", ""]
    snaps = sorted((data / "site").glob("*.json")) if (data / "site").exists() else []
    if not snaps:
        lines += ["还没有快照。", ""]
    else:
        lines += ["| 日期 | 首页标题 | http→https | www→主域 | 案例页结构化数据 | og:image | llms.txt | llms-full.txt | AI 爬虫非 200 |",
                  "|---|---|---|---|---|---|---|---|---|"]
        for s in snaps:
            snap = json.loads(s.read_text(encoding="utf-8"))
            home = snap["pages"].get("/", {})
            case = snap["pages"].get("/en/cases/edit-a-slide-chart", {})
            blocked = [k for k, v in snap["ai_access"].items() if v != 200]
            llms_full_status = (snap["files"].get("llms-full.txt") or {}).get("status", "–")
            title = (home.get("title") or "").replace("|", r"\|")
            lines.append("| {} | {} | {} | {} | {} | {} | {} | {} | {} |".format(
                snap["date"], title,
                "✓" if snap["redirects"]["http_to_https"]["ok"] else "✗",
                "✓" if snap["redirects"]["www_to_apex"]["ok"] else "✗",
                ", ".join(case.get("ld_types") or []) or "无",
                "✓" if home.get("og_image") else "✗",
                snap["files"]["llms.txt"]["status"], llms_full_status, ", ".join(blocked) or "无"))
        lines.append("")

    prefix = "report-mock" if mock else "report"
    out = Path(args.reports) / f"{prefix}-{args.date}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"report -> {out}")


def main():
    today = dt.date.today().isoformat()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default=str(ROOT / "data"), help="data directory")
    ap.add_argument("--date", default=today, help="run date label, YYYY-MM-DD (default: today)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("site", help="snapshot what crawlers get from the live site").set_defaults(fn=cmd_site)
    a = sub.add_parser("ask", help="ask the prompt panel to AI engines")
    a.add_argument("--engines", default="openai,perplexity,gemini")
    a.add_argument("--samples", type=int, default=3, help="answers per prompt per engine")
    a.add_argument("--prompts", default="all", help="all, en, zh, or comma-separated prompt ids")
    a.add_argument("--pause", type=float, default=1.0, help="seconds between API calls per engine")
    a.add_argument("--concurrency", type=int, default=3, help="max parallel engine workers")
    a.add_argument("--resume", action="store_true", help="skip prompt/engine/sample records already completed for this date")
    a.add_argument("--mock", action="store_true", help="offline test with fake provider payloads")
    a.set_defaults(fn=cmd_ask)
    m = sub.add_parser("manual", help="create hand-check and dashboard sheets")
    m.add_argument("--engines", default="doubao,kimi,yuanbao")
    m.add_argument("--force", action="store_true")
    m.set_defaults(fn=cmd_manual)
    r = sub.add_parser("report", help="write the Markdown report")
    r.add_argument("--reports", default=str(ROOT / "reports"))
    r.add_argument("--mock", action="store_true", help="report only simulated API answers, in a separate clearly labeled file")
    r.set_defaults(fn=cmd_report)
    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
