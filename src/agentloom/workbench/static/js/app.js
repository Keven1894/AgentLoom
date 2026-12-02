// Router: #overview, #graph, #graph/<node id>, #table, #table/<node id>, #proposals, #timeline.
import { api } from './util.js';
import { renderOverview } from './overview.js';
import { showKnowledge } from './graph.js';
import { renderProposals, renderTimeline } from './proposals.js';

const loaded = new Set();

function route() {
  const hash = decodeURIComponent(location.hash.replace(/^#/, '')) || 'overview';
  const [head, ...rest] = hash.split('/');
  const nodeId = rest.join('/');
  const panel = head === 'table' ? 'graph' : head;
  const known = ['overview', 'graph', 'proposals', 'timeline'];
  const active = known.includes(panel) ? panel : 'overview';

  document.querySelectorAll('nav a').forEach(a => a.classList.toggle('active', a.dataset.panel === active));
  document.querySelectorAll('.panel').forEach(p => p.classList.toggle('active', p.id === `panel-${active}`));

  const target = document.getElementById(`panel-${active}`);
  if (active === 'graph') {
    showKnowledge(head === 'table' ? 'table' : 'graph', nodeId);
  } else if (!loaded.has(active)) {
    loaded.add(active);
    ({ overview: renderOverview, proposals: renderProposals, timeline: renderTimeline })[active](target);
  }
}

async function header() {
  try {
    const o = await api('/api/overview');
    document.getElementById('instance-name').textContent = o.instance.name || '';
    document.title = `${o.instance.name} · AgentLoom workbench`;
    const n = o.totals.pending_proposals;
    document.getElementById('proposal-count').textContent = n ? String(n) : '';
  } catch { /* the Overview panel shows the error */ }
}

window.addEventListener('hashchange', route);
header();
route();
