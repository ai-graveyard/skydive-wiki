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
      planned: "规划中"
    },
    en: {
      play: "Play illustration", pause: "Pause illustration",
      copied: "Copied to clipboard", copyFail: "Copy failed — please select the text manually",
      copy: "Copy", copiedShort: "Copied",
      none: "No matches. Try another word, such as “permissions”, “stop” or “chart”.",
      found: function (n) { return n + (n === 1 ? " result" : " results"); },
      planned: "Planned"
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

  /* Site search (client-side; index lives in the page as JSON so it works from file://) */
  var form = doc.getElementById("site-search");
  var indexEl = doc.getElementById("search-index");
  if (!form || !indexEl) return;

  var input = form.querySelector("input[type=search]");
  var box = doc.getElementById("search-results");
  var status = box.querySelector(".search-results__status");
  var list = box.querySelector("ol");
  var index = [];
  try { index = JSON.parse(indexEl.textContent); } catch (err) { return; }

  function norm(s) { return (s || "").toLowerCase().normalize("NFKC"); }

  function escapeHtml(s) {
    return s.replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  function highlight(text, pattern) {
    // Match original text only. Escape each piece before adding markup.
    return text.split(pattern).map(function (part, i) {
      return i % 2 ? "<mark>" + escapeHtml(part) + "</mark>" : escapeHtml(part);
    }).join("");
  }

  function search(terms) {
    return index
      .map(function (item) {
        var title = norm(item.title);
        var hay = title + " " + norm(item.desc) + " " + norm(item.keywords) + " " + norm(item.cat);
        var score = 0;
        for (var i = 0; i < terms.length; i++) {
          if (hay.indexOf(terms[i]) === -1) return null;
          score += title.indexOf(terms[i]) !== -1 ? 3 : 1;
        }
        if (item.url) score += 1;
        return { item: item, score: score };
      })
      .filter(Boolean)
      .sort(function (a, b) { return b.score - a.score; })
      .map(function (r) { return r.item; });
  }

  function render(q) {
    window.clearTimeout(timer);
    var query = q.trim();
    if (!query) { box.hidden = true; list.innerHTML = ""; return; }
    // Accept Mac key symbols and spacing variants of the default shortcut.
    var words = norm(query).replace(/(?:\b(?:control|ctrl)|⌃)\s*(?:\+\s*)?(?:space(?:bar)?\b|空格键?)/g, " control space ");
    // Separate brand names from adjacent Chinese text, e.g. "Skydive权限" or "找不到Skydive".
    words = words.replace(/\b(chatgpt|skydive|wiki)\b/g, " $1 ");
    var terms = Array.from(new Set(words.split(/\s+/).filter(Boolean)));
    var topic = terms.filter(function (t) { return !/^(chatgpt|skydive|wiki)$/.test(t); });
    // Product names are optional in a topic query such as "Skydive permissions".
    var results = search(topic.length ? topic : ["skydive"]);
    if (!results.length) {
      box.hidden = false;
      status.textContent = T.none;
      list.innerHTML = "";
      return;
    }
    var alternatives = terms.sort(function (a, b) { return b.length - a.length; })
      .map(function (t) { return t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"); });
    var pattern = new RegExp("(" + alternatives.join("|") + ")", "gi");
    box.hidden = false;
    status.textContent = T.found(results.length);
    list.innerHTML = results.map(function (r) {
      var meta = escapeHtml(r.cat) + " · " + highlight(r.desc, pattern);
      var badge = r.url ? "" : '<span class="tag tag--planned">' + T.planned + "</span>";
      var inner = '<span class="result__title">' + highlight(r.title, pattern) + "</span>" + badge +
        '<span class="result__meta">' + meta + "</span>";
      return '<li class="result">' + (r.url
        ? '<a href="' + escapeHtml(r.url) + '">' + inner + "</a>"
        : '<div class="result--static">' + inner + "</div>") + "</li>";
    }).join("");
  }

  // Keep shared links in sync with submitted searches, without putting drafts in the URL.
  function updateSearchUrl(query) {
    var url = new URL(window.location.href);
    if (!query && !url.searchParams.has("q")) return;
    if (query) url.searchParams.set("q", query);
    else url.searchParams.delete("q");
    url.hash = "";
    try { history.replaceState(history.state, "", url); } catch (err) { /* file:// may refuse */ }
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
    if (/INPUT|TEXTAREA|SELECT/.test(tag) || doc.activeElement.isContentEditable) return;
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
    // The form includes the results, which can be taller than the viewport.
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

  var initial = new URLSearchParams(window.location.search).get("q");
  if (initial) { input.value = initial; render(initial); }
  function followSearchAnchor() {
    if (window.location.hash === "#search") focusSearch(false);
  }
  window.addEventListener("hashchange", followSearchAnchor);
  // Let native fragment navigation finish before moving focus into the field.
  window.addEventListener("load", function () {
    if (window.location.hash === "#search") window.requestAnimationFrame(followSearchAnchor);
  }, { once: true });
})();
