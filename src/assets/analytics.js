// Only the published site participates. The measurement ID is public.
(function () {
  "use strict";
  if (location.origin !== "https://skydive.wiki") return;

  const id = "G-7PSYGXPMRE";
  const key = "skydive.analytics";
  const zh = document.documentElement.lang.startsWith("zh");
  const settings = document.createElement("button");
  settings.type = "button";
  settings.className = "analytics-settings";
  settings.textContent = zh ? "统计 Cookie 设置" : "Analytics cookie settings";
  document.querySelector(".site-footer__repo").append(settings);

  const notice = document.createElement("aside");
  notice.className = "analytics-choice";
  notice.setAttribute("aria-label", settings.textContent);
  notice.innerHTML = zh
    ? '<p>允许本站使用 Google Analytics Cookie 统计访问量和来源吗？可在页脚更改选择。 <a href="https://policies.google.com/technologies/partner-sites" rel="noreferrer">了解详情</a></p><button type="button">拒绝</button><button type="button">允许</button>'
    : '<p>May we use Google Analytics cookies to count visits and see where visitors come from? You can change this in the footer. <a href="https://policies.google.com/technologies/partner-sites" rel="noreferrer">Learn more</a></p><button type="button">Decline</button><button type="button">Allow</button>';
  const [decline, allow] = notice.querySelectorAll("button");
  document.body.append(notice);

  let loaded = false;
  function apply(choice) {
    notice.hidden = choice === "yes" || choice === "no";
    window["ga-disable-" + id] = choice !== "yes";
    if (choice !== "yes") {
      if (choice === "no" || loaded) {
        for (const name of ["_ga", "_ga_" + id.slice(2)]) {
          document.cookie = name + "=; Max-Age=0; Path=/; Domain=skydive.wiki; Secure";
        }
      }
      return;
    }
    if (loaded) return;
    loaded = true;
    window.dataLayer = window.dataLayer || [];
    function gtag() { window.dataLayer.push(arguments); }
    // Never pass search text (?q=), fragments or referring URL parameters to GA.
    gtag("set", {
      page_location: document.querySelector('link[rel="canonical"]').href,
      page_referrer: document.referrer.split(/[?#]/)[0],
      allow_google_signals: false,
      allow_ad_personalization_signals: false
    });
    gtag("js", new Date());
    gtag("config", id);
    const tag = document.createElement("script");
    tag.async = true;
    tag.src = "https://www.googletagmanager.com/gtag/js?id=" + id;
    document.head.append(tag);
  }

  function choose(choice) {
    try { localStorage.setItem(key, choice); } catch (_) { /* Current page only. */ }
    apply(choice);
  }
  settings.onclick = () => {
    notice.hidden = false;
    decline.focus({ preventScroll: true });
  };
  decline.onclick = () => choose("no");
  allow.onclick = () => choose("yes");
  window.addEventListener("storage", event => {
    if (event.key === key || event.key === null) apply(event.newValue);
  });
  let saved;
  try { saved = localStorage.getItem(key); } catch (_) { /* Ask before loading. */ }
  apply(saved);
})();
