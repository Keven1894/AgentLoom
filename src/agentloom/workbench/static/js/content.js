// W2 panels: Plans, Evaluations and Docs. Each is a list on the left and a reader on
// the right; the hash names the open document (#plans/<path>, #docs/<path>, ...).
import { api, clear, el } from './util.js';
import { openDoc } from './reader.js';

const MAX_LIST = 600;
const state = { plans: null, evaluations: null, docs: null };

function layout(panel, toolbar, wide) {
  if (!panel.querySelector('.split')) {
    clear(panel, el('div.toolbar', toolbar), el(`div.split${wide ? '.wide-list' : ''}`, el('div.list'), el('div.reader')));
  }
  return { list: panel.querySelector('.list'), reader: panel.querySelector('.reader') };
}

function markSelected(list, path) {
  list.querySelectorAll('[data-path]').forEach(n => n.classList.toggle('selected', n.dataset.path === path));
}

// --- Plans ------------------------------------------------------------------------------

export async function showPlans(panel, path) {
  if (!state.plans) {
    const search = el('input', { type: 'search', placeholder: 'Filter by title, path, status, tag' });
    const lifecycle = el('select', el('option', { value: '' }, 'All lifecycles'));
    const summary = el('span.muted', 'Loading…');
    const { list, reader } = layout(panel, [search, lifecycle, summary], true);
    state.plans = { search, lifecycle, summary, list, reader, data: null, open: '' };
    try {
      state.plans.data = await api('/api/plans');
    } catch (err) { clear(list, el('p.error', err.message)); return; }
    const counts = {};
    for (const p of state.plans.data.plans) counts[p.lifecycle] = (counts[p.lifecycle] || 0) + 1;
    lifecycle.append(...Object.keys(counts).sort().map(k => el('option', { value: k }, `${k || '(none)'} (${counts[k]})`)));
    let t;
    search.addEventListener('input', () => { clearTimeout(t); t = setTimeout(drawPlans, 150); });
    lifecycle.addEventListener('change', drawPlans);
    drawPlans();
  }
  const s = state.plans;
  if (path && path !== s.open) { s.open = path; openDoc(s.reader, path, 'plans'); }
  if (!path && !s.open) {
    const d = s.data;
    clear(s.reader, el('p.muted', d ? (d.source === 'registry'
      ? `Plans from ${d.registry}. Pick one to read it.`
      : `Plans found under ${d.dir}/ (no plan_registry.json). Pick one to read it.`) : ''));
  }
  markSelected(s.list, s.open);
}

function drawPlans() {
  const s = state.plans;
  const q = s.search.value.trim().toLowerCase();
  const life = s.lifecycle.value;
  const rows = s.data.plans.filter(p => (!life || p.lifecycle === life) &&
    (!q || [p.title, p.path, p.status, p.owner, ...(p.tags || [])].some(v => (v || '').toLowerCase().includes(q))));
  s.summary.textContent = `${rows.length} of ${s.data.plans.length} plans` +
    (s.data.source === 'registry' ? ` · from ${s.data.registry}` : ` · from ${s.data.dir}/`);
  clear(s.list, el('table',
    el('thead', el('tr', ['Date', 'Plan', 'Status', 'Lifecycle'].map(h => el('th', h)))),
    el('tbody', rows.slice(0, MAX_LIST).map(p => el('tr', {
      'data-path': p.path, class: p.path === s.open ? 'selected' : null,
      onclick: () => { location.hash = `plans/${p.path}`; },
    },
      el('td.nowrap', p.date || ''),
      el('td', p.title, p.exists ? '' : el('span.muted', ' (file missing)')),
      el('td', p.status ? (p.status.length > 120 ? p.status.slice(0, 117) + '…' : p.status) : ''),
      el('td.nowrap', p.lifecycle || ''))))),
    rows.length > MAX_LIST ? el('div.more', `First ${MAX_LIST} of ${rows.length}; narrow the filter.`) : '');
}

// --- Evaluations -------------------------------------------------------------------------

export async function showEvaluations(panel, path) {
  if (!state.evaluations) {
    const summary = el('span.muted', 'Loading…');
    const { list, reader } = layout(panel, [summary]);
    state.evaluations = { list, reader, summary, open: '' };
    let d;
    try { d = await api('/api/evaluations'); } catch (err) { clear(list, el('p.error', err.message)); return; }
    state.evaluations.data = d;
    summary.textContent = d.exists ? `${d.dir}/ · ${d.reports.length} report(s)` : `${d.dir}/ does not exist`;
    const item = (p, label) => el('li', { 'data-path': p, onclick: () => { location.hash = `evaluations/${p}`; } }, label || p);
    const groups = {};
    for (const r of d.reports) (groups[r.folder || '.'] ||= []).push(r);
    clear(list,
      d.readme ? [el('div.group', 'Registry'), el('ul.files', item(d.readme, `${d.readme} (registry)`))] : '',
      !d.exists ? el('p.muted', ' Set workbench.evaluations_dir in .agentloom/instance.json if your evaluations live elsewhere.') : '',
      Object.keys(groups).sort().map(g => [el('div.group', g === '.' ? 'Reports' : g),
        el('ul.files', groups[g].map(r => item(r.path, r.title)))]));
  }
  const s = state.evaluations;
  const target = path || s.open || (s.data && s.data.readme) || '';
  if (target && target !== s.open) { s.open = target; openDoc(s.reader, target, 'evaluations'); }
  if (!target) clear(s.reader, el('p.muted', 'No evaluations registry (README.md) found.'));
  markSelected(s.list, s.open);
}

// --- Docs ---------------------------------------------------------------------------------

export async function showDocs(panel, path) {
  if (!state.docs) {
    const search = el('input', { type: 'search', placeholder: 'Filter by path (a folder link fills this in)' });
    const summary = el('span.muted', '');
    const refresh = el('button', { type: 'button' }, 'Refresh list');
    const { list, reader } = layout(panel, [search, summary, refresh]);
    state.docs = { search, summary, list, reader, refresh, data: null, open: '' };
    let t;
    search.addEventListener('input', () => { clearTimeout(t); t = setTimeout(drawDocs, 150); });
    refresh.addEventListener('click', () => loadDocs(true));
    await loadDocs(false);
  }
  const s = state.docs;
  if (path && path.endsWith('/')) {
    s.search.value = path;
    drawDocs();
  } else if (path && path !== s.open) {
    s.open = path;
    openDoc(s.reader, path, 'docs');
  }
  if (!s.open) clear(s.reader, el('p.muted', 'Pick a document to read it. Links between documents stay in the workbench.'));
  markSelected(s.list, s.open);
}

async function loadDocs(rebuild) {
  const s = state.docs;
  s.refresh.disabled = true;
  try {
    let d = await api(`/api/docs${rebuild ? '?refresh=true' : ''}`);
    while (d.state !== 'ready') {
      s.summary.textContent = `Listing Markdown files under ${d.folders.join(', ')}…`;
      clear(s.list, el('p.muted', ' Building the list once; large folders take a few seconds.'));
      await new Promise(r => setTimeout(r, 800));
      d = await api('/api/docs');
    }
    s.data = d;
    drawDocs();
  } catch (err) {
    clear(s.list, el('p.error', err.message));
  } finally {
    s.refresh.disabled = false;
  }
}

function drawDocs() {
  const s = state.docs;
  const d = s.data;
  if (!d) return;
  const q = s.search.value.trim().toLowerCase();
  const files = d.files.filter(f => !q || f.toLowerCase().includes(q));
  s.summary.textContent = `${files.length} of ${d.files.length} Markdown files · listed at ${d.built_at} in ${d.seconds}s` +
    (d.truncated ? ` · stopped at ${d.limit}` : '');
  const item = p => el('li', { 'data-path': p, class: p === s.open ? 'selected' : null,
                               onclick: () => { location.hash = `docs/${p}`; } }, p);
  clear(s.list,
    !q && d.governance.length ? [el('div.group', 'Governance (installed packs)'),
      d.governance.map(g => [el('div.group', g.pack), el('ul.files', g.files.map(item))])] : '',
    el('div.group', q ? 'Matching files' : 'All files'),
    el('ul.files', files.slice(0, MAX_LIST).map(item)),
    files.length > MAX_LIST ? el('div.more', `First ${MAX_LIST} of ${files.length}; narrow the filter.`) : '');
}
