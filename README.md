# Skydive Wiki (Unofficial)

An unofficial, zero-dependency, bilingual (English / Simplified Chinese) guide to **ChatGPT Skydive** — OpenAI's Mac voice-control feature (not skydiving, and not affiliated with or endorsed by OpenAI).

本站是 **ChatGPT Skydive** 的非官方双语（英文 / 简体中文）静态指南，介绍 Mac 语音操控能力、权限、快捷键、用量、任务案例与第三方开源替代方案，与 OpenAI 无关联。

## Structure

- `src/` — Source HTML (EN & ZH), CSS, JS, `llms.txt`, and static assets (`src/assets/official/` holds provenance notes in `SOURCES.md`, which is excluded from `dist/`).
- `scripts/build.py` — Standard-library-only build script that generates `dist/` with canonical URLs, `hreflang`, Open Graph / Twitter metadata, JSON-LD (`WebSite` / `WebPage` / `BreadcrumbList`), `sitemap.xml`, `robots.txt`, `llms.txt`, `404.html`, and `_redirects`.
- `dist/` — Generated static site output (gitignored) ready for Cloudflare Static Assets (`wrangler.jsonc`).
- `aeo-monitor/` — Standard-library-only AEO monitoring toolkit (`monitor.py` and `prompts.json`) for crawler snapshots, API answer checks, manual check sheets, and Markdown reports.

## Build & Local Preview

Requires only Python 3.9+ (no npm install or build dependencies):

```bash
python3 scripts/build.py
python3 -m http.server 8000 -d dist
```

Then open `http://localhost:8000/` (English) or `http://localhost:8000/zh/` (Simplified Chinese).

> Note: Edit files under `src/`, never inside `dist/`. Update `LASTMOD` in `scripts/build.py` when editing page content so `sitemap.xml` and JSON-LD `dateModified` reflect real content updates.

## AEO Monitor

`aeo-monitor/monitor.py` covers all 14 published pages and 31 bilingual prompts:

```bash
# Offline pipeline test (no API keys or network required)
python3 aeo-monitor/monitor.py --data /tmp/aeo-test ask --mock
python3 aeo-monitor/monitor.py --data /tmp/aeo-test report --reports /tmp/aeo-test/reports

# Live crawler snapshot (no API keys required)
python3 aeo-monitor/monitor.py site

# API checks (reads OPENAI_API_KEY / PERPLEXITY_API_KEY / GEMINI_API_KEY from env only)
python3 aeo-monitor/monitor.py ask --engines openai,perplexity,gemini --samples 3

# Generate manual check sheet (Doubao, Kimi, Yuanbao) and weekly dashboard CSV
python3 aeo-monitor/monitor.py manual --engines doubao,kimi,yuanbao
python3 aeo-monitor/monitor.py report
```

## Deployment

Configured for Cloudflare Static Assets in `wrangler.jsonc` (`skydive.wiki`). Rebuild `dist/` before deploying:

```bash
python3 scripts/build.py
npx wrangler deploy
```

## Pre-launch & Ongoing Checklist

- Configure `http → https` and `www → apex` 301 redirects in Cloudflare and verify with `monitor.py site`.
- Review `src/assets/official/SOURCES.md` against OpenAI's brand guidelines before formal publication.
- Replace `untested` labels as scenarios are verified on a real Mac.
- Write the 5 planned cases listed on the home pages (`case-row--planned`).
- Run baseline AEO checks (`ask`, `manual`, and `dashboard.csv`) once deployed and API keys are configured.

## License

- Code (`scripts/`, `aeo-monitor/`, `src/assets/site.css`, `src/assets/site.js`, and config) is licensed under the [MIT License](LICENSE).
- Original guide text under `src/` is licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- Assets under `src/assets/official/` are © OpenAI and are **not** covered by this repository's open-source licenses; see [src/assets/official/SOURCES.md](src/assets/official/SOURCES.md).
