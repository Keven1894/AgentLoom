// Skills: every skill file and every skill node without a file, with its contract
// problems (S1-S8 from `python -m agentloom.skills validate`), pointers and pack metadata.
import { api, clear, command, el, status } from './util.js';
import { openDoc } from './reader.js';

const S = { data: null, loading: null, open: '', invariant: '' };

const INVARIANTS = {
  S1: 'frontmatter fields', S2: 'name, description, status, audience values', S3: 'folder',
  S4: 'id resolves to one node with this path', S5: 'paths exist', S6: 'pointer files',
  S7: 'node types and unique ids', S8: 'node matches the file',
};

export async function showSkills(panel, id) {
  if (!S.loading) {
    clear(panel, el('p.muted', ' Loading…'));
    S.loading = api('/api/skills').then(data => {
      if (!data.available) throw new Error(`Skills could not be read: ${data.reason}`);
      S.data = data;
      build(panel);
    });
  }
  try { await S.loading; } catch (err) { clear(panel, el('p.error', ` ${err.message}`)); return; }
  S.open = id || '';
  draw();
  detail();
}

function build(panel) {
  const d = S.data;
  const search = el('input', { type: 'search', placeholder: 'Filter by id, name, category, path' });
  const role = el('select', el('option', { value: '' }, 'All roles'),
    [...new Set(d.skills.map(s => s.role).filter(Boolean))].sort().map(r => el('option', { value: r }, r)));
  const onlyProblems = el('input', { type: 'checkbox' });
  const summary = el('span.muted');
  const chips = el('div.chips',
    el('span.muted', `${d.findings.total} problem(s):`),
    Object.entries(d.findings.by_invariant).map(([inv, n]) => el('span.chip', {
      'data-inv': inv, title: INVARIANTS[inv] || '',
      onclick: () => { S.invariant = S.invariant === inv ? '' : inv; draw(); },
    }, `${inv} ${n}`)));
  let t;
  search.addEventListener('input', () => { clearTimeout(t); t = setTimeout(draw, 150); });
  role.addEventListener('change', draw);
  onlyProblems.addEventListener('change', draw);
  clear(panel,
    el('div.toolbar', search, role, el('label', onlyProblems, ' with problems only'), summary, chips),
    el('div.split.wide-list', el('div.list'), el('div.reader')));
  Object.assign(S, { search, role, onlyProblems, summary, chips,
                     list: panel.querySelector('.list'), reader: panel.querySelector('.reader') });
}

function draw() {
  const d = S.data;
  const q = S.search.value.trim().toLowerCase();
  const rows = d.skills.filter(s => (!S.role.value || s.role === S.role.value) &&
    (!S.onlyProblems.checked || s.problems.length) &&
    (!S.invariant || s.problems.some(p => p.invariant === S.invariant)) &&
    (!q || [s.id, s.name, s.title, s.category, s.path].some(v => (v || '').toLowerCase().includes(q))));
  S.chips.querySelectorAll('.chip').forEach(c => c.classList.toggle('active', c.dataset.inv === S.invariant));
  S.summary.textContent = `${rows.length} of ${d.skills.length} skills`;
  clear(S.list, el('table',
    el('thead', el('tr', ['Skill', 'Role', 'Category', 'Status', 'Problems'].map(h => el('th', h)))),
    el('tbody', rows.map(s => el('tr', {
      'data-path': s.id, class: s.id === S.open ? 'selected' : null,
      onclick: () => { location.hash = `skills/${s.id}`; },
    },
      el('td', el('div', s.title), el('div.muted.mono', s.id || s.path), s.has_file ? '' : el('span.muted', ' (graph node only)')),
      el('td.nowrap', s.role), el('td', s.category), el('td.nowrap', s.status),
      el('td.nowrap', s.problems.length ? status(String(s.problems.length), 'fail') : status('0', 'ok')))))));
}

function detail() {
  const d = S.data;
  const s = d.skills.find(x => x.id === S.open);
  if (!s) {
    clear(S.reader,
      el('h2', 'Skill contract'),
      el('p.muted', 'A skill file carries frontmatter (name, description, metadata.id, category, status, audience) and ',
        'resolves to exactly one node in its role\'s skills graph. The checks:'),
      el('dl.kv', Object.entries(INVARIANTS).map(([k, v]) => [el('dt', k), el('dd', v)])),
      d.findings.general.length ? [el('h2', 'Problems not tied to one skill'),
        d.findings.general.map(p => el('div.problem', el('b', p.invariant), ' ', p.message))] : '',
      el('h2', 'Check from a terminal'), command(d.command),
      el('h2', 'Where skills live'),
      el('dl.kv', el('dt', 'Files'), el('dd', el('code', `${d.config.skills_dir}/`), ` (folder = ${d.config.folder_is})`),
        el('dt', 'Graphs'), el('dd', Object.entries(d.config.graphs).map(([r, p]) => el('div', `${r}: `, el('code', p)))),
        el('dt', 'Pointers'), el('dd', d.config.pointer_dirs.length ? d.config.pointer_dirs.join(', ') : 'none configured')));
    return;
  }
  const docBox = el('div');
  clear(S.reader,
    el('div.doc-head', el('h3', s.title),
      el('div', s.role ? el(`span.pill.${s.role}`, s.role) : '', s.status ? el('span.pill', s.status) : '',
        s.category ? el('span.pill', s.category) : '', s.has_file ? '' : el('span.pill', 'graph node only'))),
    s.description ? el('p', s.description) : '',
    el('dl.kv',
      el('dt', 'Id'), el('dd', el('code', s.id || '—')),
      el('dt', 'Name'), el('dd', s.name || '—'),
      el('dt', 'File'), el('dd', s.path ? el('code', s.path) : '—'),
      el('dt', 'Audience'), el('dd', s.audience || '—'),
      el('dt', 'Graph node'), el('dd', s.node ? [`${s.node.graph} graph · `,
        el('a', { href: `#graph/${encodeURIComponent(s.id)}` }, 'show in the knowledge graph')] : 'none'),
      el('dt', 'Host pointers'), el('dd', s.pointers.length ? s.pointers.map(p => el('div', el('code', p)))
        : s.host_activation ? status('activation on, no pointer', 'warn') : 'not activated'),
      Object.keys(s.pack).length ? [el('dt', 'Pack'), el('dd', Object.entries(s.pack).map(([k, v]) =>
        el('div', el('span.muted', `${k}: `), String(v))))] : ''),
    el('h2', `Problems (${s.problems.length})`),
    s.problems.length ? s.problems.map(p => el('div.problem', el('b', p.invariant), ' ', p.message))
      : el('p.muted', 'None.'),
    docBox);
  if (s.path && /\.md$/i.test(s.path)) {
    clear(docBox, el('h2', 'Skill file'));
    const body = el('div');
    docBox.append(body);
    openDoc(body, s.path, 'docs');
  }
}
