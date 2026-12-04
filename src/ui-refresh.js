/* Patch refresh output in place: polling must not recreate focused controls,
   restart CSS animations, collapse details, or reset scroll containers. */
(function (root) {
  'use strict';
  const key = n => n.nodeType === 1 ? n.id || n.getAttribute('data-key') ||
    (n.tagName === 'OPTION' ? n.getAttribute('value') : n.tagName === 'A' ? n.getAttribute('href') : null) : null;
  const same = (a, b) => a.nodeType === b.nodeType && a.nodeName === b.nodeName && key(a) === key(b);
  function children(host, source) {
    let cursor = host.firstChild;
    for (const fresh of Array.from(source.childNodes)) {
      let current = cursor;
      if (!current || !same(current, fresh)) {
        current = null;
        if (key(fresh)) {
          for (let n = cursor; n; n = n.nextSibling) {
            if (same(n, fresh)) { current = n; break; }
          }
        }
        if (!current) current = fresh.cloneNode(true);
        if (current.parentNode === host && host.moveBefore) host.moveBefore(current, cursor);
        else host.insertBefore(current, cursor);
      }
      patch(current, fresh);
      cursor = current.nextSibling;
    }
    while (cursor) { const next = cursor.nextSibling; cursor.remove(); cursor = next; }
  }
  function patch(current, fresh) {
    if (current.nodeType !== 1) {
      if (current.nodeValue !== fresh.nodeValue) current.nodeValue = fresh.nodeValue;
      return;
    }
    const focused = current === current.ownerDocument.activeElement;
    const preserve = name => (current.tagName === 'DETAILS' && name === 'open') ||
      (focused && ['value', 'checked', 'selected'].includes(name));
    for (const attr of Array.from(current.attributes))
      if (!preserve(attr.name) && !fresh.hasAttribute(attr.name)) current.removeAttribute(attr.name);
    for (const attr of Array.from(fresh.attributes))
      if (!preserve(attr.name) && current.getAttribute(attr.name) !== attr.value) current.setAttribute(attr.name, attr.value);
    if (focused && /^(INPUT|SELECT|TEXTAREA)$/.test(current.tagName)) return;
    children(current, fresh);
    if (!focused) {
      if ('checked' in current && current.checked !== fresh.checked) current.checked = fresh.checked;
      if (current.tagName === 'OPTION') {
        if (current.selected !== fresh.selected) current.selected = fresh.selected;
      } else if ('value' in current && current.value !== fresh.value) {
        current.value = fresh.value;
      }
    }
  }
  root.AutoGuardUI = {
    // Caller contract: markup is application-owned; escape every external text/attribute.
    // This reconciler preserves controls and handlers; it is not an HTML sanitizer.
    html(host, html) {
      if (!host) return;
      html = String(html ?? '');
      // Cache requested markup, since browser serialization normalizes HTML.
      if (host._refreshHTML === html && !host.querySelector('input, select, textarea, option')) return;
      const focused = host.contains(host.ownerDocument.activeElement) ? host.ownerDocument.activeElement : null;
      const selection = focused && typeof focused.selectionStart === 'number' ? [focused.selectionStart, focused.selectionEnd] : null;
      // Parse in the target context (notably tbody/tr/select).
      const context = host.cloneNode(false); context.innerHTML = html;
      children(host, context); host._refreshHTML = html;
      if (focused && focused.isConnected && host.ownerDocument.activeElement !== focused) {
        focused.focus({preventScroll:true});
        if (selection) focused.setSelectionRange(...selection);
      }
    }
  };
})(window);
