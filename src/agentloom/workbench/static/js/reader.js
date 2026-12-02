// Shared Markdown reader for Plans, Evaluations, Docs and Skills.
// Links are resolved against the document's folder so they stay inside the workbench:
// Markdown opens in the current panel, folders open the Docs list, images come from
// /files/, external links open in a new tab, and anything else is shown as text.
import { api, clear, el, markdown } from './util.js';

const IMAGE = /\.(png|jpe?g|gif|svg|webp)$/i;
const MARKDOWN = /\.(md|markdown)$/i;

export function resolvePath(base, href) {
  const parts = base.split('/').slice(0, -1);
  for (const seg of href.split('/')) {
    if (seg === '' || seg === '.') continue;
    if (seg === '..') { if (!parts.length) return null; parts.pop(); } else parts.push(seg);
  }
  return parts.join('/');
}

// ``base`` is the document's own path; '' resolves links from the instance root
// (conversation text, where paths are repository-relative).
export function rewrite(container, base, panel) {
  for (const a of container.querySelectorAll('a[href]')) {
    const href = a.getAttribute('href');
    if (/^(https?:|mailto:)/i.test(href)) {
      a.target = '_blank';
      a.rel = 'noopener noreferrer';
      continue;
    }
    if (href.startsWith('#') || /^[a-z][a-z0-9+.-]*:/i.test(href)) { a.removeAttribute('href'); continue; }
    const clean = decodeURIComponent(href.split('#')[0].split('?')[0]);
    const target = clean ? resolvePath(base, clean) : null;
    if (target === null) { a.removeAttribute('href'); continue; }
    if (MARKDOWN.test(target)) a.setAttribute('href', `#${panel}/${target}`);
    else if (IMAGE.test(target)) { a.setAttribute('href', `/files/${target}`); a.target = '_blank'; }
    else if (clean.endsWith('/') || !/\.[A-Za-z0-9]+$/.test(target)) a.setAttribute('href', `#docs/${target}/`);
    else {
      a.removeAttribute('href');
      a.classList.add('not-shown');
      a.title = `${target} (not shown in the workbench: Markdown and images only)`;
    }
  }
  for (const img of container.querySelectorAll('img[src]')) {
    const src = img.getAttribute('src');
    if (/^(https?:)?\/\//i.test(src)) {
      // The page loads nothing from the network; show where the image is instead.
      img.replaceWith(el('a', { href: src, target: '_blank', rel: 'noopener noreferrer' }, img.alt || src));
    } else if (!src.startsWith('data:')) {
      const target = resolvePath(base, decodeURIComponent(src.split('?')[0]));
      if (target) img.setAttribute('src', `/files/${target}`); else img.remove();
    }
  }
}

// YAML frontmatter is metadata, not prose: Markdown would turn its fences into a rule
// and a heading. It is shown as-is in a collapsed block instead.
export function splitFrontmatter(text) {
  const m = /^---\r?\n([\s\S]*?)\r?\n---[ \t]*(\r?\n|$)/.exec(text);
  return m ? [m[1], text.slice(m[0].length)] : ['', text];
}

export async function openDoc(container, path, panel) {
  clear(container, el('p.muted', `Loading ${path}…`));
  try {
    const d = await api(`/api/doc?path=${encodeURIComponent(path)}`);
    const [front, text] = splitFrontmatter(d.text);
    const body = markdown(text);
    rewrite(body, d.path, panel);
    clear(container,
      el('div.doc-head', el('h3', d.title), el('div.muted', el('code', d.path), ` · modified ${d.modified}`)),
      front ? el('details.frontmatter', el('summary', 'Frontmatter'), el('pre.json', front)) : '',
      body);
    container.scrollTop = 0;
  } catch (err) {
    clear(container, el('div.doc-head', el('h3', path)), el('p.error', err.message));
  }
}
