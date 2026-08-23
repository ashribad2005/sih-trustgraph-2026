import { useEffect, useMemo, useState } from 'react';
import { ExternalLink, Landmark, RefreshCw, ShieldCheck, Upload } from 'lucide-react';
import { governmentApi } from '../services/api';
import type { GovernmentBenchmarksResponse, GovernmentObservation } from '../types/case';

const numberFormat = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 2 });

function metricLabel(metricName: string) {
  return metricName.replace(/_/g, ' ').replace(/\b\w/g, (letter) => letter.toUpperCase());
}

export default function GovernmentBenchmarksPanel() {
  const [data, setData] = useState<GovernmentBenchmarksResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [dataset, setDataset] = useState('all');
  const [uploadDataset, setUploadDataset] = useState('rbi_bank_fraud');
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [uploadMessage, setUploadMessage] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    setError(null);
    try { setData(await governmentApi.getBenchmarks(dataset === 'all' ? undefined : dataset)); }
    catch { setError('No official benchmark observations imported yet. Upload an operator-downloaded portal file below.'); }
    finally { setLoading(false); }
  };

  useEffect(() => { void load(); }, [dataset]);

  const latestByMetric = useMemo(() => {
    const latest = new Map<string, GovernmentObservation>();
    for (const row of data?.observations ?? []) latest.set(`${row.dataset_slug}:${row.metric_name}:${row.geography}:${row.category}`, row);
    return Array.from(latest.values()).slice(-6).reverse();
  }, [data]);

  const handleUpload = async () => {
    if (!uploadFile) return;
    setUploading(true);
    setUploadMessage(null);
    try {
      const result = await governmentApi.importFile(uploadDataset, uploadFile);
      setUploadMessage(`${result.normalized} observations processed · ${result.created} created · ${result.updated} updated`);
      setUploadFile(null);
      await load();
    } catch (uploadError) {
      setUploadMessage(uploadError instanceof Error ? uploadError.message : 'Import failed. Staff access may be required.');
    } finally { setUploading(false); }
  };

  return (
    <section className="rounded-2xl border border-border bg-surface shadow-sm" aria-labelledby="government-context-heading">
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-border px-5 py-4">
        <div className="flex items-start gap-3"><div className="rounded-xl border border-indigo-200 bg-indigo-50 p-2.5 text-indigo-600 dark:border-indigo-900/50 dark:bg-indigo-950/30 dark:text-indigo-300"><Landmark className="h-5 w-5" /></div><div><h2 id="government-context-heading" className="text-sm font-bold text-text-primary">Official context signals</h2><p className="mt-1 max-w-xl text-xs leading-relaxed text-text-muted">Government aggregate benchmarks support triage and reporting. They are kept separate from customer-level transaction evidence.</p></div></div>
        <div className="flex items-center gap-2"><select value={dataset} onChange={(event) => setDataset(event.target.value)} className="rounded-lg border border-border bg-surface-secondary px-2.5 py-2 text-[10px] font-bold uppercase tracking-wider text-text-secondary outline-none"><option value="all">All sources</option>{(data?.catalog ?? []).map((item) => <option key={item.slug} value={item.slug}>{item.slug.replace(/_/g, ' ')}</option>)}</select><button type="button" onClick={() => void load()} disabled={loading} className="rounded-lg border border-border bg-surface-secondary p-2 text-text-muted transition hover:text-primary disabled:opacity-50" aria-label="Refresh government benchmarks" title="Refresh"><RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} /></button></div>
      </div>

      {error ? <div className="px-5 py-5 text-xs text-text-muted">{error}</div> : latestByMetric.length === 0 ? <div className="px-5 py-7 text-center text-xs text-text-muted">No observations in the workspace yet.</div> : <div className="grid grid-cols-1 gap-3 p-5 sm:grid-cols-2 xl:grid-cols-3">{latestByMetric.map((row) => <div key={`${row.dataset_slug}-${row.metric_name}-${row.geography}-${row.category}`} className="rounded-xl border border-border bg-surface-secondary/60 p-4"><div className="flex items-start justify-between gap-2"><p className="text-[10px] font-bold uppercase tracking-wider text-text-muted">{metricLabel(row.metric_name)}</p><ShieldCheck className="h-4 w-4 shrink-0 text-emerald-600" /></div><p className="mt-3 text-xl font-bold tabular-nums text-text-primary">{numberFormat.format(Number(row.metric_value))}</p><p className="mt-1 text-[11px] text-text-secondary">{row.metric_unit || 'observed value'} · {row.observation_period}</p><p className="mt-2 truncate text-[10px] text-text-muted">{row.geography}{row.category ? ` · ${row.category}` : ''}</p></div>)}</div>}

      <div className="border-t border-border bg-surface-secondary/40 px-5 py-4"><div className="flex items-center gap-2"><Upload className="h-4 w-4 text-primary" /><p className="text-[10px] font-bold uppercase tracking-widest text-text-muted">Staff import · official portal file</p></div><div className="mt-3 flex flex-col gap-2 lg:flex-row"><select value={uploadDataset} onChange={(event) => setUploadDataset(event.target.value)} className="rounded-lg border border-border bg-surface px-3 py-2 text-xs text-text-secondary outline-none">{(data?.catalog ?? []).map((item) => <option key={item.slug} value={item.slug}>{item.title}</option>)}</select><input type="file" accept=".csv,.json,application/json,text/csv" onChange={(event) => setUploadFile(event.target.files?.[0] ?? null)} className="min-w-0 flex-1 rounded-lg border border-border bg-surface px-3 py-2 text-xs text-text-secondary file:mr-3 file:rounded-md file:border-0 file:bg-primary/10 file:px-2 file:py-1 file:text-[10px] file:font-bold file:text-primary" /><button type="button" onClick={() => void handleUpload()} disabled={!uploadFile || uploading} className="inline-flex items-center justify-center gap-2 rounded-lg bg-primary px-3 py-2 text-xs font-bold text-white transition hover:bg-primary-hover disabled:cursor-not-allowed disabled:opacity-50">{uploading ? <RefreshCw className="h-3.5 w-3.5 animate-spin" /> : <Upload className="h-3.5 w-3.5" />} {uploading ? 'Importing…' : 'Import official file'}</button></div>{uploadMessage && <p className="mt-2 text-xs text-text-secondary">{uploadMessage}</p>}<p className="mt-2 text-[10px] leading-relaxed text-text-muted">The backend validates schema, enforces a 5 MB limit, stores provenance, and never creates synthetic transaction rows from aggregate statistics.</p></div>

      {data?.catalog?.length ? <div className="flex flex-wrap gap-2 border-t border-border px-5 py-3">{data.catalog.map((item) => <a key={item.slug} href={item.resource_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 rounded-full border border-border bg-surface-secondary px-2.5 py-1.5 text-[10px] font-semibold text-text-secondary transition hover:border-primary hover:text-primary"><ExternalLink className="h-3 w-3" /> {item.slug.replace(/_/g, ' ')}</a>)}</div> : null}
    </section>
  );
}
