/* Optional offline search checks. Run with node --test scripts/test_search.js. */
"use strict";

const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const { test } = require("node:test");
const { Script } = require("node:vm");

const read = path => readFileSync(join(__dirname, "..", path), "utf8");
const site = new Script(read("src/assets/site.js"));
const prompts = JSON.parse(read("aeo-monitor/prompts.json"));
const indexes = {};
for (const lang of ["en", "zh"]) {
  const page = read("src/" + lang + "/index.html");
  indexes[lang] = page.match(/id="search-index">([\s\S]*?)<\/script>/)[1];
}

// Exercise the homepage's ?q= path without adding a DOM package to the build.
function homepage(lang, query) {
  const listeners = {};
  const location = { search: "?q=" + encodeURIComponent(query) };
  const list = {};
  const form = { addEventListener() {}, querySelector: () => form };
  const elements = {
    "site-search": form,
    "search-index": { textContent: indexes[lang] },
    "search-results": { querySelector: selector => selector === "ol" ? list : {} }
  };
  site.runInNewContext({
    URLSearchParams,
    window: { clearTimeout, location, addEventListener(type, fn) { listeners[type] = fn; } },
    document: {
      documentElement: { lang }, addEventListener() {},
      getElementById: id => elements[id], querySelector: () => null, querySelectorAll: () => []
    }
  });
  return { form, list, location, listeners };
}

function search(lang, query) {
  const { list } = homepage(lang, query);
  return Array.from(list.innerHTML.matchAll(/<a href="([^"]+)"/g), match => match[1]);
}

test("the bilingual question panel returns focused results", () => {
  const targets = {
    what: "#hero-title", brand: "#hero-title", guide: "#hero-title", short: "#hero-title",
    howto: "first-launch", windows: "#fact-access", plus: "#fact-access", region: "#fact-access",
    missing: "missing-from-sidebar", permissions: "#fact-permissions", stop: "#fact-stop",
    quit: "first-launch", privacy: "safety-and-privacy.html#data", usage: "usage-and-credits",
    "custom-instructions": "custom-instructions", "prompt-injection": "safety-and-privacy",
    alternatives: "open-source-alternatives.html#answer", chart: "edit-a-slide-chart",
    "organize-downloads": "organize-downloads", "plan-your-week": "plan-your-week",
    "draft-an-email": "draft-an-email"
  };
  for (const { id, lang, prompt } of prompts) {
    const hits = search(lang, prompt);
    assert.ok(hits.length > 0 && hits.length < JSON.parse(indexes[lang]).length, id);
    const topic = id.slice(3);
    if (targets[topic]) assert.ok(hits[0].includes(targets[topic]), id + ": " + hits[0]);
    if (topic === "shortcut") assert.match(hits[0], /#find|first-launch/);
  }
});

test("direct searches, Chinese phrases, and keyboard shortcuts", () => {
  for (const [lang, query, target] of [
    ["zh", "试用什么时候结束", "#promo"], ["zh", "每周能用多久", "#hours"],
    ["zh", "怎么用", "first-launch"], ["zh", "怎么停止", "#fact-stop"],
    ["zh", "怎么说话", "#steps"], ["zh", "Skydive怎么停", "#fact-stop"],
    ["zh", "怎么说", "#steps"], ["zh", "怎么关", "first-launch"],
    ["zh", "Skydive权限", "#fact-permissions"], ["zh", "⌃⇧空格键", "#find"],
    ["en", "Control + Space", "#find"], ["en", "Ctrl+Shift+Space", "#find"],
    ["en", "how to use Skydive", "first-launch"], ["en", "permiss", "#fact-permissions"],
    ["en", "When does the trial end?", "#promo"], ["en", "weekly hours", "#hours"]
  ]) {
    const [first] = search(lang, query);
    assert.ok(first && first.includes(target), query + ": " + first);
  }
  assert.ok(!search("en", "Pro").some(url => url.includes("instructions") || url === "#find"));
  assert.deepEqual(search("en", "nonexistenttopic"), []);
  assert.deepEqual(search("zh", "？！"), []);
});

test("usage durations and percentages stay distinct from plan and version numbers", () => {
  for (const [lang, query, target] of [
    ["zh", "1小时", "#promo"], ["en", "1 hour", "#promo"],
    ["en", "5-hour", "#hours"], ["zh", "Pro 100", "#hours"],
    ["en", "100%", "#notices"], ["zh", "１００％", "#notices"], ["zh", "50% 暂停", "#notices"]
  ]) {
    assert.ok(search(lang, query)[0]?.endsWith(target), query);
  }
});

test("both indexes route download, documentation and usage questions to their own sections", () => {
  for (const lang of ["en", "zh"]) {
    for (const [target, queries] of [
      ["./cases/first-launch.html#daily", ["Command + D", "Mac Cmd+D", "⌘D",
        lang === "zh" ? "语音和打字" : "switch between voice and typing"]],
      ["./voice-control.html#handsfree", ["HandsFree", "Today AI"]],
      ["./voice-control.html#qwen", ["千问", "Qwen Audio Agent"]],
      ["./voice-control.html#minimax", ["MiniMax", "Real-Time BU"]],
      ["./voice-control.html#livekit", ["LiveKit"]],
      ["#official-docs", ["skydive docs", "documentation", "官方文档"]],
      ["./cases/first-launch.html#download-mac", ["skydive for mac download", "download",
        "Windows install", "下载", "安装"]],
      ["./cases/usage-and-credits.html#answer", ["openai chatgpt skydive usage limits", "skydive chatgpt limits", "usage limits",
        ...(lang === "zh" ? ["使用上限", "用量限制", "额度什么时候重置"] : [])]],
      ["./cases/usage-and-credits.html#credits", ["计费", "billing", "skydive price", "pricing", "Skydive 价格", "Skydive多少钱"]],
      ["./cases/cross-app-research.html#example", ["报价练习", "price quotes"]]
    ]) {
      for (const q of queries) assert.equal(search(lang, q)[0], target, lang + " " + q);
    }
  }
});

test("the Mac key glyph highlights the shortcut, not letters inside words", () => {
  for (const lang of ["en", "zh"]) {
    const { list } = homepage(lang, "⌘D");
    assert.match(list.innerHTML, /<mark>Command<\/mark> \+ <mark>D<\/mark>/);
    assert.doesNotMatch(list.innerHTML, /Sky<mark>d<\/mark>ive/i);
  }
});

test("history restores search results and leaves drafts alone on anchor changes", () => {
  for (const [lang, first, next] of [["en", "permissions", "chart"], ["zh", "权限", "图表"]]) {
    const { form, list, location, listeners } = homepage(lang, first);
    const original = list.innerHTML;
    form.value = "draft";
    listeners.popstate();
    assert.equal(form.value, "draft");
    location.search = "?q=" + encodeURIComponent(next);
    listeners.popstate();
    assert.equal(form.value, next);
    assert.match(list.innerHTML, /edit-a-slide-chart/);
    location.search = "?q=" + encodeURIComponent(first);
    listeners.popstate();
    assert.equal(form.value, first);
    assert.equal(list.innerHTML, original);
    location.search = "";
    listeners.popstate();
    assert.equal(form.value, "");
    assert.equal(list.innerHTML, "");
  }
});

test("symptoms and comparisons lead to relevant sections without hiding specific product searches", () => {
  for (const [target, zh, en] of [
    ["#lost-access", "Skydive 按钮不见了", "Skydive disappeared after update"],
    ["#lost-access", "Skydive 入口消失了", "Skydive no longer available"],
    ["#shortcut-help", "ChatGPT Skydive 快捷键没反应", "Skydive control space not working"],
    ["#shortcut-help", "快捷键切换输入法", "Ctrl+Shift+Space shortcut conflict"],
    ["#data", "Skydive 会录屏吗", "Does Skydive record my screen?"],
    ["#demo", "录屏演示", "Skydive demo recording"],
    ["#comparison", "千问和 Skydive 有什么区别", "Skydive vs Qwen HandsFree"],
    ["#comparison", "ChatGPT Skydive 国内替代", "HandsFree comparison"],
    ["#qwen", "千问下载", "Qwen download"],
    ["#handsfree", "HandsFree 怎么安装", "HandsFree install"],
    ["cross-app-research.html#answer", "用语音控制电脑 整理网页到 Excel", "Collect web prices in Google Sheets"],
    ["#calculator", "Skydive 额度计算器", "Skydive credit calculator"],
    ["#out-of-usage", "Skydive 额度用完了怎么办", "ChatGPT Skydive out of usage reset credits"],
    ["#credits", "Skydive 会自动扣费吗", "Skydive credits per minute"],
    ["#counts", "不说话也消耗额度吗", "Does background listening count?"],
    ["#reset-periods", "和 Codex 额度共享吗", "Skydive 5 hour vs weekly limit"],
    ["#hours", "Pro 100 和 200", "Skydive Pro 100 vs 200 vs 500"],
    ["#promo", "Plus 试用到期", "Skydive Plus trial ended"]
  ]) {
    for (const [lang, q] of [["en", en], ["zh", zh]]) {
      const hits = search(lang, q);
      assert.ok(hits[0]?.endsWith(target), q + ": " + hits[0]);
      assert.equal(hits.filter(hit => hit === hits[0]).length, 1);
    }
  }
});

test("trial labels change at the published UTC instant, including on a restored page", () => {
  const cutoff = Date.parse("2027-01-02T18:00:00Z");
  let now = cutoff - 1;
  const label = { textContent: "cutoff", getAttribute: () => "ended" };
  const events = {};
  let timer;
  site.runInNewContext({
    Date: { parse: Date.parse, now: () => now },
    window: {
      location: {}, clearTimeout() {}, setTimeout(fn, delay) { timer = { fn, delay }; },
      addEventListener(type, fn) { events[type] = fn; }
    },
    document: {
      documentElement: { lang: "en" }, addEventListener() {},
      getElementById: () => null, querySelector: () => null,
      querySelectorAll: selector => selector === "[data-trial-ended]" ? [label] : []
    }
  });
  assert.equal(label.textContent, "cutoff");
  assert.equal(timer.delay, 1);
  now = cutoff;
  timer.fn();
  assert.equal(label.textContent, "ended");
  label.textContent = "cutoff";
  events.pageshow();
  assert.equal(label.textContent, "ended");
});

test("paid credits use seconds and never show the previous estimate for invalid fields", () => {
  for (const lang of ["en", "zh"]) {
    const output = {};
    const events = {};
    const tool = {
      hidden: true, querySelector: () => output,
      addEventListener(type, fn) { events[type] = fn; }
    };
    const input = valueAsNumber => ({ valueAsNumber, validity: { valid: true }, setAttribute() {} });
    const minutes = input(5);
    const seconds = input(0);
    const speed = { value: "50" };
    const fields = { "paid-minutes": minutes, "paid-seconds": seconds, "paid-speed": speed };
    site.runInNewContext({
      window: { location: {}, addEventListener() {} },
      document: {
        documentElement: { lang }, addEventListener() {}, querySelectorAll: () => [],
        getElementById: id => fields[id], querySelector: selector => selector === ".credit-tool" ? tool : null
      }
    });
    assert.equal(tool.hidden, false);
    assert.equal(output.textContent, "250 credits");
    speed.value = "500";
    events.change();
    assert.equal(output.textContent, "2,500 credits");
    minutes.valueAsNumber = 0;
    seconds.valueAsNumber = 30;
    events.input();
    assert.equal(output.textContent, "250 credits");
    speed.value = "50";
    seconds.valueAsNumber = 1;
    events.input();
    assert.equal(output.textContent, "0.83 credits");
    seconds.validity.valid = false;
    events.input();
    assert.match(output.textContent, /0–59/);
  }
});

test("office tasks stay distinct from installation and weekly plan searches", () => {
  for (const [target, en, zh] of [
    ["organize-downloads.html#answer", "clean up my downloads", "ChatGPT Skydive 整理下载文件夹"],
    ["organize-downloads.html#answer", "sort files in Finder", "下载文件夹归类"],
    ["plan-your-week.html#answer", "plan my week", "帮我整理一周日程"],
    ["plan-your-week.html#answer", "calendar conflicts", "会议时间冲突"],
    ["draft-an-email.html#answer", "draft an email without sending", "帮我起草邮件不要发送"],
    ["draft-an-email.html#answer", "reply to a customer", "邮件草稿"],
    ["first-launch.html#download-mac", "Skydive downloads", "Skydive 下载"],
    ["usage-and-credits.html#hours", "Skydive plan", "每周能用多久"]
  ]) {
    for (const [lang, q] of [["en", en], ["zh", zh]]) {
      assert.ok(search(lang, q)[0]?.endsWith(target), q);
    }
  }
});
