import { useEffect, useMemo, useState } from 'react';
import { CheckCircle2, ExternalLink, FileCheck2, Landmark, RefreshCw, ShieldCheck, Upload } from 'lucide-react';
import { governmentApi } from '../services/api';
import type { GovernmentBenchmarksResponse, GovernmentObservation } from '../types/case';

const numberFormat = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 2 });

function metricLabel(metricName: string) {
  return metricName.replace(/_/g, ' ').replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function displayValue(value: number | string) {
  const numeric = Number(value);
  return Number.isFinite(numeric) ? numberFormat.format(numeric) : String(value);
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

  const handleFileChange = (file: File | null) => {
    setUploadMessage(null);
    if (!file) { setUploadFile(null); return; }
    const validExtension = /\.(csv|json)$/i.test(file.name);
    if (!validExtension) { setUploadFile(null); setUploadMessage('Choose an official .csv or .json file only.'); return; }
    if (file.size > 5 * 1024 * 1024) { setUploadFile(null); setUploadMessage('The selected file is larger than the 5 MB upload limit.'); return; }
    setUploadFile(file);
  };

  const handleUpload = async () => {
    if (!uploadFile) { setUploadMessage('Choose a CSV or JSON file first.'); return; }
    setUploading(true);
    setUploadMessage(null);
    try {
      const result = await governmentApi.importFile(uploadDataset, uploadFile);
      setUploadMessage(`${result.normalized} observations processed · ${result.created} created · ${result.updated} updated`);
      setUploadFile(null);
      window.dispatchEvent(new CustomEvent('trustgraph:government-imported'));
      await load();
    } catch (uploadError) {
      setUploadMessage(uploadError instanceof Error ? uploadError.message : 'Import failed. Confirm staff access and the official file schema.');
    } finally { setUploading(false); }
  };

  return (
    <section className="rounded-2xl border border-border bg-surface shadow-sm" aria-labelledby="government-context-heading">
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-border px-5 py-4">
        <div className="flex items-start gap-3"><div className="rounded-xl border border-indigo-200 bg-indigo-50 p-2.5 text-indigo-600 dark:border-indigo-900/50 dark:bg-indigo-950/30 dark:text-indigo-300"><Landmark className="h-5 w-5" /></div><div><h2 id="government-context-heading" className="text-sm font-bold text-text-primary">Official context signals</h2><p className="mt-1 max-w-2xl text-xs leading-relaxed text-text-muted">Aggregate benchmarks from the official portal support triage, trend review, and institutional reporting. They are not customer-level transaction evidence.</p></div></div>
        <div className="flex items-center gap-2"><select value={dataset} onChange={(event) => setDataset(event.target.value)} className="rounded-lg border border-border bg-surface-secondary px-2.5 py-2 text-[10px] font-bold uppercase tracking-wider text-text-secondary outline-none"><option value="all">All sources</option>{(data?.catalog ?? []).map((item) => <option key={item.slug} value={item.slug}>{item.slug.replace(/_/g, ' ')}</option>)}</select><button type="button" onClick={() => void load()} disabled={loading} className="rounded-lg border border-border bg-surface-secondary p-2 text-text-muted transition hover:text-primary disabled:opacity-50" aria-label="Refresh government benchmarks" title="Refresh"><RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} /></button></div>
      </div>

      <div className="grid grid-cols-2 gap-3 border-b border-border px-5 py-4 md:grid-cols-4"><div><p className="text-[10px] font-bold uppercase tracking-wider text-text-muted">Observations</p><p className="mt-1 text-xl font-bold tabular-nums text-text-primary">{data?.count ?? 0}</p></div><div><p className="text-[10px] font-bold uppercase tracking-wider text-text-muted">Sources available</p><p className="mt-1 text-xl font-bold tabular-nums text-text-primary">{data?.catalog?.length ?? 0}</p></div><div><p className="text-[10px] font-bold uppercase tracking-wider text-text-muted">Data class</p><p className="mt-1 text-xs font-semibold text-text-primary">Official aggregate</p></div><div><p className="text-[10px] font-bold uppercase tracking-wider text-text-muted">Evidence boundary</p><p className="mt-1 text-xs font-semibold text-emerald-600">Separated from transactions</p></div></div>

      {error ? <div className="px-5 py-5 text-xs text-text-muted">{error}</div> : latestByMetric.length === 0 ? <div className="px-5 py-7 text-center text-xs text-text-muted">No observations in the workspace yet. Import an official file below.</div> : <div className="grid grid-cols-1 gap-3 p-5 sm:grid-cols-2 xl:grid-cols-3">{latestByMetric.map((row) => <div key={`${row.dataset_slug}-${row.metric_name}-${row.geography}-${row.category}`} className="rounded-xl border border-border bg-surface-secondary/60 p-4"><div className="flex items-start justify-between gap-2"><div><p className="text-[10px] font-bold uppercase tracking-wider text-text-muted">{metricLabel(row.metric_name)}</p><p className="mt-1 text-[10px] text-text-muted">{row.dataset_slug}</p></div><ShieldCheck className="h-4 w-4 shrink-0 text-emerald-600" /></div><p className="mt-3 text-xl font-bold tabular-nums text-text-primary">{displayValue(row.metric_value)}</p><p className="mt-1 text-[11px] text-text-secondary">{row.metric_unit || 'observed value'} · {row.observation_period}</p><p className="mt-2 truncate text-[10px] text-text-muted">{row.geography}{row.category ? ` · ${row.category}` : ''}</p></div>)}</div>}

      {data?.observations?.length ? <div className="border-t border-border px-5 py-4"><div className="mb-3 flex items-center justify-between"><div><p className="text-[10px] font-bold uppercase tracking-widest text-text-muted">Observation ledger</p><p className="mt-1 text-xs text-text-secondary">Latest imported rows with preserved period, geography, and source record.</p></div><FileCheck2 className="h-4 w-4 text-emerald-600" /></div><div className="max-h-64 overflow-auto rounded-xl border border-border"><table className="w-full min-w-[720px] text-left"><thead className="sticky top-0 bg-surface-secondary"><tr>{['Dataset', 'Period', 'Geography', 'Category', 'Metric', 'Value', 'Source record'].map((heading) => <th key={heading} className="px-3 py-2 text-[10px] font-bold uppercase tracking-wider text-text-muted">{heading}</th>)}</tr></thead><tbody>{data.observations.slice(0, 25).map((row) => <tr key={row.id} className="border-t border-border"><td className="px-3 py-2 text-[10px] font-semibold text-text-secondary">{row.dataset_slug}</td><td className="px-3 py-2 text-[10px] text-text-secondary">{row.observation_period}</td><td className="px-3 py-2 text-[10px] text-text-secondary">{row.geography}</td><td className="px-3 py-2 text-[10px] text-text-secondary">{row.category || '—'}</td><td className="px-3 py-2 text-[10px] text-text-secondary">{metricLabel(row.metric_name)}</td><td className="px-3 py-2 text-[10px] font-bold text-text-primary">{displayValue(row.metric_value)} {row.metric_unit}</td><td className="max-w-32 truncate px-3 py-2 font-mono text-[10px] text-text-muted">{row.source_record_id}</td></tr>)}</tbody></table></div></div> : null}

      <div className="border-t border-border bg-surface-secondary/40 px-5 py-4"><div className="flex items-center gap-2"><Upload className="h-4 w-4 text-primary" /><div><p className="text-[10px] font-bold uppercase tracking-widest text-text-primary">Staff import · official portal file</p><p className="mt-0.5 text-[10px] text-text-muted">Upload a CSV/JSON file downloaded from data.gov.in. Staff permission is required.</p></div></div><div className="mt-3 grid gap-3 lg:grid-cols-[minmax(240px,1fr)_minmax(260px,1.4fr)_auto] lg:items-end"><label className="block"><span className="mb-1.5 block text-[10px] font-bold uppercase tracking-wider text-text-muted">Dataset mapping</span><select value={uploadDataset} onChange={(event) => setUploadDataset(event.target.value)} className="h-11 w-full rounded-lg border border-border bg-surface px-3 text-xs text-text-secondary outline-none">{(data?.catalog ?? []).map((item) => <option key={item.slug} value={item.slug}>{item.title}</option>)}</select></label><label className="block"><span className="mb-1.5 block text-[10px] font-bold uppercase tracking-wider text-text-muted">Official file</span><input type="file" accept=".csv,.json,application/json,text/csv" onChange={(event) => handleFileChange(event.target.files?.[0] ?? null)} className="h-11 w-full rounded-lg border border-border bg-surface px-3 py-2 text-xs text-text-secondary file:mr-3 file:rounded-md file:border-0 file:bg-primary/10 file:px-2 file:py-1 file:text-[10px] file:font-bold file:text-primary" /></label><button type="button" onClick={() => void handleUpload()} disabled={uploading} className="inline-flex h-11 min-w-[190px] items-center justify-center gap-2 rounded-lg bg-indigo-600 px-4 text-xs font-bold uppercase tracking-wider text-white shadow-sm transition hover:bg-indigo-700 focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50">{uploading ? <RefreshCw className="h-4 w-4 animate-spin" /> : uploadFile ? <CheckCircle2 className="h-4 w-4" /> : <Upload className="h-4 w-4" />}{uploading ? 'Importing…' : uploadFile ? 'Import selected file' : 'Choose a file first'}</button></div>{uploadFile && <p className="mt-2 flex items-center gap-1.5 text-xs font-semibold text-emerald-700 dark:text-emerald-300"><CheckCircle2 className="h-3.5 w-3.5" /> Selected: {uploadFile.name} · {(uploadFile.size / 1024).toFixed(1)} KB</p>}{uploadMessage && <p className="mt-2 rounded-lg border border-border bg-surface px-3 py-2 text-xs text-text-secondary">{uploadMessage}</p>}<p className="mt-2 text-[10px] leading-relaxed text-text-muted">Maximum 5 MB. The backend preserves publisher/resource provenance and never creates synthetic transaction rows from aggregate statistics.</p></div>

      {data?.catalog?.length ? <div className="flex flex-wrap gap-2 border-t border-border px-5 py-3">{data.catalog.map((item) => <a key={item.slug} href={item.resource_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 rounded-full border border-border bg-surface-secondary px-2.5 py-1.5 text-[10px] font-semibold text-text-secondary transition hover:border-primary hover:text-primary"><ExternalLink className="h-3 w-3" /> {item.slug.replace(/_/g, ' ')}</a>)}</div> : null}
    </section>
  );
}
