// Router. #overview, #graph[/<id>], #table[/<id>], #proposals, #timeline,
// #skills[/<id>], #plans[/<path>], #evaluations[/<path>], #docs[/<path or folder/>],
// #sessions[/<session id>], #transcripts[/<transcript id>[@<seq>]], #ops[/message/<id>].
import { api } from './util.js';
import { renderOverview } from './overview.js';
import { showKnowledge } from './graph.js';
import { renderProposals, renderTimeline } from './proposals.js';
import { showSkills } from './skills.js';
import { showDocs, showEvaluations, showPlans } from './content.js';
import { showSessions, showTranscripts } from './sessions.js';
import { showOps } from './ops.js';

const loaded = new Set();
const ONCE = { overview: renderOverview, proposals: renderProposals, timeline: renderTimeline };
const WITH_PATH = { skills: showSkills, plans: showPlans, evaluations: showEvaluations, docs: showDocs,
                    sessions: showSessions, transcripts: showTranscripts, ops: showOps };

function route() {
  const hash = decodeURIComponent(location.hash.replace(/^#/, '')) || 'overview';
  const [head, ...rest] = hash.split('/');
  const sub = rest.join('/');
  const panel = head === 'table' ? 'graph' : head;
  const active = panel === 'graph' || panel in ONCE || panel in WITH_PATH ? panel : 'overview';

  document.querySelectorAll('nav a').forEach(a => a.classList.toggle('active', a.dataset.panel === active));
  document.querySelectorAll('.panel').forEach(p => p.classList.toggle('active', p.id === `panel-${active}`));

  const target = document.getElementById(`panel-${active}`);
  if (active === 'graph') showKnowledge(head === 'table' ? 'table' : 'graph', sub);
  else if (active in WITH_PATH) WITH_PATH[active](target, sub);
  else if (!loaded.has(active)) { loaded.add(active); ONCE[active](target); }
}

async function header() {
  try {
    const o = await api('/api/overview');
    document.getElementById('instance-name').textContent = o.instance.title || o.instance.name || '';
    document.title = `${o.instance.title || o.instance.name} · AgentLoom workbench`;
    const n = o.totals.pending_proposals;
    document.getElementById('proposal-count').textContent = n ? String(n) : '';
  } catch { /* the Overview panel shows the error */ }
}

window.addEventListener('hashchange', route);
header();
route();
