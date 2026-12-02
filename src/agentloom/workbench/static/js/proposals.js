import { api, clear, command, el, failure, markdown } from './util.js';

function justification(log) {
  const m = (log || '').match(/## Justification[^\n]*\n+([\s\S]+?)(\n## |$)/);
  return m ? m[1].trim() : '';
}

export async function renderProposals(panel) {
  clear(panel, el('p.muted', 'Loading…'));
  let items;
  try { items = await api('/api/proposals'); } catch (err) { failure(panel, err); return; }
  if (!items.length) {
    clear(panel, el('h2', 'Pending proposals'),
      el('p.empty', 'No pending proposals. An agent proposes a node with ',
         el('code', 'python -m agentloom.kg.propose_node'), '; it appears here for review.'));
    return;
  }
  clear(panel, el('h2', `Pending proposals (${items.length})`),
    el('p.muted', 'Review here; accept or reject in a terminal at the instance root. The accept command validates the graph and rolls back on failure.'),
    items.map(p => {
      const why = justification(p.update_log_text);
      return el('div.card',
        el('div.title', p.node_id || p.slug, ' ', el('span.pill', p.node_type || '?')),
        el('div.meta', p.filename, p.update_log_filename ? ` · ${p.update_log_filename}` : ' · no UPDATE_LOG yet'),
        why ? markdown(why) : '',
        el('details', el('summary', 'Proposed node (JSON)'), el('pre.json', JSON.stringify(p.node, null, 2))),
        p.update_log_text ? el('details', el('summary', 'UPDATE_LOG'), markdown(p.update_log_text)) : '',
        command(p.commands.dry_run),
        command(p.commands.accept),
        command(p.commands.reject),
      );
    }));
}

export async function renderTimeline(panel) {
  clear(panel, el('p.muted', 'Loading…'));
  let items;
  try { items = await api('/api/timeline'); } catch (err) { failure(panel, err); return; }
  if (!items.length) {
    clear(panel, el('h2', 'Timeline'),
      el('p.empty', 'No graph changes recorded yet. Each proposal, accept and reject leaves an UPDATE_LOG here.'));
    return;
  }
  clear(panel, el('h2', `Timeline (${items.length})`),
    items.map(e => el('div.card',
      el('div.title', e.title, ' ', el(`span.pill.kind-${e.kind}`, e.kind || '?')),
      el('div.meta', `${e.date} · ${e.filename}`),
      el('details', el('summary', 'Full entry'), markdown(e.text)),
    )));
}
