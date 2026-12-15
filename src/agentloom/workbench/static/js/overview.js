import { api, clear, command, el, failure, status } from './util.js';

function compareVersions(a, b) {
  const pa = String(a).split(/[.+-]/).map(x => parseInt(x, 10) || 0);
  const pb = String(b).split(/[.+-]/).map(x => parseInt(x, 10) || 0);
  for (let i = 0; i < Math.max(pa.length, pb.length); i++) {
    if ((pa[i] || 0) !== (pb[i] || 0)) return (pa[i] || 0) < (pb[i] || 0) ? -1 : 1;
  }
  return 0;
}

function versionRow(label, v) {
  let note = '';
  if (v.recorded && v.installed) {
    const c = compareVersions(v.installed, v.recorded);
    // Newer package than the manifest: the instance has not been upgraded yet.
    if (c > 0) note = [' ', status('run agentloom upgrade', 'warn')];
    // Older package than the manifest: this machine's install is behind the instance.
    if (c < 0) note = [' ', status('installed package is older; update it', 'warn')];
  }
  return [
    el('dt', label),
    el('dd', v.installed ? `installed ${v.installed}` : 'not installed',
       v.recorded ? ` · manifest records ${v.recorded}` : '', note),
  ];
}

function graphsTable(o) {
  const rows = o.graphs.map(g => el('tr',
    el('td', el('code', g.name)),
    el('td', g.declared ? el('code', g.path) : el('span.muted', 'none (declared absent)')),
    el('td', g.error ? status('unreadable', 'fail') : !g.declared ? status('absent', 'ok')
                     : g.present ? status('present', 'ok') : status('missing', 'fail')),
    el('td', g.name === 'master' ? el('span.muted', '—') : String(g.nodes)),
    el('td', g.error ? el('span.error', g.error) : ''),
  ));
  return el('table.plain',
    el('thead', el('tr', ['Graph', 'File', 'State', 'Nodes', ''].map(h => el('th', h)))),
    el('tbody', rows));
}

function managedFiles(m) {
  if (!m.available) return el('p.muted', m.reason);
  const files = m.files.length
    ? el('table.plain',
        el('thead', el('tr', el('th', 'File'), el('th', 'State'))),
        el('tbody', m.files.map(f => el('tr', el('td', el('code', f.path)), el('td', status(f.action))))))
    : el('p.muted', 'The manifest records no framework-managed files.');
  const summary = m.conflicts
    ? el('p', status(`${m.conflicts} conflict(s)`, 'conflict'), ' edited here and changed upstream; ',
         el('code', 'agentloom upgrade'), ' writes the new version beside each as ', el('code', '<file>.agentloom-new'), '.')
    : m.stale
      ? el('p', status(`${m.stale} to update`, 'warn'), ' Run the command below.')
      : el('p', status('current', 'ok'), ' Every framework-managed file matches this AgentLoom version or was kept on purpose.');
  return el('div', summary, files,
    m.retired.length ? el('p.muted', `No longer produced by the framework: ${m.retired.join(', ')}`) : '',
    m.packs ? el('p.muted', m.packs) : '',
    m.stale ? command('agentloom upgrade') : '');
}

function checksBlock() {
  const out = el('div');
  const button = el('button', { type: 'button' }, 'Run the validators');
  button.addEventListener('click', async () => {
    button.disabled = true;
    clear(out, el('p.muted', 'Running the schema, integrity, Tier-A and skill-contract validators…'));
    try {
      const rows = await api('/api/checks');
      clear(out, el('table.plain',
        el('thead', el('tr', el('th', 'Check'), el('th', 'Result'), el('th', 'Last line'))),
        el('tbody', rows.map(r => el('tr', el('td', r.check), el('td', status(r.status)), el('td', el('code', r.detail)))))));
    } catch (err) {
      clear(out, el('p.error', err.message));
    } finally {
      button.disabled = false;
    }
  });
  return el('div', el('p.muted', 'The validators run as separate processes and take a few seconds, so they run only when asked. ',
    'They read the instance and change nothing.'), button, out);
}

function copyButton(label, text) {
  const button = el('button', { type: 'button' }, label);
  button.addEventListener('click', async () => {
    try { await navigator.clipboard.writeText(text); button.textContent = 'copied'; }
    catch { button.textContent = 'select and copy'; }
    setTimeout(() => { button.textContent = label; }, 1500);
  });
  return button;
}

const CITE_FORMATS = [['bibtex', 'BibTeX'], ['apa', 'APA'], ['methods', 'Methods sentence']];

async function citeBlock() {
  let c;
  try { c = await api('/api/cite'); } catch (err) { return el('p.error', `Could not load: ${err.message || err}`); }
  return el('div',
    el('p.muted', 'How to cite the software this instance uses, at the versions installed here. ',
      'The same text as ', el('code', 'agentloom cite'), '.'),
    el('p', c.components.map(x => [`${x.name} ${x.version} `,
      x.exact ? status('version DOI', 'ok') : status('concept DOI', 'warn'), '  '])),
    c.notes.map(n => el('p.muted', n)),
    el('p', CITE_FORMATS.map(([key, label]) => [copyButton(`Copy ${label}`, c.formats[key]), ' '])),
    el('details', el('summary', 'Show the text'),
      CITE_FORMATS.map(([key, label]) => [el('h3', label), el('pre.cite', c.formats[key])])));
}

export async function renderOverview(panel) {
  clear(panel, el('p.muted', 'Loading…'));
  let o;
  try { o = await api('/api/overview'); } catch (err) { failure(panel, err); return; }

  const manifest = o.manifest.present
    ? el('code', o.manifest.path)
    : el('span', status(o.manifest.error ? 'invalid' : 'none', 'fail'), ' ', o.manifest.error || 'run ',
         o.manifest.error ? '' : el('code', 'agentloom adopt --write'), o.manifest.error ? '' : ' or ', o.manifest.error ? '' : el('code', 'agentloom init'));

  const cite = await citeBlock();
  clear(panel,
    el('h2', 'Instance'),
    el('div.grid',
      el('div.card', el('dl.kv',
        el('dt', 'Name'), el('dd', o.instance.name || '—'),
        el('dt', 'Id'), el('dd', el('code', o.instance.id || '—')),
        el('dt', 'Root'), el('dd', el('code', o.root)),
        el('dt', 'Manifest'), el('dd', manifest),
        el('dt', 'Provisioned'), el('dd', o.template
          ? [o.template.name, o.template.version, o.template.provisioned_from && `(${o.template.provisioned_from})`]
              .filter(Boolean).join(' ') || '—'
          : '—'),
      )),
      el('div.card', el('dl.kv',
        versionRow('AgentLoom', o.framework.agentloom),
        versionRow('Runtime', o.framework.agentloom_runtime),
        el('dt', 'Editors'), el('dd', o.hosts.length ? o.hosts.join(', ') : '—'),
        el('dt', 'Packs'), el('dd', o.packs.length ? o.packs.map(p => `${p.id}${p.version ? ' ' + p.version : ''}`).join(', ') : '—'),
        el('dt', 'Session mode'), el('dd', o.session_mode
          ? [status(o.session_mode.mode, o.session_mode.mode === 'active' ? 'ok' : o.session_mode.mode === 'incognito' ? 'warn' : 'fail'),
             ' ', el('span.muted', o.session_mode.source || '')] : '—'),
        el('dt', 'Routing'), el('dd', o.routing && o.routing.configured
          ? [status(o.routing.mode || 'dormant', o.routing.mode === 'active' ? 'ok' : o.routing.mode === 'incognito' ? 'warn' : 'fail'),
             o.routing.domain ? ` · ${o.routing.domain}` : '',
             o.routing.error ? [' ', el('span.error', o.routing.error)] : '']
          : el('span.muted', 'not configured')),
      )),
      el('div.card', el('dl.kv',
        el('dt', 'Graph nodes'), el('dd', el('a', { href: '#table' }, String(o.totals.nodes))),
        el('dt', 'Edges'), el('dd', String(o.totals.edges)),
        el('dt', 'Duplicate ids'), el('dd', o.totals.duplicate_ids ? status(String(o.totals.duplicate_ids), 'warn') : '0'),
        el('dt', 'Pending proposals'), el('dd', el('a', { href: '#proposals' }, String(o.totals.pending_proposals))),
      )),
    ),
    el('h2', 'Cite'),
    el('div.card', cite),
    el('h2', 'Workbench folders'),
    el('div.card', el('dl.kv',
      el('dt', 'Plans'), el('dd', el('code', o.workbench.plans_dir)),
      el('dt', 'Evaluations'), el('dd', el('code', o.workbench.evaluations_dir)),
      el('dt', 'Docs'), el('dd', o.workbench.docs_dirs.map(d => el('code', d + ' '))),
      el('dt', 'Source'), el('dd', o.workbench.configured ? 'the workbench key in the manifest'
        : ['defaults; set ', el('code', 'workbench'), ' in ', el('code', o.manifest.path), ' to change them']))),
    el('h2', `Knowledge graphs (${o.kg_dir})`),
    graphsTable(o),
    el('h2', 'Framework-managed files'),
    managedFiles(o.managed_files),
    el('h2', 'Validators'),
    checksBlock(),
  );
}
