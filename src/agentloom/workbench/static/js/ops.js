// Operations (mode C): my messages, tasks, projects and team, read by the workbench process
// from the instance's MCP service with the instance's token. Read-only; the token never
// reaches this page. #ops, #ops/message/<id>.
import { api, clear, el, markdown } from './util.js';

const SECTIONS = [
  ['messages', 'Messages'],
  ['tasks', 'Tasks'],
  ['projects', 'Projects'],
  ['team', 'Team'],
];

function stateNote(state, message) {
  const hint = {
    no_token: 'The workbench has no token for the service.',
    unavailable: 'The service did not answer.',
    refused: 'This panel is refused: it may only call tools the service announces as read-only.',
    unconfigured: 'Not configured.',
  }[state] || 'The service returned an error.';
  return el('p.error', `${hint} ${message || ''}`.trim());
}

async function get(path) {
  const r = await fetch(path, { headers: { 'X-AgentLoom-Workbench': '1' } });
  const body = await r.json().catch(() => ({ error: `HTTP ${r.status}` }));
  return { ok: r.ok, body };
}

function table(rows, columns) {
  if (!rows.length) return el('p.empty', 'Nothing here.');
  return el('table.ops',
    el('thead', el('tr', columns.map(([, label]) => el('th', label)))),
    el('tbody', rows.map(row => el('tr', columns.map(([key, , link]) =>
      el('td', link && row[key] ? el('a', { href: link(row) }, row[key]) : (row[key] || '')))))));
}

const COLUMNS = {
  messages: [['title', 'Title', r => `#ops/message/${encodeURIComponent(r.id)}`], ['from', 'From'], ['to', 'To'],
             ['status', 'Status'], ['date', 'Date']],
  tasks: [['title', 'Task'], ['status', 'Status'], ['project', 'Project'], ['date', 'Date']],
  projects: [['title', 'Project'], ['status', 'Status'], ['date', 'Updated']],
  team: [['title', 'Name'], ['status', 'Role'], ['id', 'Id']],
};

async function section(name, label, configured) {
  const box = el('div.card', el('div.title', label));
  if (!configured.includes(name)) {
    box.append(el('p.muted', 'Not configured for this instance.'));
    return box;
  }
  const { ok, body } = await get(`/api/ops/${name}`);
  if (!ok) box.append(stateNote(body.state, body.error));
  else box.append(el('div.meta', `${body.count} · ${body.tool}`), table(body.rows, COLUMNS[name]));
  return box;
}

async function message(panel, id) {
  clear(panel, el('p.muted', 'Loading…'));
  const { ok, body } = await get(`/api/ops/message?id=${encodeURIComponent(id)}`);
  if (!ok) { clear(panel, el('p', el('a', { href: '#ops' }, '← Operations')), stateNote(body.state, body.error)); return; }
  const m = body.message;
  clear(panel,
    el('p', el('a', { href: '#ops' }, '← Operations')),
    el('h2', m.title || m.id || 'Message'),
    el('div.meta', [m.from && `from ${m.from}`, m.to && `to ${m.to}`, m.status, m.date].filter(Boolean).join(' · ')),
    markdown(m.text || ''),  // sanitized by DOMPurify, as every rendered document
    m.replies.length ? el('h3', `Replies (${m.replies.length})`) : '',
    m.replies.map(r => el('div.card', el('div.meta', [r.author, r.date].filter(Boolean).join(' · ')),
                                     markdown(r.text || ''))));
}

export async function showOps(panel, sub) {
  const [kind, ...rest] = (sub || '').split('/');
  if (kind === 'message' && rest.length) { await message(panel, rest.join('/')); return; }
  clear(panel, el('p.muted', 'Loading…'));
  let status;
  try { status = await api('/api/ops'); } catch (err) { clear(panel, el('p.error', String(err.message || err))); return; }
  if (!status.configured) {
    clear(panel, el('h2', 'Operations'),
      el('p.empty', 'Not configured. Add workbench.operational to .agentloom/instance.json to show your messages, ',
         'tasks, projects and team from the instance\'s service (see the workbench guide).'));
    return;
  }
  const configured = Object.keys(status.panels || {});
  const head = [el('h2', 'Operations'),
    el('p.muted', 'Read-only, from the instance\'s service with this workbench\'s token. ',
       'What you see is what the service lets that token see.')];
  if (!status.token) head.push(stateNote('no_token', ''));
  else if (status.service !== 'ok') head.push(stateNote(status.service, status.reason));
  clear(panel, head);
  if (!status.token || status.service !== 'ok') return;
  for (const [name, label] of SECTIONS) panel.append(await section(name, label, configured));
}
