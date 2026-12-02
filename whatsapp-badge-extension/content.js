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

    // Ensure a <title> element exists so Chrome always propagates title changes to AT-SPI
    if (!document.querySelector("title") && document.head) {
      const titleEl = document.createElement("title");
      titleEl.textContent = "WhatsApp";
      document.head.appendChild(titleEl);
    }

    const raw = (document.title || "WhatsApp").trim();
    const base = raw.replace(PREFIX_RE, "") || "WhatsApp";
    const next = safe > 0 ? `(${safe}) ${base}` : base;
    if (document.title !== next) {
      document.title = next;
    }
    if (changed) {
      console.info(`[WhatsApp Badge] unread=${safe} title=${JSON.stringify(document.title)}`);
    }
  }

  // 1. Hook the W3C Badging API that WhatsApp Web calls natively on Windows/macOS.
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

  // 2. Read the total unread count from the left navigation rail ("Chats" tab badge) or "Unread" filter pill.
  function readNavRailUnreadCount() {
    // A. Explicit "N unread chats" / "Chats, N unread" aria-label anywhere in header/nav
    const navNodes = document.querySelectorAll(
      'header [aria-label*="unread" i], nav [aria-label*="unread" i], [role="navigation"] [aria-label*="unread" i], button[aria-label*="Chats" i], button[aria-label*="Unread" i]'
    );
    for (const el of navNodes) {
      const aria = (el.getAttribute("aria-label") || "").trim();
      const m =
        aria.match(/(\d[\d,]*)\s*unread\s*chat/i) ||
        aria.match(/chats[^\d]*(\d[\d,]*)\s*unread/i) ||
        aria.match(/(\d[\d,]*)\s*unread/i);
      if (m) {
        return parseInt(m[1].replace(/,/g, ""), 10);
      }

      // Check numeric badge child inside the Chats nav button
      if (/^chats\b/i.test(aria)) {
        const spans = el.querySelectorAll("span, div");
        for (const s of spans) {
          if (s.children.length === 0) {
            const txt = (s.textContent || "").trim();
            if (/^\d[\d,]*$/.test(txt)) {
              return parseInt(txt.replace(/,/g, ""), 10);
            }
          }
        }
      }
    }
    return null;
  }

  // 3. Sum unread message badges across chat rows inside #pane-side.
  function readPaneSideUnreadCount() {
    const pane = document.querySelector("#pane-side");
    if (!pane) return null;

    const seenRows = new Set();
    let total = 0;

    const badges = pane.querySelectorAll(
      'span[aria-label*="unread" i], span[data-testid="icon-unread-count"], [aria-label*="unread message" i]'
    );
    for (const badge of badges) {
      if (badge.tagName === "BUTTON" || badge.closest("button[aria-label='Unread']")) {
        continue;
      }
      const aria = (badge.getAttribute("aria-label") || "").trim();
      const testId = badge.getAttribute("data-testid") || "";
      const ariaNumMatch = aria.match(/(\d[\d,]*)\s*unread/i);
      const isMarkedUnread = /^unread$/i.test(aria);
      if (!ariaNumMatch && !isMarkedUnread && testId !== "icon-unread-count") {
        continue;
      }

      const row =
        badge.closest('[role="listitem"]') ||
        badge.closest('[role="row"]') ||
        badge.closest('[data-testid="cell-frame-container"]') ||
        badge.parentElement ||
        badge;
      if (seenRows.has(row)) continue;
      seenRows.add(row);

      if (ariaNumMatch) {
        total += parseInt(ariaNumMatch[1].replace(/,/g, ""), 10);
        continue;
      }
      const txt = (badge.textContent || "").trim();
      if (/^\d[\d,]*$/.test(txt)) {
        total += parseInt(txt.replace(/,/g, ""), 10);
        continue;
      }
      // Marked as unread without a numeric count -> count as 1
      total += 1;
    }

    return total;
  }

  function readDomUnreadCount() {
    // Prefer the sum of unread messages across #pane-side chats (e.g. 15 messages across 6 chats),
    // while using the left-rail Chats badge (unread chat count) as a floor in case unread chats
    // are scrolled outside the virtualized #pane-side viewport.
    const paneCount = readPaneSideUnreadCount();
    const navCount = readNavRailUnreadCount();
    if (paneCount !== null && navCount !== null) {
      return Math.max(paneCount, navCount);
    }
    return paneCount !== null ? paneCount : navCount;
  }

  function syncTitle() {
    // Prefer DOM unread count whenever the chat UI is mounted so transient
    // navigator.setAppBadge / clearAppBadge calls never oscillate the title count.
    const domCount = readDomUnreadCount();
    if (domCount !== null) {
      applyTitle(domCount);
    } else if (badgeApiCount !== null) {
      applyTitle(badgeApiCount);
    }
  }

  window.__whatsappBadgeDebug = () => ({
    badgeApiCount,
    badgeApiEverPositive,
    currentCount,
    navCount: readNavRailUnreadCount(),
    paneCount: readPaneSideUnreadCount(),
    title: document.title,
  });

  function startObservers() {
    const head = document.head || document.documentElement;
    if (head) {
      new MutationObserver(() => {
        if (currentCount > 0 && !document.title.startsWith(`(${currentCount}) `)) {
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
