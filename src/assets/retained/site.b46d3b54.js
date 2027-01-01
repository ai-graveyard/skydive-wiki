/* Skydive Wiki — progressive enhancement only.
   Every page is fully readable without this script. */
(function () {
  "use strict";

  var doc = document;
  var lang = doc.documentElement.lang && doc.documentElement.lang.indexOf("zh") === 0 ? "zh" : "en";
  var motionPreference = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)");
  var reduceMotion = motionPreference && motionPreference.matches;
  var scrollRun = 0;
  var pauseScenes = [];

  function onMotionChange(event) {
    reduceMotion = event.matches;
    if (!reduceMotion) return;
    scrollRun++;
    pauseScenes.forEach(function (pause) { pause(); });
  }

  if (motionPreference) {
    if (motionPreference.addEventListener) motionPreference.addEventListener("change", onMotionChange);
    else if (motionPreference.addListener) motionPreference.addListener(onMotionChange);
  }

  var T = {
    zh: {
      play: "播放示意动画", pause: "暂停示意动画",
      copied: "已复制到剪贴板", copyFail: "复制失败，请手动选择文字",
      copy: "复制", copiedShort: "已复制",
      none: "没有找到匹配的内容。可以换个说法，例如“权限”“停止”“图表”。",
      found: function (n) { return "找到 " + n + " 条结果"; },
      planned: "规划中",
      searchTitle: "搜索全站指南",
      loading: "正在加载搜索索引…",
      unavailable: "暂时无法加载索引。点“搜索”可在首页查看结果，或关闭后重试。",
      searchPlaceholder: "搜索任务、权限、快捷键或问题",
      searchBtn: "搜索",
      close: "关闭搜索",
      tryLabel: "试试",
      chips: ["权限", "停止", "图表", "用量"]
    },
    en: {
      play: "Play illustration", pause: "Pause illustration",
      copied: "Copied to clipboard", copyFail: "Copy failed — please select the text manually",
      copy: "Copy", copiedShort: "Copied",
      none: "No matches. Try another word, such as “permissions”, “stop” or “chart”.",
      found: function (n) { return n + (n === 1 ? " result" : " results"); },
      planned: "Planned",
      searchTitle: "Search Skydive Wiki",
      loading: "Loading search index…",
      unavailable: "Couldn’t load the index. Select Search to continue on the homepage, or close and reopen to retry.",
      searchPlaceholder: "Search tasks, permissions, shortcuts or issues",
      searchBtn: "Search",
      close: "Close search",
      tryLabel: "Try",
      chips: ["permissions", "stop", "chart", "usage"]
    }
  }[lang];

  var live = doc.getElementById("live");
  function announce(msg) {
    if (!live) return;
    live.textContent = "";
    window.setTimeout(function () { live.textContent = msg; }, 30);
  }

  /* Header border on scroll */
  var header = doc.querySelector(".site-header");
  if (header) {
    var onScroll = function () { header.classList.toggle("is-scrolled", window.scrollY > 8); };
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
  }

  // Translations share section IDs. Keep both language links usable in a new tab too.
  var languageLinks = doc.querySelectorAll(".lang-switch, .site-footer a[hreflang][lang]");
  function syncLanguageLinks() {
    var hash = window.location.hash;
    var target = hash && doc.getElementById(hash.slice(1));
    var section = target && target.closest("main") && !target.closest("[hidden]");
    languageLinks.forEach(function (link) { link.hash = section ? hash : ""; });
  }
  syncLanguageLinks();
  window.addEventListener("hashchange", syncLanguageLinks);

  /* Narrow screens: the nav scrolls sideways; fade the right edge while more items are hidden */
  var nav = doc.querySelector(".site-nav");
  if (nav) {
    var current = nav.querySelector("a[aria-current='page']");
    if (current && nav.scrollWidth > nav.clientWidth) {
      nav.scrollLeft = current.offsetLeft + current.offsetWidth - nav.clientWidth + 16;
    }
    var checkNav = function () {
      nav.classList.toggle("is-clipped", nav.scrollLeft + nav.clientWidth < nav.scrollWidth - 1);
    };
    checkNav();
    nav.addEventListener("scroll", checkNav, { passive: true });
    window.addEventListener("resize", checkNav);
  }

  /* Two prompts from the "Show me where" case. Only the mock window changes. */
  var example = doc.querySelector(".walkthrough");
  if (example) {
    var next = example.querySelector("button");
    var prompts = example.querySelectorAll(".walkthrough__voice span");
    var statusText = example.querySelector('[role="status"]');
    var firstStep = statusText.textContent;
    next.hidden = false;
    next.addEventListener("click", function () {
      var dark = example.classList.toggle("is-dark");
      prompts[0].hidden = next.children[0].hidden = dark;
      prompts[1].hidden = next.children[1].hidden = !dark;
      statusText.textContent = dark ? statusText.dataset.on : firstStep;
    });
  }

  /* Illustration scenes: autoplay unless reduced motion; always pausable (WCAG 2.2.2) */
  Array.prototype.forEach.call(doc.querySelectorAll("[data-scene]"), function (scene) {
    var btn = scene.querySelector(".scene__toggle");
    var label = btn && btn.querySelector("span");
    var icon = btn && btn.querySelector("svg");
    var PAUSE_ICON = '<rect x="2" y="1" width="3" height="10" fill="currentColor"/><rect x="7" y="1" width="3" height="10" fill="currentColor"/>';
    var PLAY_ICON = '<path d="M2 1l9 5-9 5z" fill="currentColor"/>';

    function render(playing) {
      if (!btn) return;
      label.textContent = playing ? T.pause : T.play;
      icon.innerHTML = playing ? PAUSE_ICON : PLAY_ICON;
    }

    /* wanted = user intent; offscreen only suspends animation without changing the button */
    var wanted = !reduceMotion;
    var onscreen = true;

    function apply() {
      if (wanted) scene.classList.add("is-playing");
      scene.classList.toggle("is-paused", scene.classList.contains("is-playing") && (!wanted || !onscreen));
      render(wanted);
    }

    // Pause on a live preference change. Resume only on an explicit play action.
    pauseScenes.push(function () {
      wanted = false;
      apply();
    });

    if (btn) {
      btn.hidden = false;
      btn.addEventListener("click", function () {
        wanted = !wanted;
        apply();
      });
    }
    apply();

    if ("IntersectionObserver" in window) {
      new IntersectionObserver(function (entries) {
        entries.forEach(function (e) { onscreen = e.isIntersecting; });
        apply();
      }, { threshold: 0.1 }).observe(scene);
    }
  });

  /* Copy prompt buttons */
  Array.prototype.forEach.call(doc.querySelectorAll("[data-copy]"), function (btn) {
    var target = doc.getElementById(btn.getAttribute("data-copy"));
    if (!target) return;
    var error = doc.createElement("span");
    error.className = "say__error";
    error.hidden = true;
    error.textContent = T.copyFail;
    error.setAttribute("aria-hidden", "true"); // #live announces the same message.
    target.parentNode.appendChild(error);
    var reset;
    function feedback(ok) {
      window.clearTimeout(reset);
      error.hidden = ok;
      btn.textContent = ok ? T.copiedShort : T.copy;
      announce(ok ? T.copied : T.copyFail);
      if (ok) reset = window.setTimeout(function () { btn.textContent = T.copy; }, 1600);
    }
    btn.hidden = false;
    btn.addEventListener("click", function () {
      var text = target.textContent.trim();
      if (window.isSecureContext && navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
        try {
          navigator.clipboard.writeText(text).then(function () { feedback(true); }, function () { feedback(false); });
        } catch (err) { feedback(false); }
        return;
      }
      var ta = doc.createElement("textarea");
      ta.value = text;
      ta.setAttribute("readonly", "");
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      doc.body.appendChild(ta);
      try {
        ta.select();
        feedback(doc.execCommand("copy"));
      } catch (err) {
        feedback(false);
      } finally {
        doc.body.removeChild(ta);
        btn.focus({ preventScroll: true });
      }
    });
  });

  /* Table of contents highlight */
  var tocLinks = doc.querySelectorAll(".case-toc > ol a");
  if (tocLinks.length && "IntersectionObserver" in window) {
    var byId = {};
    Array.prototype.forEach.call(tocLinks, function (a) { byId[a.getAttribute("href").slice(1)] = a; });
    var sections = doc.querySelectorAll(".prose > section[id]");
    var visible = {};
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) { visible[e.target.id] = e.isIntersecting; });
      var current = null;
      Array.prototype.some.call(sections, function (s) {
        if (visible[s.id]) { current = s.id; return true; }
        return false;
      });
      if (!current) return;
      Array.prototype.forEach.call(tocLinks, function (a) { a.classList.remove("is-active"); });
      if (byId[current]) byId[current].classList.add("is-active");
    }, { rootMargin: "-20% 0px -55% 0px" });
    Array.prototype.forEach.call(sections, function (s) { io.observe(s); });
  }

  /* Open-source alternatives: pick a need, see which projects fit. Built from the plain list below it. */
  Array.prototype.forEach.call(doc.querySelectorAll("[data-picker]"), function (picker) {
    var list = picker.parentNode.querySelector("[data-needs]");
    if (!list) return;
    var needs = picker.querySelector(".picker__needs");
    var why = picker.querySelector(".picker__why");
    var projects = picker.querySelectorAll("[data-project]");
    var buttons = [];

    function select(li, btn) {
      buttons.forEach(function (b) { b.setAttribute("aria-pressed", b === btn ? "true" : "false"); });
      var match = (li.getAttribute("data-match") || "").split(" ");
      var partial = (li.getAttribute("data-partial") || "").split(" ");
      Array.prototype.forEach.call(projects, function (p) {
        var id = p.getAttribute("data-project");
        p.className = match.indexOf(id) !== -1 ? "is-match" : partial.indexOf(id) !== -1 ? "is-partial" : "";
      });
      var body = li.cloneNode(true);
      body.removeChild(body.querySelector("strong"));
      why.innerHTML = body.innerHTML.trim();
    }

    Array.prototype.forEach.call(list.children, function (li) {
      var btn = doc.createElement("button");
      btn.type = "button";
      btn.textContent = li.querySelector("strong").textContent.replace(/[:：]\s*$/, "");
      btn.addEventListener("click", function () { select(li, btn); });
      needs.appendChild(btn);
      buttons.push(btn);
    });

    list.hidden = true;
    picker.hidden = false;
    select(list.children[0], buttons[0]);
  });

  /* Site search (shared engine: inline on home, native <dialog> modal on subpages) */
  function norm(s) { return (s || "").toLowerCase().normalize("NFKC"); }

  function escapeHtml(s) {
    return s.replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  function highlight(text, pattern) {
    if (!pattern) return escapeHtml(text);
    // Match original text only. Escape each piece before adding markup.
    return text.split(pattern).map(function (part, i) {
      return i % 2 ? "<mark>" + escapeHtml(part) + "</mark>" : escapeHtml(part);
    }).join("");
  }

  function tokenizeQuery(query) {
    // Match the shortcuts as written on the Mac and Windows guides.
    var words = norm(query.slice(0, 256)).replace(
      /(?:\b(?:control|ctrl)|⌃)\s*(?:\+\s*)?(?:(shift|⇧)\s*(?:\+\s*)?)?(?:space(?:bar)?\b|空格键?)/g,
      function (_, shift) { return shift ? " ctrl shift space " : " control space "; }
    );
    words = words.replace(/(?:\b(?:cmd|command)|⌘)\s*\+?\s*d\b/g, " command d ");
    // Drop question words before splitting Chinese phrases into overlapping pairs.
    // Otherwise “什么时候” can outweigh the actual subject, e.g. “试用”.
    words = words.replace(/(?:怎么|如何)([开停关])(?=$|[^\u4e00-\u9fff])/g, function (_, verb) {
      return { "开": "打开", "停": "停止", "关": "关闭" }[verb];
    });
    words = words.replace(/什么时候|为什么|怎么办|请问|哪些|能不能|怎么(?![用说])|如何(?!使用)/g, " ");
    var terms = Array.from(new Set(words.match(/[a-z0-9]+%?|[\u4e00-\u9fff]+/g) || []));
    var brand = /^(chatgpt|skydive|wiki)$/;
    var filler = /^(a|an|the|and|or|on|in|at|of|for|to|with|is|are|does|do|can|i|my|it|its|what|which|how|when|while|this|that|there|use|可以|上用吗?|能在|上使用)$/;
    var topic = terms.filter(function (t) {
      return !brand.test(t) && !filler.test(t) && !(terms.length > 1 && /^[\u4e00-\u9fff]$/.test(t));
    });
    if (/\bcan (?:i|we) use\b/.test(words)) topic.push("eligibility");
    if (/能在|能用吗/.test(words)) topic.push("能用");
    if (!topic.length && terms.indexOf("use") !== -1) topic = ["first", "launch"];
    if (!topic.length && terms.some(function (t) { return brand.test(t); })) topic = ["skydive", "wiki"];
    return topic;
  }

  function cjkBigrams(terms) {
    var grams = [];
    terms.forEach(function (t) {
      if (/^[\u4e00-\u9fff]{3,}$/.test(t)) {
        for (var i = 0; i < t.length - 1; i++) grams.push(t.slice(i, i + 2));
      } else {
        grams.push(t);
      }
    });
    return Array.from(new Set(grams));
  }

  function runSearch(index, query) {
    var terms = tokenizeQuery(query);
    if (!terms.length) return { results: [], terms: [] };

    // Keep "Pro" distinct from "prompt", and "100%" distinct from "Pro 100".
    function searchable(text) { return norm(text).replace(/[a-z0-9]+%?/g, " $& "); }
    var rows = index.map(function (item) {
      var title = searchable(item.title);
      return { item: item, title: title, hay: title + searchable([item.desc, item.keywords, item.cat].join(" ")) };
    });

    function rank(tokens, prefix) {
      var needles = tokens.map(function (t) {
        return /^[a-z0-9]/.test(t) ? " " + t + (prefix ? "" : " ") : t;
      });
      return rows.map(function (row) {
        var hits = 0;
        var score = row.item.url ? 1 : 0;
        // Break ties in favor of a guide's summary on the homepage.
        if (/^(?:\/(?:zh\/)?)?#/.test(row.item.url)) score++;
        needles.forEach(function (needle) {
          if (row.hay.indexOf(needle) !== -1) hits++;
          if (row.title.indexOf(needle) !== -1) score += 3;
        });
        return { item: row.item, hits: hits, score: score };
      }).sort(function (a, b) { return b.hits - a.hits || b.score - a.score; });
    }

    var ranked = rank(terms, false);
    if (ranked.length && ranked[0].hits < terms.length) {
      if (terms.some(function (t) { return /^[\u4e00-\u9fff]{3,}$/.test(t); })) {
        terms = cjkBigrams(terms);
        ranked = rank(terms, false);
      } else if (terms.length === 1 && /^[a-z]{3,}$/.test(terms[0])) {
        // Keep partial words useful while the user is typing.
        ranked = rank(terms, true);
      }
    }
    // A complete match wins. For longer questions, keep the closest matches.
    var results = ranked.filter(function (row) {
      return row.hits && row.hits === ranked[0].hits;
    }).map(function (row) { return row.item; });
    return { results: results, terms: terms };
  }

  function renderResults(index, q, box, status, list) {
    var query = q.trim();
    if (!query) { box.hidden = true; list.innerHTML = ""; return; }
    var hit = runSearch(index, query);
    if (!hit.results.length) {
      box.hidden = false;
      status.textContent = T.none;
      list.innerHTML = "";
      return;
    }
    var alternatives = hit.terms
      .filter(Boolean)
      .sort(function (a, b) { return b.length - a.length; })
      .map(function (t) {
        // A single key should not highlight letters inside unrelated words.
        if (/^[a-z0-9]$/.test(t)) return "\\b" + t + "\\b";
        return t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
      });
    var pattern = alternatives.length ? new RegExp("(" + alternatives.join("|") + ")", "gi") : null;
    box.hidden = false;
    status.textContent = T.found(hit.results.length);
    list.innerHTML = hit.results.map(function (r) {
      var meta = escapeHtml(r.cat) + (r.desc ? " · " + highlight(r.desc, pattern) : "");
      var badge = r.url ? "" : '<span class="tag tag--planned">' + T.planned + "</span>";
      var inner = '<span class="result__title">' + highlight(r.title, pattern) + "</span>" + badge +
        '<span class="result__meta">' + meta + "</span>";
      return '<li class="result">' + (r.url
        ? '<a href="' + escapeHtml(r.url) + '">' + inner + "</a>"
        : '<div class="result--static">' + inner + "</div>") + "</li>";
    }).join("");
  }

  var form = doc.getElementById("site-search");
  var indexEl = doc.getElementById("search-index");

  if (form && indexEl) {
    var input = form.querySelector("input[type=search]");
    var box = doc.getElementById("search-results");
    var status = box.querySelector(".search-results__status");
    var list = box.querySelector("ol");
    var index = [];
    try { index = JSON.parse(indexEl.textContent); } catch (err) { return; }

    function render(q) {
      window.clearTimeout(timer);
      renderResults(index, q, box, status, list);
    }

    // Fragment navigation shares this document. Restore the query when traversing
    // history, but leave an unsubmitted draft alone on a plain anchor jump.
    function urlQuery() {
      return new URLSearchParams(window.location.search).get("q") || "";
    }

    var currentQuery = urlQuery();
    window.addEventListener("popstate", function () {
      var query = urlQuery();
      if (query === currentQuery) return;
      currentQuery = query;
      scrollRun++;
      input.value = query;
      render(query);
      syncLanguageLinks();
    });

    // Keep shared links in sync with submitted searches, without putting drafts in the URL.
    function updateSearchUrl(query) {
      var url = new URL(window.location.href);
      if (!query && !url.searchParams.has("q")) return;
      if (query) url.searchParams.set("q", query);
      else url.searchParams.delete("q");
      url.hash = "";
      try { history.replaceState(history.state, "", url); } catch (err) { /* file:// may refuse */ }
      currentQuery = urlQuery();
      syncLanguageLinks(); // replaceState does not fire hashchange.
    }

    var timer;
    input.addEventListener("input", function () {
      updateSearchUrl("");
      window.clearTimeout(timer);
      timer = window.setTimeout(function () { render(input.value); }, 120);
    });

    form.addEventListener("submit", function (e) {
      e.preventDefault();
      scrollRun++;
      render(input.value);
      updateSearchUrl(input.value.trim());
      var first = list.querySelector("a");
      if (first) first.focus();
    });

    Array.prototype.forEach.call(doc.querySelectorAll("[data-query]"), function (b) {
      b.hidden = false;
      b.addEventListener("click", function () {
        input.value = b.getAttribute("data-query");
        updateSearchUrl(input.value);
        render(input.value);
        input.focus();
      });
    });

    doc.addEventListener("keydown", function (e) {
      if (e.key !== "/" || e.metaKey || e.ctrlKey || e.altKey) return;
      var tag = (doc.activeElement && doc.activeElement.tagName) || "";
      if (/INPUT|TEXTAREA|SELECT/.test(tag) || (doc.activeElement && doc.activeElement.isContentEditable)) return;
      e.preventDefault();
      focusSearch(true);
    });

    function easeInOutCubic(t) {
      return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
    }

    // Centre the search box in the area below the sticky header.
    function scrollToSearch(animate) {
      var root = doc.documentElement;
      var pad = parseFloat(getComputedStyle(root).scrollPaddingTop) || 0;
      var rect = input.getBoundingClientRect();
      var from = window.scrollY;
      var max = root.scrollHeight - window.innerHeight;
      var to = Math.max(0, Math.min(max, from + rect.top + rect.height / 2 - (pad + window.innerHeight) / 2));
      var distance = to - from;
      var run = ++scrollRun;
      if (!animate || reduceMotion || Math.abs(distance) < 2) {
        window.scrollTo({ top: to, behavior: "instant" });
        return;
      }
      var duration = Math.min(900, Math.max(350, Math.abs(distance) * 0.4));
      var start = null;
      function stop() { scrollRun++; }
      function cleanup() {
        window.removeEventListener("wheel", stop);
        window.removeEventListener("touchstart", stop);
      }
      window.addEventListener("wheel", stop, { passive: true });
      window.addEventListener("touchstart", stop, { passive: true });
      function step(now) {
        if (run !== scrollRun) return cleanup();
        if (start === null) start = now;
        var t = Math.min(1, (now - start) / duration);
        // "instant" overrides the stylesheet's scroll-behavior: smooth on every frame.
        window.scrollTo({ top: from + distance * easeInOutCubic(t), behavior: "instant" });
        if (t < 1) window.requestAnimationFrame(step);
        else cleanup();
      }
      window.requestAnimationFrame(step);
    }

    function focusSearch(animate) {
      input.focus({ preventScroll: true });
      scrollToSearch(animate);
    }

    Array.prototype.forEach.call(doc.querySelectorAll(".search-link"), function (a) {
      a.addEventListener("click", function (e) {
        if (e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
        e.preventDefault();
        focusSearch(true);
      });
    });

    // Keep the static directory available until search is ready.
    var fallback = doc.getElementById("search-fallback");
    if (fallback) fallback.hidden = true;
    form.hidden = false;

    if (currentQuery) { input.value = currentQuery; render(currentQuery); }
    function followSearchAnchor() {
      if (window.location.hash === "#search") focusSearch(false);
    }
    window.addEventListener("hashchange", followSearchAnchor);
    // Let native fragment navigation finish before moving focus into the field.
    window.addEventListener("load", function () {
      if (window.location.hash === "#search") window.requestAnimationFrame(followSearchAnchor);
    }, { once: true });
    return;
  }

  /* Subpages: native <dialog> instant search backed by fingerprinted /assets/search-*.json */
  var indexMeta = doc.querySelector('meta[name="search-index"]');
  var searchLinks = doc.querySelectorAll(".search-link");
  if (!indexMeta || !searchLinks.length || typeof HTMLDialogElement === "undefined" || !window.fetch) return;

  var modalIndex = null;
  var modalLoading = false;
  var modalEl = null;
  var modalInput = null;
  var modalBox = null;
  var modalStatus = null;
  var modalList = null;
  var modalTimer;
  var pendingSubmit = false;

  function searchOnHomepage() {
    var url = new URL(searchLinks[0].href);
    if (modalInput.value.trim()) url.searchParams.set("q", modalInput.value.trim());
    modalEl.close();
    window.location.href = url.href;
  }

  function renderModal(focusFirst) {
    window.clearTimeout(modalTimer);
    pendingSubmit = focusFirst;
    if (!modalIndex || !modalEl.open) return;
    renderResults(modalIndex, modalInput.value, modalBox, modalStatus, modalList);
    if (focusFirst) {
      var first = modalList.querySelector("a");
      if (first) first.focus();
    }
    pendingSubmit = false;
  }

  function ensureModal() {
    if (modalEl) return modalEl;
    modalEl = doc.createElement("dialog");
    modalEl.className = "search-modal";
    modalEl.setAttribute("aria-label", T.searchTitle);
    var chips = T.chips.map(function (c) {
      return '<button type="button" data-modal-query="' + escapeHtml(c) + '">' + escapeHtml(c) + "</button>";
    }).join(" ");
    modalEl.innerHTML =
      '<div class="search-modal__inner">' +
        '<div class="search-modal__head">' +
          "<strong>" + escapeHtml(T.searchTitle) + "</strong>" +
          '<button type="button" class="search-modal__close" aria-label="' + escapeHtml(T.close) + '">&times;</button>' +
        "</div>" +
        '<form class="search" role="search">' +
          '<div class="search__field">' +
            '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><circle cx="8.5" cy="8.5" r="6"/><path d="M13 13l5 5"/></svg>' +
            '<input type="search" autocomplete="off" placeholder="' + escapeHtml(T.searchPlaceholder) + '" aria-label="' + escapeHtml(T.searchTitle) + '" />' +
            '<button type="submit">' + escapeHtml(T.searchBtn) + "</button>" +
          "</div>" +
          '<p class="search__hint">' + escapeHtml(T.tryLabel) + " " + chips + "</p>" +
          '<div class="search-results" hidden><p class="search-results__status" role="status"></p><ol></ol></div>' +
        "</form>" +
      "</div>";
    doc.body.appendChild(modalEl);

    var mForm = modalEl.querySelector("form");
    modalInput = modalEl.querySelector("input[type=search]");
    modalBox = modalEl.querySelector(".search-results");
    modalStatus = modalBox.querySelector(".search-results__status");
    modalList = modalBox.querySelector("ol");

    modalEl.querySelector(".search-modal__close").addEventListener("click", function () { modalEl.close(); });
    modalEl.addEventListener("click", function (e) { if (e.target === modalEl) modalEl.close(); });
    // A fragment jump in the current document does not unload the dialog.
    modalList.addEventListener("click", function (e) {
      if (e.defaultPrevented || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
      if (e.target.closest("a[href]")) modalEl.close();
    });
    modalEl.addEventListener("keydown", function (e) {
      // A native search input can otherwise consume Escape and erase the draft.
      if (e.key === "Escape" && !e.isComposing) {
        e.preventDefault();
        modalEl.close();
      }
    });
    modalEl.addEventListener("close", function () {
      window.clearTimeout(modalTimer);
      pendingSubmit = false;
    });
    modalInput.addEventListener("input", function () {
      pendingSubmit = false;
      window.clearTimeout(modalTimer);
      modalTimer = window.setTimeout(function () { renderModal(false); }, 100);
    });
    mForm.addEventListener("submit", function (e) {
      e.preventDefault();
      if (!modalIndex && !modalLoading) return searchOnHomepage();
      renderModal(true);
    });
    Array.prototype.forEach.call(modalEl.querySelectorAll("[data-modal-query]"), function (b) {
      b.addEventListener("click", function () {
        modalInput.value = b.getAttribute("data-modal-query");
        renderModal(false);
        modalInput.focus();
      });
    });
    return modalEl;
  }

  function openModal() {
    // Accept typing and cancellation immediately, even on a cold cache.
    var dialog = ensureModal();
    if (dialog.open) return;
    dialog.showModal();
    modalInput.focus();
    if (modalInput.value) modalInput.select();
    if (modalIndex) {
      renderModal(false);
      return;
    }
    modalBox.hidden = false;
    modalStatus.textContent = T.loading;
    if (modalLoading) return;
    modalLoading = true;
    var controller = window.AbortController && new AbortController();
    var timeout = controller && window.setTimeout(function () { controller.abort(); }, 8000);
    window.fetch(indexMeta.content, controller ? { signal: controller.signal } : {})
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(function (data) {
        window.clearTimeout(timeout);
        if (!Array.isArray(data) || !data.length || !data.every(function (item) {
          return item && typeof item.title === "string" && typeof item.desc === "string" &&
            typeof item.cat === "string" && typeof item.keywords === "string" &&
            typeof item.url === "string" && (!item.url || (item.url[0] === "/" && new URL(item.url, location.href).origin === location.origin));
        })) throw new Error("Invalid search index");
        modalLoading = false;
        modalIndex = data;
        if (dialog.open) renderModal(pendingSubmit && document.activeElement === modalInput);
      })
      .catch(function () {
        window.clearTimeout(timeout);
        modalLoading = false;
        if (!dialog.open) return;
        // Keep drafts local even if the request fails while the reader is typing.
        if (pendingSubmit) searchOnHomepage();
        else modalStatus.textContent = T.unavailable;
      });
  }

  Array.prototype.forEach.call(searchLinks, function (a) {
    a.addEventListener("click", function (e) {
      if (e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
      e.preventDefault();
      openModal();
    });
  });

  doc.addEventListener("keydown", function (e) {
    if (e.key !== "/" || e.metaKey || e.ctrlKey || e.altKey) return;
    var tag = (doc.activeElement && doc.activeElement.tagName) || "";
    if (/INPUT|TEXTAREA|SELECT/.test(tag) || (doc.activeElement && doc.activeElement.isContentEditable)) return;
    if (modalEl && modalEl.open) return;
    e.preventDefault();
    openModal();
  });
})();
