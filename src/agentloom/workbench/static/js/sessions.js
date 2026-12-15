// Sessions (#sessions[/<session id>]) and Transcripts (#transcripts[/<id>[@<seq>]]).
// Working-session memory through agentloom-runtime; read-only, actions are commands to copy.
import { api, clear, command, el, markdown, status } from './util.js';
import { rewrite } from './reader.js';

// Conversation text links to repository paths and to the web; keep both inside the rules.
function turnText(text) {
  const body = markdown(text || '');
  rewrite(body, '', 'docs');
  return body;
}

const S = { data: null, loading: null, open: '', view: 'full', panel: null };
const T = { built: false, open: '', page: null, mode: 'list' };

function when(iso) {
  return iso ? String(iso).replace('T', ' ').slice(0, 16) : '—';
}

function unavailable(panel, reason, hint) {
  clear(panel, el('div.card', el('div.title', 'Session memory is not available here'),
    el('p', reason), hint || ''));
}

function modeStatus(mode) {
  if (!mode) return '';
  const cls = mode.mode === 'active' ? 'ok' : mode.mode === 'incognito' ? 'warn' : 'fail';
  return status(`mode: ${mode.mode}`, cls);
}

// --- Sessions ---------------------------------------------------------------------------

export async function showSessions(panel, id) {
  S.panel = panel;
  if (!S.loading) {
    clear(panel, el('p.muted', ' Loading…'));
    const q = S.view === 'cropped' ? '?view=cropped' : '';
    S.loading = api(`/api/sessions${q}`).then(d => { S.data = d; if (d.available) build(panel); });
  }
  try { await S.loading; } catch (err) { clear(panel, el('p.error', ` ${err.message}`)); S.loading = null; return; }
  const d = S.data;
  if (!d.available) {
    const title = d.kind === 'dormant' ? 'Session memory is dormant' : 'Session memory is not available here';
    const hint = d.kind === 'runtime_missing' ? command('pip install agentloom[runtime]')
      : d.kind === 'dormant' ? el('p.muted', 'No session store or service request was sent.')
      : el('p.muted', 'The workbench never creates a store; it shows the one this instance already uses.');
    clear(panel, el('div.card', el('div.title', title), el('p', d.reason), hint));
    return;
  }
  S.open = id || '';
  markTree();
  detail();
}

function switchView(nextView) {
  if (S.view === nextView) return;
  S.view = nextView;
  S.loading = null;
  if (S.panel) showSessions(S.panel, S.open);
}

function build(panel) {
  const d = S.data;
  const id = d.identity;
  const viewSwitch = el('div.seg', { role: 'group', 'aria-label': 'Session detail view' },
    el('button', { type: 'button', class: S.view === 'full' ? 'active' : '', onclick: () => switchView('full') }, 'Full'),
    el('button', { type: 'button', class: S.view === 'cropped' ? 'active' : '', onclick: () => switchView('cropped') }, 'Cropped'));
  const toolbar = el('div.toolbar',
    el('span', el('b', id.agent_id), el('span.muted', ` · lane ${id.lane}`, id.operator_id ? ` · operator ${id.operator_id}` : '')),
    modeStatus(d.mode),
    d.routing && d.routing.configured && d.routing.domain
      ? el('span.pill', `domain: ${d.routing.domain}${d.routing.visibility ? ` (${d.routing.visibility})` : ''}`) : '',
    viewSwitch,
    el('span.muted', `${d.store.label} · workspace ${id.workspace_key}`),
    el('span.muted', `${d.sessions.length} session(s)`));
  const banner = d.mode && d.mode.notice
    ? el('div.card', el('span.muted', d.mode.notice)) : '';
  const node = s => el('li',
    el('div.sess', { 'data-path': s.session_id, onclick: e => { e.stopPropagation(); location.hash = `sessions/${s.session_id}`; } },
      status(s.status, s.status === 'open' ? 'ok' : s.status === 'parked' ? 'warn' : ''),
      ' ', el('span', s.title || s.session_id.slice(0, 8)),
      el('div.muted.small', `${s.lane} · ${when(s.last_checkpoint_at || s.updated_at)}`,
        s.fork_reason ? ` · fork: ${s.fork_reason}` : '')),
    s.children && s.children.length ? el('ul.tree', s.children.map(node)) : '');
  clear(panel, toolbar, banner, el('div.split', el('div.list',
    el('div.group', 'Sessions in this workspace (forks nested)'),
    el('ul.tree', d.tree.map(node))), el('div.reader')));
  S.list = panel.querySelector('.list');
  S.reader = panel.querySelector('.reader');
}

function markTree() {
  if (!S.list) return;
  S.list.querySelectorAll('[data-path]').forEach(n => n.classList.toggle('selected', n.dataset.path === S.open));
}

function resumeCard() {
  const d = S.data;
  if (!d.resume) {
    return el('div', el('h2', 'Resume'), el('p.muted', 'No session for this identity and lane yet.'),
      command(d.commands.resume));
  }
  const r = d.resume;
  return el('div',
    el('h2', d.cropped ? 'Resume (cropped view)' : 'Resume (what an agent sees at the start of a session)'),
    d.cropped
      ? el('p.muted', 'Cropped view hides private host details, device lane IDs, and free-text session notes.')
      : el('pre.json', r.text),
    r.other_lanes.length ? [el('h2', `Other open lanes (${r.other_lanes.length})`),
      el('table.plain', el('thead', el('tr', ['Lane', 'Title', 'Last active', ''].map(h => el('th', h)))),
        el('tbody', r.other_lanes.map(l => el('tr',
          el('td', el('a', { href: `#sessions/${l.session_id}` }, l.lane)), el('td', l.title || ''),
          el('td.nowrap', when(l.last_active_at)), el('td', l.stale ? status('stale', 'warn') : '')))))] : '',
    el('h2', 'Commands'),
    command(d.commands.resume), command(d.commands.checkpoint), command(d.commands.new_lane), command(d.commands.list));
}

async function detail() {
  if (!S.open) { clear(S.reader, resumeCard()); return; }
  clear(S.reader, el('p.muted', 'Loading…'));
  let s;
  const q = S.view === 'cropped' ? '?view=cropped' : '';
  try { s = await api(`/api/sessions/${encodeURIComponent(S.open)}${q}`); } catch (err) {
    clear(S.reader, el('p.error', err.message)); return;
  }
  const r = s.session;
  const link = x => el('a', { href: `#sessions/${x.session_id}` }, x.title || x.session_id.slice(0, 8));
  const created = s.cropped ? when(r.created_at) : `${when(r.created_at)} on ${r.host_hint || '?'} (${r.ide_hint || '?'})`;
  const decisionTotal = s.decision_count !== undefined ? s.decision_count : s.decisions.length;
  clear(S.reader,
    el('div.doc-head', el('h3', r.title || r.session_id),
      el('div', status(r.status, r.status === 'open' ? 'ok' : 'warn'), ' ', el('span.pill', r.lane),
        s.cropped ? [' ', el('span.pill', 'cropped')] : '')),
    el('dl.kv',
      el('dt', 'Id'), el('dd', el('code', r.session_id)),
      el('dt', 'Created'), el('dd', created),
      el('dt', 'Last checkpoint'), el('dd', when(r.last_checkpoint_at)),
      el('dt', 'Forked from'), el('dd', s.lineage.ancestors.length
        ? [link(s.lineage.ancestors[0]), r.fork_reason ? ` (${r.fork_reason})` : '', s.lineage.ancestors.length > 1
          ? el('span.muted', ` · ${s.lineage.ancestors.length} ancestors`) : ''] : '—'),
      el('dt', 'Forks'), el('dd', s.lineage.children.length ? s.lineage.children.map(c => el('div', link(c))) : '—'),
      el('dt', 'Machines'), el('dd', s.cropped ? el('span.muted', 'Hidden in cropped view')
        : s.live_hosts.length ? s.live_hosts.map(h =>
        el('div', `${h.host} (${h.ide || '?'}) · last seen ${when(h.last_seen_at)}`)) : '—')),
    el('h2', 'Commands'), Object.values(s.commands).map(command),
    el('h2', `Decisions (${decisionTotal}, including forked-from sessions)`),
    s.cropped ? el('p.muted', decisionTotal ? `${decisionTotal} decision(s) recorded (details hidden in cropped view).` : 'None recorded.')
      : s.decisions.length ? el('table.plain', el('thead', el('tr', ['When', 'Decision', ''].map(h => el('th', h)))),
      el('tbody', s.decisions.map(x => el('tr', el('td.nowrap', when(x.created_at)), el('td', x.decision),
        el('td', x.superseded_by ? status('superseded', 'warn') : ''))))) : el('p.muted', 'None recorded.'),
    el('h2', `Checkpoints (${s.checkpoints.length}, newest first)`),
    s.checkpoints.length ? s.checkpoints.map(c => el('div.card',
      el('div.meta', when(c.created_at), !s.cropped ? ` · ${c.host_hint || '?'}` : '', c.vcs_branch ? ` · ${c.vcs_branch}` : '',
        c.vcs_head ? ` @ ${String(c.vcs_head).slice(0, 8)}` : ''),
      c.next_action ? el('div', el('b', 'Next: '), c.next_action) : '',
      c.open_plan_path ? el('div', el('span.muted', 'Plan: '), el('a', { href: `#plans/${c.open_plan_path}` }, c.open_plan_path)) : '',
      c.vcs_status_summary ? el('details', el('summary', 'Working tree'), el('pre.json', String(c.vcs_status_summary))) : ''))
      : el('p.muted', 'None.'));
  S.reader.scrollTop = 0;
}

// --- Transcripts ---------------------------------------------------------------------------

export async function showTranscripts(panel, sub) {
  const [tid, seqText] = (sub || '').split('@');
  if (!T.built) {
    T.built = true;
    const search = el('input', { type: 'search', placeholder: 'Search what was said (lexical), then Enter' });
    const summary = el('span.muted', 'Loading…');
    const back = el('button', { type: 'button', class: 'hidden' }, 'All transcripts');
    clear(panel, el('div.toolbar', search, back, summary), el('div.split', el('div.list'), el('div.reader')));
    Object.assign(T, { panel, search, summary, back, list: panel.querySelector('.list'), reader: panel.querySelector('.reader') });
    search.addEventListener('keydown', e => { if (e.key === 'Enter') runSearch(); });
    back.addEventListener('click', () => { search.value = ''; listPage(0); });
    const ok = await listPage(0);
    if (!ok) return;
  }
  if (T.unavailable) return;
  if (tid && (tid !== T.open || seqText)) {
    T.open = tid;
    openTranscript(tid, seqText ? { around: Number(seqText) } : {});
  }
  if (!tid && !T.open) clear(T.reader, el('p.muted', 'Pick a conversation, or search the archive.'));
  T.list.querySelectorAll('[data-path]').forEach(n => n.classList.toggle('selected', n.dataset.path === T.open));
}

async function listPage(offset) {
  T.mode = 'list';
  T.back.classList.add('hidden');
  let d;
  try { d = await api(`/api/transcripts?offset=${offset}&limit=50`); } catch (err) {
    T.unavailable = true;
    const archive = /MySQL|archive/i.test(err.message);
    clear(T.panel, el('div.card', el('div.title', archive ? 'Transcripts need MySQL or a session service' : 'Transcripts are not available'),
      el('p', err.message)));
    return false;
  }
  T.summary.textContent = `${d.total} archived conversation(s)`;
  const items = d.items.map(t => el('li', { 'data-path': t.transcript_id, onclick: () => { location.hash = `transcripts/${t.transcript_id}`; } },
    el('div', t.title || t.source_ref), el('div.muted.small', `${when(t.captured_at)} · ${t.source_host} · ${t.turn_count} turns`)));
  clear(T.list, el('ul.files.plainfont', items),
    el('div.more', offset > 0 ? el('button', { type: 'button', onclick: () => listPage(Math.max(0, offset - 50)) }, 'Newer') : '',
      ' ', offset + d.items.length < d.total ? el('button', { type: 'button', onclick: () => listPage(offset + 50) }, 'Older') : '',
      ` ${offset + 1}–${offset + d.items.length} of ${d.total}`));
  return true;
}

async function runSearch() {
  const q = T.search.value.trim();
  if (!q) { listPage(0); return; }
  T.mode = 'search';
  T.back.classList.remove('hidden');
  clear(T.list, el('p.muted', ' Searching…'));
  let d;
  try { d = await api(`/api/archive/search?q=${encodeURIComponent(q)}&limit=40`); } catch (err) {
    clear(T.list, el('p.error', ` ${err.message}`)); return;
  }
  T.summary.textContent = `${d.hits.length} hit(s) for “${q}” (lexical)`;
  clear(T.list, d.hits.length ? el('ul.files.plainfont', d.hits.map(h => el('li', {
    'data-path': h.transcript_id, onclick: () => { location.hash = `transcripts/${h.transcript_id}@${h.seq}`; },
  }, el('div.muted.small', `${when(h.captured_at)} · ${h.source_host} · turns ${h.seq_start}–${h.seq_end}`),
     el('div', h.snippet)))) : el('p.muted', ' No hits.'));
}

async function openTranscript(tid, opts) {
  clear(T.reader, el('p.muted', 'Loading…'));
  const params = new URLSearchParams({ count: '120' });
  if (opts.around !== undefined) params.set('around', String(opts.around));
  if (opts.start !== undefined) params.set('start', String(opts.start));
  let d;
  try { d = await api(`/api/transcripts/${encodeURIComponent(tid)}?${params}`); } catch (err) {
    clear(T.reader, el('p.error', err.message)); return;
  }
  const first = d.turns.length ? d.turns[0].seq : null;
  const last = d.turns.length ? d.turns[d.turns.length - 1].seq : null;
  const nav = () => el('div.chips',
    first !== null && first > d.first_seq ? el('button', { type: 'button', onclick: () => openTranscript(tid, { start: Math.max(d.first_seq, first - 120) }) }, 'Earlier') : '',
    el('span.muted', d.turns.length ? `turns ${first}–${last} of ${d.turn_count}` : 'no turns'),
    last !== null && last < d.last_seq ? el('button', { type: 'button', onclick: () => openTranscript(tid, { start: last + 1 }) }, 'Later') : '');
  const role = r => (/^[a-z_-]+$/i.test(r) ? r : 'other');
  const hitSeq = opts.around === undefined || !d.turns.length ? null
    : d.turns.reduce((best, t) => (Math.abs(t.seq - opts.around) < Math.abs(best - opts.around) ? t.seq : best), d.turns[0].seq);
  clear(T.reader,
    el('div.doc-head', el('h3', d.title || d.record.source_ref),
      el('div.muted', `${when(d.record.captured_at)} · ${d.record.source_host} · ${d.turn_count} turns · ${d.record.redaction_count} redaction(s)`)),
    command(d.commands.replay), nav(),
    d.turns.map(t => el(`div.turn.${role(t.role)}${t.seq === hitSeq ? '.hit' : ''}`,
      el('div.role', `${t.role} · ${t.seq}`),
      t.blocks.map(b => b.type === 'tool_use'
        ? el('details.tool', el('summary', `tool: ${b.tool_name || '?'}`), el('pre.json', b.tool_input || ''))
        : turnText(b.text)))),
    nav());
  const hit = T.reader.querySelector('.turn.hit');
  if (hit) hit.scrollIntoView({ block: 'center' }); else T.reader.scrollTop = 0;
}
