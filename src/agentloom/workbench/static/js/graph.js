// Knowledge graph: one data set, two views (Cytoscape graph and a sortable table),
// shared filters (text, type, graphs) and a detail pane with the node's neighbours.
import { api, clear, el } from './util.js';

const TRACK_COLORS = { knowledge: '#f59e0b', skills: '#3b82f6', behaviors: '#ef4444', docs: '#14b8a6',
                       cursor: '#94a3b8', master: '#1f2937' };
const ROLE_BORDER = { builder: '#7c3aed', domain: '#059669', master: '#1f2937' };
const COLUMNS = [['id', 'Id'], ['label', 'Name'], ['type', 'Type'], ['graph', 'Graph'],
                 ['category', 'Category'], ['status', 'Status'], ['path', 'Path']];
const MAX_TABLE_ROWS = 2000;

const state = { data: null, loading: null, view: 'graph', selected: '', sort: ['id', 1],
                cy: null, drawnKey: '', byId: new Map(), out: new Map(), inc: new Map() };
const $ = id => document.getElementById(id);

async function load() {
  if (state.data) return state.data;
  if (!state.loading) {
    state.loading = api('/api/kg').then(d => {
      state.data = d;
      for (const n of d.nodes) state.byId.set(n.id, n);
      for (const e of d.edges) {
        (state.out.get(e.source) || state.out.set(e.source, []).get(e.source)).push(e);
        (state.inc.get(e.target) || state.inc.set(e.target, []).get(e.target)).push(e);
      }
      setupFilters(d);
      return d;
    });
  }
  return state.loading;
}

function setupFilters(d) {
  const types = [...new Set(d.nodes.map(n => n.type))].sort();
  $('kg-type').append(...types.map(t => el('option', { value: t }, t)));
  const withNodes = d.graphs.filter(g => g.present && g.name !== 'master');
  clear($('kg-graph-list'), withNodes.map(g =>
    el('label', el('input', { type: 'checkbox', value: g.name, checked: true, onchange: redraw }),
       g.name, el('span.muted', ` ${g.nodes}`))));
  let timer;
  $('kg-search').addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(redraw, 200); });
  $('kg-type').addEventListener('change', redraw);
  $('view-graph').addEventListener('click', () => { location.hash = state.selected ? `graph/${state.selected}` : 'graph'; });
  $('view-table').addEventListener('click', () => { location.hash = state.selected ? `table/${state.selected}` : 'table'; });
}

function filtered() {
  const q = $('kg-search').value.trim().toLowerCase();
  const type = $('kg-type').value;
  const graphs = new Set([...$('kg-graph-list').querySelectorAll('input:checked')].map(i => i.value));
  graphs.add('master');
  return state.data.nodes.filter(n => graphs.has(n.graph) && (!type || n.type === type) &&
    (!q || [n.id, n.label, n.path, n.description, n.category].some(v => (v || '').toLowerCase().includes(q))));
}

export async function showKnowledge(view, nodeId) {
  state.view = view;
  $('view-graph').classList.toggle('active', view === 'graph');
  $('view-table').classList.toggle('active', view === 'table');
  $('kg-graph-view').classList.toggle('hidden', view !== 'graph');
  $('kg-table-view').classList.toggle('hidden', view !== 'table');
  try {
    await load();
  } catch (err) {
    clear($('kg-summary'), el('span.error', `Could not load the graphs: ${err.message}`));
    return;
  }
  state.selected = nodeId && state.byId.has(nodeId) ? nodeId : '';
  showDetail(state.selected);  // first: the pane changes the graph's width
  redraw();
}

function redraw() {
  if (!state.data) return;
  const nodes = filtered();
  const ids = new Set(nodes.map(n => n.id));
  const edges = state.data.edges.filter(e => ids.has(e.source) && ids.has(e.target));
  const dups = state.data.duplicate_ids.length;
  $('kg-summary').textContent = `${nodes.length} of ${state.data.nodes.length} nodes · ${edges.length} edges` +
    (dups ? ` · ${dups} duplicate id(s) skipped` : '');
  if (state.view === 'table') drawTable(nodes);
  else drawGraph(nodes, edges);
}

function drawTable(nodes) {
  const [key, dir] = state.sort;
  const rows = [...nodes].sort((a, b) => dir * String(a[key] || '').localeCompare(String(b[key] || '')));
  const table = $('kg-table');
  clear(table.tHead, el('tr', COLUMNS.map(([k, label]) =>
    el('th', { onclick: () => { state.sort = [k, state.sort[0] === k ? -state.sort[1] : 1]; redraw(); } },
       label, state.sort[0] === k ? (state.sort[1] > 0 ? ' ▲' : ' ▼') : ''))));
  const shown = rows.slice(0, MAX_TABLE_ROWS);
  clear(table.tBodies[0], shown.map(n => {
    const tr = el('tr', { 'data-id': n.id, onclick: () => { location.hash = `table/${n.id}`; } },
      COLUMNS.map(([k]) => el(k === 'id' ? 'td.id' : ['type', 'graph', 'status'].includes(k) ? 'td.nowrap' : 'td', n[k] || '')));
    if (n.id === state.selected) tr.classList.add('selected');
    return tr;
  }), rows.length > MAX_TABLE_ROWS ? el('tr', el('td', { colspan: COLUMNS.length },
    el('span.muted', `First ${MAX_TABLE_ROWS} of ${rows.length}; narrow the filter to see the rest.`))) : '');
  const sel = state.selected && table.querySelector(`tr[data-id="${CSS.escape(state.selected)}"]`);
  if (sel) sel.scrollIntoView({ block: 'center' });
}

function drawGraph(nodes, edges) {
  const key = nodes.map(n => n.id).join('|');
  if (state.cy && state.drawnKey === key) { focus(); return; }
  state.drawnKey = key;
  if (state.cy) state.cy.destroy();
  $('cy-note').textContent = nodes.length > 400 ? `Laying out ${nodes.length} nodes…` : '';
  state.cy = window.cytoscape({
    container: $('cy'),
    elements: [
      ...nodes.map(n => ({ data: { id: n.id, label: n.label, role: n.role, track: n.track, type: n.type } })),
      ...edges.map((e, i) => ({ data: { id: `e${i}`, source: e.source, target: e.target, label: e.label } })),
    ],
    style: [
      { selector: 'node', style: {
        'label': 'data(label)', 'font-size': 9, 'color': '#1f2328', 'text-valign': 'bottom', 'text-margin-y': 4,
        'text-max-width': 110, 'text-wrap': 'ellipsis', 'width': 18, 'height': 18, 'border-width': 2,
        'background-color': ele => TRACK_COLORS[ele.data('track')] || '#94a3b8',
        'border-color': ele => ROLE_BORDER[ele.data('role')] || '#64748b',
        'min-zoomed-font-size': 7 } },
      { selector: 'node[type = "root"]', style: { 'width': 32, 'height': 32, 'font-size': 11, 'font-weight': 'bold' } },
      { selector: 'node[role = "master"]', style: { 'width': 44, 'height': 44 } },
      { selector: 'edge', style: { 'width': 1, 'line-color': '#cbd5e1', 'target-arrow-color': '#cbd5e1',
        'target-arrow-shape': 'triangle', 'arrow-scale': 0.6, 'curve-style': 'haystack' } },
      { selector: 'node:selected', style: { 'border-width': 4, 'border-color': '#111827' } },
      { selector: '.faded', style: { 'opacity': 0.15 } },
    ],
    layout: { name: 'cose', animate: false, randomize: true, nodeRepulsion: () => 6000, idealEdgeLength: () => 50,
              numIter: nodes.length > 500 ? 600 : 1000 },
  });
  state.cy.on('tap', 'node', evt => { location.hash = `graph/${evt.target.id()}`; });
  state.cy.on('tap', evt => { if (evt.target === state.cy) location.hash = 'graph'; });
  $('cy-note').textContent = '';
  legend(nodes);
  focus();
}

// Fill = the node's track (which kind of graph it is in); border = its role.
function legend(nodes) {
  const tracks = [...new Set(nodes.map(n => n.track))].sort();
  const roles = [...new Set(nodes.map(n => n.role))].filter(r => r !== 'master').sort();
  const row = (style, label) => el('div.legend-row', el('span.legend-dot', { style }), label);
  clear($('cy-legend'),
    el('div.legend-title', 'Fill: track'),
    tracks.map(t => row(`background:${TRACK_COLORS[t] || '#94a3b8'}`, t)),
    el('div.legend-title', 'Border: role'),
    roles.map(r => row(`background:#fff;border:3px solid ${ROLE_BORDER[r] || '#64748b'}`, r)));
}

function focus() {
  const cy = state.cy;
  if (!cy) return;
  cy.elements().removeClass('faded').unselect();
  if (!state.selected) return;
  const node = cy.getElementById(state.selected);
  if (!node.nonempty()) return;
  node.select();
  const hood = node.closedNeighborhood();
  cy.elements().not(hood).addClass('faded');
  // Fit the neighbourhood, but never zoom in past normal size: a node with one
  // neighbour would otherwise fill the screen.
  cy.resize();  // the detail pane may have just narrowed the graph area
  const bb = hood.boundingBox();
  const fitZoom = Math.min((cy.width() - 120) / Math.max(bb.w, 1), (cy.height() - 120) / Math.max(bb.h, 1));
  cy.animate({ zoom: Math.min(fitZoom, 1.2), center: { eles: hood }, duration: 250 });
}

function nodeLink(id) {
  const n = state.byId.get(id);
  return el('a', { onclick: () => { location.hash = `${state.view}/${id}`; } }, n ? n.label : id);
}

function showDetail(id) {
  const pane = $('kg-detail');
  const n = id && state.byId.get(id);
  if (!n) { pane.classList.add('hidden'); return; }
  pane.classList.remove('hidden');
  const out = state.out.get(id) || [];
  const inc = state.inc.get(id) || [];
  const rel = (list, end) => list.length
    ? el('ul', list.slice(0, 200).map(e => el('li', el('span.muted', `${e.label} `), nodeLink(e[end]))))
    : el('p.muted', 'none');
  clear(pane,
    el('button.close', { type: 'button', onclick: () => { location.hash = state.view; } }, '×'),
    el('h3', n.label),
    el('div', el(`span.pill.${n.role}`, n.role), el('span.pill', n.type), el('span.pill', n.graph)),
    el('dl.kv',
      el('dt', 'Id'), el('dd', el('code', n.id)),
      n.category ? [el('dt', 'Category'), el('dd', n.category)] : '',
      n.status ? [el('dt', 'Status'), el('dd', n.status)] : '',
      n.path ? [el('dt', 'Path'), el('dd', el('code', n.path))] : '',
      el('dt', 'Link'), el('dd', el('a', { href: `#${state.view}/${encodeURIComponent(n.id)}` }, `#${state.view}/${n.id}`))),
    n.description ? el('p', n.description) : '',
    el('h2', `Outgoing (${out.length})`), rel(out, 'target'),
    el('h2', `Incoming (${inc.length})`), rel(inc, 'source'),
  );
}
