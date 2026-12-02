(() => {
  "use strict";

  const PREFIX_RE = /^\(\d[\d,]*\)\s+/;
  let badgeApiCount = null;
  let badgeApiEverPositive = false;
  let currentCount = 0;

  function applyTitle(count) {
    const safe = Number.isFinite(count) && count > 0 ? Math.floor(count) : 0;
    const changed = safe !== currentCount;
    currentCount = safe;
    const raw = document.title || "Outlook";
    const base = raw.replace(PREFIX_RE, "");
    const next = safe > 0 ? `(${safe}) ${base}` : base;
    if (document.title !== next) {
      document.title = next;
    }
    if (changed) {
      console.info(`[Outlook Badge] unread=${safe} title=${JSON.stringify(document.title)}`);
    }
  }

  // 1. Hook the W3C Badging API that Outlook PWA calls natively on Windows/macOS.
  if (typeof navigator !== "undefined") {
    if (typeof navigator.setAppBadge === "function") {
      const origSet = navigator.setAppBadge.bind(navigator);
      navigator.setAppBadge = function (contents) {
        if (typeof contents === "number" && Number.isFinite(contents)) {
          const val = Math.max(0, Math.floor(contents));
          badgeApiCount = val;
          if (val > 0) badgeApiEverPositive = true;
          syncTitle();
        }
        return origSet(contents);
      };
    }
    if (typeof navigator.clearAppBadge === "function") {
      const origClear = navigator.clearAppBadge.bind(navigator);
      navigator.clearAppBadge = function () {
        if (badgeApiEverPositive) {
          badgeApiCount = 0;
        }
        syncTitle();
        return origClear();
      };
    }
  }

  function extractCountFromElement(row) {
    if (!row) return null;

    // A. Check aria-label / title on the row itself (must explicitly mention "unread")
    for (const attr of ["aria-label", "title"]) {
      const val = (row.getAttribute(attr) || "").trim();
      if (!val) continue;
      const m =
        val.match(/(\d[\d,]*)\s*unread/i) ||
        val.match(/unread[^\d]*(\d[\d,]*)/i);
      if (m) {
        return parseInt(m[1].replace(/,/g, ""), 10);
      }
    }

    // B. Check descendant spans/divs (handles "5", "5 unread", "5unread", screen-reader spans)
    const nodes = row.querySelectorAll("span, div");
    for (const node of nodes) {
      const aria = (node.getAttribute("aria-label") || "").trim();
      if (aria) {
        const am =
          aria.match(/(\d[\d,]*)\s*unread/i) ||
          aria.match(/unread[^\d]*(\d[\d,]*)/i);
        if (am) {
          return parseInt(am[1].replace(/,/g, ""), 10);
        }
      }
      // Prefer leaf-ish nodes so we don't match unrelated container text
      if (node.children.length <= 2) {
        const txt = (node.textContent || "").trim();
        const tm = txt.match(/^(\d[\d,]*)\s*(?:unread(?:\s+items?)?)?$/i);
        if (tm) {
          return parseInt(tm[1].replace(/,/g, ""), 10);
        }
      }
    }

    // C. Check innerText lines (e.g. "Inbox\n14\nunread" or "Inbox\n14")
    const lines = (row.innerText || "")
      .split(/\r?\n/)
      .map((s) => s.trim())
      .filter(Boolean);
    for (let i = 0; i < lines.length; i++) {
      if (/^inbox$/i.test(lines[i])) continue;
      const lm = lines[i].match(/^(\d[\d,]*)\s*(?:unread(?:\s+items?)?)?$/i);
      if (lm) {
        return parseInt(lm[1].replace(/,/g, ""), 10);
      }
    }

    return 0;
  }

  function isInboxRow(el) {
    if (!el) return false;
    const folderAttr = (el.getAttribute("data-folder-name") || "").trim().toLowerCase();
    if (folderAttr === "inbox") return true;

    const aria = (el.getAttribute("aria-label") || "").trim();
    const title = (el.getAttribute("title") || "").trim();
    const exactInboxRe = /^inbox(?:\s*$|\s*,\s*(?:selected|folder|\d[\d,]*\s*unread)|\s+\d[\d,]*\s*unread)/i;
    if (exactInboxRe.test(aria) || exactInboxRe.test(title)) return true;

    const firstLine = (el.innerText || "").split(/\r?\n/)[0]?.trim() || "";
    return /^inbox$/i.test(firstLine);
  }

  // 2. Scrape the Inbox folder unread counter from Outlook Web's navigation tree.
  function readInboxUnreadFromDom() {
    const seenRows = new Set();
    const rows = [];

    // Collect explicit folder-name matches first, then treeitems, then titled Inbox spans
    const selectors = [
      '[data-folder-name="inbox" i]',
      '[role="treeitem"]',
      '[title="Inbox"]',
      '[title^="Inbox "]',
      '[aria-label^="Inbox"]',
    ];
    for (const sel of selectors) {
      let els;
      try {
        els = document.querySelectorAll(sel);
      } catch {
        continue;
      }
      for (const el of els) {
        const row = el.closest('[role="treeitem"]') || el.closest('[data-folder-name]') || el.parentElement || el;
        if (seenRows.has(row)) continue;
        if (isInboxRow(el) || isInboxRow(row)) {
          seenRows.add(row);
          rows.push(row);
        }
      }
    }

    if (rows.length === 0) return null;

    // Return the first positive count found (e.g. primary Inbox), else 0 if all Inbox rows show 0.
    for (const row of rows) {
      const count = extractCountFromElement(row);
      if (count !== null && count > 0) {
        return count;
      }
    }
    return 0;
  }

  function syncTitle() {
    // Prefer DOM Inbox count whenever the folder tree is visible so transient
    // navigator.setAppBadge / clearAppBadge calls never oscillate the title count.
    const domCount = readInboxUnreadFromDom();
    if (domCount !== null) {
      applyTitle(domCount);
    } else if (badgeApiCount !== null) {
      applyTitle(badgeApiCount);
    }
  }

  window.__outlookBadgeDebug = () => ({
    badgeApiCount,
    badgeApiEverPositive,
    currentCount,
    domCount: readInboxUnreadFromDom(),
    title: document.title,
  });

  function startObservers() {
    const head = document.head || document.documentElement;
    if (head) {
      new MutationObserver(() => {
        if (currentCount > 0 && !PREFIX_RE.test(document.title)) {
          applyTitle(currentCount);
        }
      }).observe(head, { childList: true, characterData: true, subtree: true });
    }
    syncTitle();
    setInterval(syncTitle, 1500);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", startObservers, { once: true });
  } else {
    startObservers();
  }
})();
