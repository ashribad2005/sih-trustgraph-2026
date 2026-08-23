import { useCallback, useEffect, useMemo, useState } from 'react';
import CytoscapeComponent from 'react-cytoscapejs';
import cytoscape from 'cytoscape';
import { Crosshair, Minus, Plus, Search, X } from 'lucide-react';
import type { GraphData, GraphNode } from '../../types/graph';

interface FraudGraphViewerProps {
  graphData?: GraphData;
  className?: string;
}

interface InspectorNode extends GraphNode {
  metadata?: Record<string, unknown>;
}

export default function FraudGraphViewer({ graphData, className = '' }: FraudGraphViewerProps) {
  const [selectedNode, setSelectedNode] = useState<InspectorNode | null>(null);
  const [cyInstance, setCyInstance] = useState<cytoscape.Core | null>(null);
  const [showLabels, setShowLabels] = useState(true);
  const [query, setQuery] = useState('');

  const elements = useMemo((): cytoscape.ElementDefinition[] => {
    const nodes = (graphData?.nodes ?? []).map((node) => ({
      group: 'nodes' as const,
      data: {
        id: node.id,
        label: node.label,
        type: node.type,
        status: node.status,
        risk_score: Number(node.metadata?.risk_score ?? 0),
        ...node.metadata,
      },
    }));
    const edges = (graphData?.edges ?? []).map((edge, index) => ({
      group: 'edges' as const,
      data: {
        id: edge.id ?? `edge-${index}`,
        source: edge.source,
        target: edge.target,
        label: edge.label,
        type: edge.type,
        is_flagged: Boolean(edge.metadata?.is_flagged),
        amount: edge.metadata?.amount,
      },
    }));
    return [...nodes, ...edges];
  }, [graphData]);

  const stylesheet = useMemo((): Record<string, unknown>[] => [
    {
      selector: 'node',
      style: {
        label: showLabels ? 'data(label)' : '',
        color: '#cbd5e1',
        'font-size': '10px',
        'font-family': 'Inter, system-ui, sans-serif',
        'text-outline-color': '#0b1220',
        'text-outline-width': 2,
        'text-valign': 'bottom',
        'text-margin-y': 8,
        'background-color': '#64748b',
        width: 34,
        height: 34,
        'border-width': 2,
        'border-color': '#94a3b8',
      },
    },
    { selector: 'node[type = "account"]', style: { shape: 'ellipse' } },
    { selector: 'node[type = "device"]', style: { shape: 'diamond', 'background-color': '#8b5cf6', 'border-color': '#c4b5fd' } },
    { selector: 'node[type = "ip"]', style: { shape: 'hexagon', 'background-color': '#f59e0b', 'border-color': '#fde68a' } },
    { selector: 'node[status = "critical"]', style: { 'background-color': '#dc2626', 'border-color': '#fecaca', width: 46, height: 46 } },
    { selector: 'node[status = "flagged"]', style: { 'background-color': '#ef4444', 'border-color': '#fecaca', width: 42, height: 42 } },
    { selector: 'node[status = "suspicious"]', style: { 'background-color': '#d97706', 'border-color': '#fde68a' } },
    { selector: 'node:selected', style: { 'border-width': 4, 'border-color': '#38bdf8' } },
    { selector: 'edge', style: { width: 2, 'line-color': '#64748b', 'target-arrow-color': '#64748b', 'target-arrow-shape': 'triangle', 'curve-style': 'bezier', label: showLabels ? 'data(label)' : '', color: '#94a3b8', 'font-size': '8px', 'text-background-color': '#0f172a', 'text-background-opacity': 0.9, 'text-background-padding': 2 } },
    { selector: 'edge[type = "SHARED_DEVICE"]', style: { 'line-color': '#8b5cf6', 'target-arrow-color': '#8b5cf6', 'line-style': 'dashed', width: 1.5 } },
    { selector: 'edge[type = "SHARED_IP"]', style: { 'line-color': '#f59e0b', 'target-arrow-color': '#f59e0b', 'line-style': 'dashed', width: 1.5 } },
    { selector: 'edge[is_flagged = true]', style: { 'line-color': '#ef4444', 'target-arrow-color': '#ef4444', width: 4, 'line-style': 'dashed' } },
  ], [showLabels]);

  const layout = useMemo(() => ({ name: 'cose', animate: true, animationDuration: 450, nodeDimensionsIncludeLabels: true, idealEdgeLength: 115, nodeRepulsion: 32000, gravity: 35, numIter: 650, fit: true, padding: 42 }), []);

  const handleCy = useCallback((cy: cytoscape.Core) => setCyInstance(cy), []);
  const handleNodeTap = useCallback((event: { target: cytoscape.NodeSingular }) => {
    const data = event.target.data() as InspectorNode;
    setSelectedNode({ id: data.id, label: data.label, type: data.type, status: data.status, metadata: data.metadata });
  }, []);

  useEffect(() => {
    if (cyInstance && elements.length) cyInstance.fit(undefined, 42);
  }, [cyInstance, elements]);

  useEffect(() => {
    if (!cyInstance || !query.trim()) {
      cyInstance?.elements().removeClass('dimmed');
      return;
    }
    const normalized = query.trim().toLowerCase();
    cyInstance.elements().removeClass('dimmed');
    cyInstance.nodes().forEach((node) => {
      if (!String(node.data('label')).toLowerCase().includes(normalized) && !String(node.data('id')).toLowerCase().includes(normalized)) node.addClass('dimmed');
    });
  }, [cyInstance, query]);

  const accounts = elements.filter((element) => element.group === 'nodes' && element.data.type === 'account').length;
  const devices = elements.filter((element) => element.group === 'nodes' && element.data.type === 'device').length;
  const flaggedEdges = elements.filter((element) => element.group === 'edges' && element.data.is_flagged).length;

  return (
    <div className={`flex h-full min-h-[420px] flex-col overflow-hidden rounded-2xl border border-slate-800 bg-slate-950 ${className}`}>
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 px-4 py-3">
        <div>
          <div className="flex items-center gap-2"><span className="h-2 w-2 rounded-full bg-sky-400" /><h3 className="text-sm font-bold uppercase tracking-wider text-slate-100">Network investigation</h3></div>
          <div className="mt-2 flex flex-wrap gap-3 text-[10px] font-semibold uppercase tracking-wider text-slate-500"><span>{accounts} accounts</span><span>{devices} shared nodes</span><span>{flaggedEdges} flagged links</span></div>
        </div>
        <div className="flex items-center gap-1.5">
          <label className="hidden items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-900 px-2 py-1.5 sm:flex"><Search className="h-3.5 w-3.5 text-slate-500" /><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Find node" className="w-24 bg-transparent text-xs text-slate-200 outline-none placeholder:text-slate-600" /></label>
          <button type="button" onClick={() => setShowLabels((value) => !value)} className="rounded-lg border border-slate-800 bg-slate-900 px-2 py-1.5 text-[10px] font-bold uppercase tracking-wider text-slate-400 transition hover:text-slate-100">Labels {showLabels ? 'on' : 'off'}</button>
          <button type="button" onClick={() => cyInstance?.fit(undefined, 42)} className="rounded-lg border border-slate-800 bg-slate-900 p-1.5 text-slate-400 transition hover:text-slate-100" aria-label="Fit network"><Crosshair className="h-4 w-4" /></button>
          <button type="button" onClick={() => cyInstance?.zoom({ level: Math.min((cyInstance.zoom() || 1) + 0.2, 3), renderedPosition: { x: 260, y: 220 } })} className="rounded-lg border border-slate-800 bg-slate-900 p-1.5 text-slate-400 transition hover:text-slate-100" aria-label="Zoom in"><Plus className="h-4 w-4" /></button>
          <button type="button" onClick={() => cyInstance?.zoom({ level: Math.max((cyInstance.zoom() || 1) - 0.2, 0.25), renderedPosition: { x: 260, y: 220 } })} className="rounded-lg border border-slate-800 bg-slate-900 p-1.5 text-slate-400 transition hover:text-slate-100" aria-label="Zoom out"><Minus className="h-4 w-4" /></button>
        </div>
      </div>
      <div className="flex min-h-0 flex-1">
        <div className="relative min-w-0 flex-1">
          <CytoscapeComponent elements={elements} stylesheet={stylesheet} layout={layout} style={{ width: '100%', height: '100%', minHeight: 390 }} cy={handleCy} onTapNode={handleNodeTap} />
          {!elements.length && <div className="absolute inset-0 flex items-center justify-center"><div className="text-center text-slate-500"><p className="text-sm font-semibold">No relationship graph available</p><p className="mt-1 text-xs">Select a case with network evidence to inspect connected entities.</p></div></div>}
          <div className="absolute bottom-3 left-3 flex flex-wrap gap-2 rounded-xl border border-slate-800 bg-slate-950/90 px-3 py-2 text-[10px] text-slate-400"><span className="flex items-center gap-1.5"><i className="h-2 w-2 rounded-full bg-red-500" /> Risk</span><span className="flex items-center gap-1.5"><i className="h-2 w-2 rotate-45 bg-violet-500" /> Device</span><span className="flex items-center gap-1.5"><i className="h-2 w-2 bg-amber-500" /> IP</span></div>
        </div>
        {selectedNode && <aside className="w-72 shrink-0 border-l border-slate-800 bg-slate-950 p-4"><div className="flex items-center justify-between border-b border-slate-800 pb-3"><div><p className="text-[10px] font-bold uppercase tracking-widest text-slate-500">Entity inspector</p><p className="mt-1 text-sm font-semibold text-slate-100">{selectedNode.type}</p></div><button type="button" onClick={() => setSelectedNode(null)} className="rounded-lg p-1 text-slate-500 hover:bg-slate-800 hover:text-slate-100" aria-label="Close inspector"><X className="h-4 w-4" /></button></div><div className="space-y-4 pt-4"><div><p className="text-[10px] font-bold uppercase tracking-wider text-slate-500">Reference</p><p className="mt-1 break-all font-mono text-xs text-slate-200">{selectedNode.id}</p></div><div><p className="text-[10px] font-bold uppercase tracking-wider text-slate-500">Display label</p><p className="mt-1 text-sm text-slate-200">{selectedNode.label}</p></div><div className="flex items-center justify-between"><p className="text-[10px] font-bold uppercase tracking-wider text-slate-500">Status</p><span className="rounded-full bg-slate-800 px-2 py-1 text-[10px] font-bold uppercase tracking-wider text-slate-300">{selectedNode.status}</span></div>{Object.entries(selectedNode.metadata ?? {}).map(([key, value]) => <div key={key} className="flex items-start justify-between gap-3 border-t border-slate-900 pt-2"><span className="text-[10px] capitalize text-slate-500">{key.replace(/_/g, ' ')}</span><span className="max-w-[55%] break-all text-right font-mono text-[10px] text-slate-300">{String(value)}</span></div>)}</div></aside>}
      </div>
    </div>
  );
}
