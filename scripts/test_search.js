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
    alternatives: "open-source-alternatives.html#answer", chart: "edit-a-slide-chart"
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
