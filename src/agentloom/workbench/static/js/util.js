// Shared helpers. Every value from the instance is inserted as text; the only
// HTML insertion is rendered Markdown, which goes through DOMPurify.

export async function api(path) {
  const r = await fetch(path, { headers: { 'X-AgentLoom-Workbench': '1' } });
  const body = await r.json().catch(() => ({ error: `HTTP ${r.status}` }));
  if (!r.ok) throw new Error(body.error || `HTTP ${r.status}`);
  return body;
}

// el('div.card', {title: 'x'}, child, 'text', ...)
export function el(spec, attrs, ...children) {
  const [tag, ...classes] = spec.split('.');
  const node = document.createElement(tag || 'div');
  if (classes.length) node.className = classes.join(' ');
  if (attrs && (typeof attrs !== 'object' || attrs instanceof Node || Array.isArray(attrs))) {
    children.unshift(attrs);
    attrs = null;
  }
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k.startsWith('on')) node.addEventListener(k.slice(2), v);
    else node.setAttribute(k, v === true ? '' : String(v));
  }
  append(node, children);
  return node;
}

function append(node, children) {
  for (const c of children) {
    if (c === undefined || c === null || c === false) continue;
    if (Array.isArray(c)) append(node, c);
    else node.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
}

export function clear(node, ...children) {
  node.replaceChildren();
  append(node, children);
  return node;
}

export function status(text, cls) {
  return el(`span.status.${cls || text}`, text);
}

export function command(text) {
  const button = el('button', {
    type: 'button',
    onclick: async () => {
      try { await navigator.clipboard.writeText(text); button.textContent = 'copied'; }
      catch { button.textContent = 'select and copy'; }
      setTimeout(() => { button.textContent = 'copy'; }, 1500);
    },
  }, 'copy');
  return el('div.cmd', el('code', text), button);
}

export function markdown(text) {
  const div = el('div.markdown');
  // marked turns Markdown into HTML; DOMPurify removes scripts, handlers and unsafe URLs.
  div.innerHTML = window.DOMPurify.sanitize(window.marked.parse(String(text || '')));
  return div;
}

export function failure(panel, err) {
  clear(panel, el('p.error', `Could not load: ${err.message || err}`));
}
