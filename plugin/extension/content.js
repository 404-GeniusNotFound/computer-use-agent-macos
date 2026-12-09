/**
 * 🌐 Antigravity-OS Web Companion: Content Script
 * Extracts live interactive DOM elements with getBoundingClientRect()
 * and executes in-tab inspection and actuation commands.
 */

(() => {
  if (window.__antigravity_content_installed__) return;
  window.__antigravity_content_installed__ = true;

  function extractInteractiveElements() {
    const selector = [
      'button',
      'a[href]',
      'input',
      'textarea',
      'select',
      '[role="button"]',
      '[role="menuitem"]',
      '[role="tab"]',
      '[role="option"]',
      '[role="link"]',
      '.goog-menuitem',
      '.goog-toolbar-button',
      '[data-tooltip]',
      '[aria-label]'
    ].join(',');

    const seen = new Set();
    const nodes = document.querySelectorAll(selector);
    const elements = [];

    nodes.forEach((el, idx) => {
      if (seen.has(el)) return;
      seen.add(el);

      const style = window.getComputedStyle(el);
      if (style.display === 'none' || style.visibility === 'hidden' || style.opacity === '0') {
        return;
      }

      const rect = el.getBoundingClientRect();
      if (rect.width <= 0 || rect.height <= 0) {
        return;
      }

      // Check if partially or fully visible in viewport
      if (rect.bottom < 0 || rect.top > window.innerHeight || rect.right < 0 || rect.left > window.innerWidth) {
        if (rect.bottom < 0 || rect.top > window.innerHeight) return;
      }

      const tag = el.tagName.toLowerCase();
      const role = el.getAttribute('role') ||
        (tag === 'button' ? 'button' :
         tag === 'a' ? 'link' :
         (tag === 'input' || tag === 'textarea' || tag === 'select') ? 'input' :
         (el.classList.contains('goog-menuitem') ? 'menuitem' :
          el.classList.contains('goog-toolbar-button') ? 'button' : 'element'));

      let text = (
        el.getAttribute('aria-label') ||
        el.getAttribute('title') ||
        el.getAttribute('data-tooltip') ||
        (el.value !== undefined ? el.value : '') ||
        el.placeholder ||
        el.innerText ||
        el.textContent ||
        ''
      ).trim().replace(/\s+/g, ' ');

      const elId = el.id || el.getAttribute('aria-label') || `${tag}-${idx}`;

      elements.push({
        id: elId,
        role: role,
        text: text,
        tag: tag,
        bounds: {
          x: Math.round(rect.left * 10) / 10,
          y: Math.round(rect.top * 10) / 10,
          w: Math.round(rect.width * 10) / 10,
          h: Math.round(rect.height * 10) / 10
        },
        center: [
          Math.round((rect.left + rect.width / 2) * 10) / 10,
          Math.round((rect.top + rect.height / 2) * 10) / 10
        ]
      });
    });

    return elements;
  }

  /**
   * Defensive element resolver with multi-strategy sanitization:
   * 1. Direct getElementById
   * 2. Safe querySelector (defensively catches DOMException on invalid CSS selectors)
   * 3. XPath fallback via document.evaluate
   * 4. Attribute matching (aria-label, title, placeholder, data-tooltip)
   * 5. textContent matching (exact & trimmed, case-insensitive)
   * 6. Conversational phrase stripping fallback (e.g. "click on the submit button" -> "submit")
   */
  function findElement(target) {
    if (!target || typeof target !== 'string') return null;
    const cleanTarget = target.trim();
    if (!cleanTarget) return null;

    let elem = null;

    // Strategy 1: Direct ID lookup
    try {
      elem = document.getElementById(cleanTarget);
      if (elem) return elem;
    } catch (e) {}

    // Strategy 2: Safe CSS selector lookup
    try {
      elem = document.querySelector(cleanTarget);
      if (elem) return elem;
    } catch (e) {
      // Intentionally swallowed DOMException for invalid CSS selectors (e.g. spaces, quotes, conversational phrases)
    }

    // Strategy 3: XPath via document.evaluate
    try {
      if (typeof document.evaluate === 'function' && typeof XPathResult !== 'undefined') {
        const unquoted = cleanTarget.replace(/^['"]+|['"]+$/g, '').trim();
        const escapedTarget = unquoted.replace(/"/g, '\"');
        const lowerEscaped = escapedTarget.toLowerCase();
        const xpathQueries = [
          `//*[@id="${escapedTarget}"]`,
          `//*[@aria-label="${escapedTarget}"]`,
          `//*[contains(translate(@aria-label, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), "${lowerEscaped}")]`,
          `//*[normalize-space(text())="${escapedTarget}"]`,
          `//*[contains(normalize-space(translate(text(), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz')), "${lowerEscaped}")]`,
          `//button[contains(normalize-space(.), "${escapedTarget}")]`,
          `//a[contains(normalize-space(.), "${escapedTarget}")]`,
          `//input[@placeholder="${escapedTarget}"]`,
          `//textarea[@placeholder="${escapedTarget}"]`
        ];

        for (const xpath of xpathQueries) {
          try {
            const result = document.evaluate(xpath, document, null, XPathResult.FIRST_ORDERED_NODE_TYPE, null);
            if (result && result.singleNodeValue) {
              return result.singleNodeValue;
            }
          } catch (xe) {}
        }
      }
    } catch (e) {}

    // Strategy 4: Attribute matching (aria-label, title, placeholder, data-tooltip)
    try {
      const lowerTarget = cleanTarget.toLowerCase();
      const all = document.querySelectorAll('*');
      for (let node of all) {
        const aria = (node.getAttribute('aria-label') || '').trim();
        if (aria === cleanTarget || (aria && aria.toLowerCase() === lowerTarget)) {
          return node;
        }
        const title = (node.getAttribute('title') || '').trim();
        if (title === cleanTarget || (title && title.toLowerCase() === lowerTarget)) {
          return node;
        }
        const placeholder = (node.getAttribute('placeholder') || '').trim();
        if (placeholder === cleanTarget || (placeholder && placeholder.toLowerCase() === lowerTarget)) {
          return node;
        }
        const tooltip = (node.getAttribute('data-tooltip') || '').trim();
        if (tooltip === cleanTarget || (tooltip && tooltip.toLowerCase() === lowerTarget)) {
          return node;
        }
      }

      // Strategy 5: textContent matching
      for (let node of all) {
        const tag = node.tagName.toLowerCase();
        const isInteractive = ['button', 'a', 'span', 'p', 'label', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'div', 'li', 'strong', 'b', 'em'].includes(tag);
        if (isInteractive) {
          const text = (node.textContent || '').trim();
          if (text === cleanTarget || (text && text.toLowerCase() === lowerTarget)) {
            return node;
          }
        }
      }
    } catch (e) {}

    // Strategy 6: Conversational phrase sanitization fallback
    const stripped = cleanTarget
      .replace(/^(?:please\s+)?(?:click|press|tap|select|hit)\s+(?:on\s+)?(?:the\s+)?/i, '')
      .replace(/\s+(?:button|link|tab|input|field|icon|item)$/i, '')
      .trim();
    if (stripped && stripped !== cleanTarget) {
      return findElement(stripped);
    }

    return null;
  }

  // Handle messages forwarded by background service worker
  chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
    try {
      const action = message.action;

      if (action === 'inspect_dom') {
        const elements = extractInteractiveElements();
        sendResponse({
          status: 'ok',
          url: window.location.href,
          title: document.title,
          elements: elements
        });
      } else if (action === 'execute_js') {
        const result = window.eval(message.code);
        sendResponse({
          status: 'ok',
          result: result !== undefined ? String(result) : 'undefined'
        });
      } else if (action === 'click_element') {
        const target = message.target || message.selector || '';
        const elem = findElement(target);

        if (elem) {
          elem.scrollIntoView({ behavior: 'auto', block: 'center', inline: 'center' });
          elem.click();
          sendResponse({ status: 'ok', ok: true, clicked: true, target: target });
        } else {
          sendResponse({ status: 'error', ok: false, error: `Element not found: ${target}` });
        }
      } else if (action === 'find_element') {
        const target = message.target || message.selector || '';
        const elem = findElement(target);

        if (elem) {
          const rect = elem.getBoundingClientRect();
          sendResponse({
            status: 'ok',
            ok: true,
            found: true,
            id: elem.id || '',
            tag: elem.tagName.toLowerCase(),
            text: (elem.textContent || '').trim().slice(0, 100),
            bounds: {
              x: Math.round(rect.left * 10) / 10,
              y: Math.round(rect.top * 10) / 10,
              w: Math.round(rect.width * 10) / 10,
              h: Math.round(rect.height * 10) / 10
            }
          });
        } else {
          sendResponse({ status: 'error', ok: false, found: false, error: `Element not found: ${target}` });
        }
      } else {
        sendResponse({ status: 'error', ok: false, error: `Unknown action: ${action}` });
      }
    } catch (err) {
      sendResponse({ status: 'error', ok: false, error: err.message });
    }
    return true; // Keep channel open for async response
  });
})();
