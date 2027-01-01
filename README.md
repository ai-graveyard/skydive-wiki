# Skydive Wiki (Unofficial)

An unofficial, zero-dependency, bilingual (English / Simplified Chinese) guide to **ChatGPT Skydive** — OpenAI's desktop voice-control feature for Mac and Windows (not skydiving, and not affiliated with or endorsed by OpenAI).

本站是 **ChatGPT Skydive** 的非官方双语（英文 / 简体中文）静态指南，介绍 Mac 与 Windows 桌面语音操控能力、权限、快捷键、用量、任务案例、开源替代方案及同类语音操控产品，与 OpenAI 无关联。

## Structure

- `src/` — Source HTML (EN & ZH), CSS (with automatic dark mode), JS (inline & modal search with CJK bigram fallback), `llms.txt`, `favicon.svg`, and static assets (`src/assets/official/` holds provenance notes in `SOURCES.md`, which is excluded from `dist/`).
- `scripts/build.py` — Standard-library-only build & validation script that generates `dist/` with canonical URLs, `hreflang`, Open Graph / Twitter metadata, JSON-LD (`WebSite` + `SearchAction` / `FAQPage` / `TechArticle` / `HowTo` / `BreadcrumbList`), fingerprinted CSS/JS/search indices, `sitemap.xml`, `robots.txt`, `llms.txt`, `llms-full.txt`, `404.html`, `_redirects`, and `_headers`, then validates links, anchors, and JSON-LD.
- `dist/` — Generated static site output (gitignored) ready for Cloudflare Static Assets (`wrangler.jsonc`).
- `aeo-monitor/` — Standard-library-only AEO monitoring toolkit (`monitor.py` and `prompts.json`) for crawler snapshots, API answer checks, manual check sheets, and Markdown reports.

## Build & Local Preview

Requires only Python 3.9+ (no npm install or build dependencies):

```bash
python3 scripts/build.py
python3 -B -m unittest discover
python3 -m http.server 8000 --bind 127.0.0.1 -d src
```

Open `http://127.0.0.1:8000/en/` or `http://127.0.0.1:8000/zh/` for a source preview. The built site needs a server that resolves extensionless URLs to HTML. Python’s file server cannot do that for `dist/`. Subpage search uses the homepage fallback in the source preview.

The build checks a temporary copy of the site before replacing `dist/`. Missing sources, broken links, duplicate IDs and invalid search destinations leave the previous build in place. If replacement fails and the old directory cannot be restored, the error includes the backup path.

To check search ranking, optionally run `node --test scripts/test_search.js` with Node.js 18+ and no npm packages. The checks use the bilingual question panel in `aeo-monitor/prompts.json`, common shortcuts and direct queries. On built subpages, a failed or stalled index request keeps the draft in the dialog. Submit to run the search on the homepage, or reopen the dialog to retry.

> Note: Edit files under `src/`, never inside `dist/`. Update `LASTMOD` in `scripts/build.py` when editing page content so `sitemap.xml` and JSON-LD `dateModified` reflect real content updates.

On pages with separate dates, keep **Content updated** in the page metadata and footer in sync with `LASTMOD`. Change **Official sources checked** in the footer and the corresponding date in `#facts` or `#sources` only when you review those sources. Keep each visible date identical to its `<time datetime>` value.

### Codex Cloud

The dedicated `skydive-wiki` environment checks out the code from `main`. The local branch may be named `work`. From the repository root, run `git status --short --branch` and `git rev-parse HEAD` to verify the baseline, then create a new `codex/` branch from the intended `main` commit.

The tests and build use only the Python 3.9+ standard library and require no secrets.

```bash
python3 -B -m unittest discover
python3 -B scripts/build.py
git diff --check
```

The build generates `dist/`. You don’t need to commit or deploy it for these checks.

### Assets for older tabs

`src/assets/retained/` holds four original files from the build of `2d4d662`, verified against two production snapshots, plus the English and Chinese search indexes served by skydive.wiki on 2026-12-27 before the bilingual guide update. It also includes both search indexes from local builds of `1fb8da1` and `a75304f`, and the script from `a75304f`. Older tabs may still request those URLs, especially when opening search for the first time. The build copies only files pinned by full SHA-256 in `RETAINED_ASSETS` to their original paths under `dist/assets/`. Keep the bytes unchanged. A conflict stops the build before it replaces `dist/`.

The indexes from `6a2b87e` are pinned for tabs opened before the voice control comparison. The two indexes from `be85d81` are also pinned for tabs opened before the download and documentation links were added. Run `python3 -B -m unittest scripts.test_retained_assets` to check retention. For later releases, verify and pin any additional assets that older pages need. The ac2c822 script, stylesheet and both search indexes remain pinned for tabs open before the calculator release. Retaining files cannot invalidate a 404 already cached in a browser or change the files available in an earlier deployment.

### Bilingual articles

Keep the first paragraph of each article’s `#answer` readable on its own. The build uses it for `TechArticle.abstract`, reads citations from `ul.sources` and links the answer in `llms-full.txt`. Keep the desktop and mobile contents lists in sync. The home pages link to OpenAI resources at `#official-docs`, installation at `first-launch#download-mac` and the weekly estimates at `usage-and-credits#hours`. Keep those anchors stable in both languages.

### Credit calculator and trial status

The bilingual usage guides estimate paid credits locally from whole minutes and seconds. When rates change, update both guides’ speed options, static examples and comparison tables together, then run the Node and Python tests. The input is never submitted. The homepage, usage and missing-button pages keep the published cutoff in HTML. The script changes the status labels at the UTC cutoff, including on restored tabs. Recheck official eligibility before announcing any new offer.

## Website analytics

Open the skydive.wiki property in [Google Analytics](https://analytics.google.com/analytics/web/). Reports use China Standard Time (UTC+8). Use Sessions for visits, Views for page views and Active users for active visitors. Counts cover consenting browsers that can reach Google Analytics.

The build adds the fingerprinted `src/assets/analytics.js` and `analytics.css` to content pages only. On the production origin, the footer's **Analytics cookie settings** lets visitors change their choice. Only approval loads the Google tag. Local previews, the redirect stub and 404 page do not collect data.

Keep enhanced measurement off for the Skydive Wiki stream (`G-7PSYGXPMRE`). Search updates the URL with `history.replaceState`. The tag uses canonical URLs and strips query strings and fragments from referrers. When changing the tag, check a URL containing a dummy `?q=` value and verify a single `page_view` per page with no search text in the Analytics requests.

## AEO Monitor

`aeo-monitor/monitor.py` covers all 28 site pages and 43 bilingual prompts:

```bash
# Offline pipeline test (no API keys or network required)
python3 aeo-monitor/monitor.py --data /tmp/aeo-test ask --mock
python3 aeo-monitor/monitor.py --data /tmp/aeo-test report --mock --reports /tmp/aeo-test/reports

# Live crawler snapshot (no API keys required)
python3 aeo-monitor/monitor.py site

# API checks (reads OPENAI_API_KEY / PERPLEXITY_API_KEY / GEMINI_API_KEY from env only; supports --concurrency and --resume)
python3 aeo-monitor/monitor.py ask --engines openai,perplexity,gemini --samples 3 --resume

# Generate manual check sheet (Doubao, Kimi, Yuanbao) and weekly dashboard CSV
python3 aeo-monitor/monitor.py manual --engines doubao,kimi,yuanbao
python3 aeo-monitor/monitor.py report
```

By default, reports include only real API answers (including identifiable legacy records), not simulations. Use `report --mock` for a separately labeled `report-mock-YYYY-MM-DD.md`; it never overwrites the live API report. Older failed records with no mock marker or model are excluded because their origin cannot be distinguished. The raw JSONL files are unchanged. The Plus eligibility checks switch at 2027-01-02 18:00 UTC (2027-01-03 02:00 Singapore/Beijing), using each answer's timezone-aware `asked_at`, not the run label. Historical Plus answers with no trustworthy timestamp are excluded from accuracy, and the keyword heuristic still requires human spot checks.

Blank API answers count as failures and can be retried with `ask --resume`. After an interruption, the monitor separates any unfinished final line from new entries. It skips unreadable records and reports the filename and line number without printing the answer. The report includes a count of skipped rows.

## Deployment

Configured for Cloudflare Static Assets in `wrangler.jsonc` (`skydive.wiki`). Rebuild `dist/` before deploying:

```bash
python3 scripts/build.py
npx wrangler deploy
```

## Pre-launch & Ongoing Checklist

- Configure `http → https` and `www → apex` 301 redirects in Cloudflare and verify with `monitor.py site`.
- Keep third-party artwork out of the build unless redistribution rights are confirmed. See [the source record](src/assets/official/SOURCES.md) for earlier versions.
- Replace `untested` labels as scenarios are verified on a real Mac or Windows PC.
- Check the Downloads, weekly planning and email exercises on real devices before replacing the untested labels. Record the app version, time and observable usage.
- Holiday Promo terms are date-qualified on both sides of the 2027-01-02 18:00 UTC cutoff (2027-01-03 02:00 Singapore/Beijing); the historical section and links remain valid. Recheck official terms for new offers. The build reports the cutoff phase without using a local calendar date.
- Run baseline AEO checks (`ask`, `manual`, and `dashboard.csv`) once API keys are configured.

## License

- Code (`scripts/`, `aeo-monitor/`, `src/assets/site.css`, `src/assets/site.js`, and config) is licensed under the [MIT License](LICENSE).
- Original guide text under `src/` is licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- Assets under `src/assets/official/` are © OpenAI and are **not** covered by this repository's open-source licenses; see [src/assets/official/SOURCES.md](src/assets/official/SOURCES.md).
