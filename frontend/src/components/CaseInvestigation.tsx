import FraudGraphViewer from './graph/FraudGraphViewer';
import type { GraphData } from '../types/graph';

interface CaseInvestigationProps {
  selectedCase: {
    case_id: string;
    risk_score: number;
    audit_hash?: string;
    graph_data?: GraphData;
  } | null;
}

export default function CaseInvestigation({ selectedCase }: CaseInvestigationProps) {
  if (!selectedCase) {
    return <div className="flex h-full items-center justify-center text-text-muted">Select a case to begin investigation.</div>;
  }

  return (
    <div className="flex h-full flex-col space-y-4">
      <div className="rounded-xl border border-border bg-surface p-4 shadow-sm">
        <p className="text-[10px] font-bold uppercase tracking-widest text-text-muted">Case investigation</p>
        <h2 className="mt-1 text-xl font-bold text-text-primary">{selectedCase.case_id}</h2>
        <div className="mt-3 grid grid-cols-2 gap-4 text-sm">
          <div><span className="text-text-muted">Risk score</span><span className={`ml-2 font-bold ${selectedCase.risk_score >= 75 ? 'text-critical' : 'text-warning'}`}>{selectedCase.risk_score}</span></div>
          <div><span className="text-text-muted">Audit hash</span><span className="ml-2 break-all rounded border border-border bg-surface-secondary px-2 py-1 font-mono text-xs text-text-secondary">{selectedCase.audit_hash || 'Pending anchor…'}</span></div>
        </div>
      </div>
      <div className="min-h-[400px] flex-1 overflow-hidden rounded-xl border border-border bg-surface shadow-sm">
        <FraudGraphViewer graphData={selectedCase.graph_data} />
      </div>
    </div>
  );
}
