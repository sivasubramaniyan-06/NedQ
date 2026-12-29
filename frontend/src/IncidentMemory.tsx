import { useState, type FormEvent } from 'react';
import { BookOpenCheck, CircleGauge, Database, History, RefreshCw, Search, Trash2 } from 'lucide-react';
import { request, readableError } from './api';
import { label, formatDate, type MemoryIndex, type MemoryMatch, type MemoryMode, type MemorySearch } from './intelligence';
import type { InvestigationSummary } from './types';
import { Empty, Panel, Status } from './WorkspaceUI';
import { useReport } from './useReport';

const modes: Record<MemoryMode, string> = { keyword: 'Keyword fallback', huggingface: 'Hugging Face', disabled: 'Disabled' };

export function IncidentMemory({ investigations, selectedId, onSelect }: {
  investigations: InvestigationSummary[]; selectedId: string | null; onSelect: (id: string) => void
}) {
  const [query, setQuery] = useState('');
  const [domain, setDomain] = useState('');
  const [topK, setTopK] = useState('5');
  const [threshold, setThreshold] = useState('0.2');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [response, setResponse] = useState<MemorySearch | null>(null);
  const current = investigations.find(run => run.id === selectedId) ?? investigations[0];
  const index = useReport<MemoryIndex>('/memory');
  const run = useReport<{ memory?: { matches?: MemoryMatch[] }; memory_leads?: MemorySearch }>(current ? '/intelligence/' + encodeURIComponent(current.id) : null);
  const matches = response?.results ?? run.data?.memory?.matches ?? run.data?.memory_leads?.results ?? [];
  const info = index.data;
  const disabled = busy || !info || info.mode === 'disabled';
  const symptom = current?.signal?.summary;
  async function execute(action: 'search' | 'rebuild' | 'remove', id?: string) {
    setError(''); setBusy(true); setNotice('');
    try {
      if (action === 'search') {
        setResponse(null);
        const result = await request<MemorySearch>('/memory/search', {
          method: 'POST',
          body: JSON.stringify({
            query: query.trim(), failure_domain: domain.trim() || undefined, top_k: Number(topK), threshold: Number(threshold),
            exclude_investigation_id: current?.id,
          }),
        });
        setResponse(result);
      } else if (action === 'rebuild') {
        await request<MemoryIndex>('/memory/rebuild', { method: 'POST' });
        setNotice('Local incident index rebuilt.');
        setResponse(null);
      } else if (id) {
        const result = await request<{ deleted: boolean }>('/memory/' + encodeURIComponent(id), { method: 'DELETE' });
        setNotice(result.deleted ? 'Removed from the local search index. Saved investigations keep their original references.' : 'No indexed entry was found.');
        setResponse(null);
      }
      index.refresh();
    } catch (e) { setError(readableError(e)); }
    finally { setBusy(false); }
  }
  function search(event: FormEvent) { event.preventDefault(); void execute('search'); }
  return <>
    <div className="page-heading">
      <div><div className="eyebrow">INVESTIGATE · REVIEWED HISTORY</div><h1>Incident Memory</h1><p>Search previous human reviews for leads. Similarity alone cannot establish a cause.</p></div>
      <button className="secondary-button" disabled={busy || index.loading} onClick={() => { index.refresh(); run.refresh(); setResponse(null); setError(''); setNotice(''); }}><RefreshCw size={15} />Refresh</button>
    </div>
    {index.error && <div role="alert" className="l2-error">{index.error}</div>}
    {index.loading && !info && <Empty>Checking local index…</Empty>}
    {info && <>
      <div className="intel-stats memory-stats">
        <article><div>Retrieval mode<BookOpenCheck size={17} /></div><strong>{modes[info.mode]}</strong><small>{info.mode === 'huggingface' ? info.model : info.mode === 'keyword' ? 'Deterministic text matching' : 'Search unavailable'}</small></article>
        <article><div>Index health<CircleGauge size={17} /></div><strong>{label(info.index_health)}</strong><small>{info.mode === 'huggingface' ? 'Model ' + info.model_version + ' · Embeddings ' + info.embedding_version : 'Embedding inference inactive'}</small></article>
        <article><div>Indexed incidents<Database size={17} /></div><strong>{info.indexed_count.toLocaleString()}</strong><small>Human-reviewed cases</small></article>
      </div>
      <Panel title="Find similar incidents" subtitle="The selected investigation is excluded from new searches." action={<button className="secondary-button" disabled={busy || info.mode === 'disabled'} onClick={() => void execute('rebuild')}><RefreshCw size={14} />Rebuild local index</button>}>
        <form className="memory-search" onSubmit={search}>
          <label>Symptoms<input required maxLength={2000} value={query} onChange={e => setQuery(e.target.value)} placeholder="Describe observed symptoms" /></label>
          <label>Failure domain<input value={domain} maxLength={100} onChange={e => setDomain(e.target.value)} placeholder="All domains" /></label>
          <label>Top K<input type="number" min="1" max="20" required value={topK} onChange={e => setTopK(e.target.value)} /></label>
          <label>Min. score<input type="number" min="0" max="1" step="0.01" required value={threshold} onChange={e => setThreshold(e.target.value)} /></label>
          <button className="primary-button" disabled={disabled || !query.trim()}><Search size={15} />{busy ? 'Working…' : 'Search'}</button>
        </form>
        {notice && <p role="status" className="l2-recommended">{notice}</p>}
        {error && <div role="alert" className="l2-error">{error}</div>}
        {current && <div className="l2-toolbar memory-reference">
          <label>Current investigation
            <select value={current.id} disabled={busy} onChange={e => { onSelect(e.target.value); setResponse(null); setNotice(''); }}>
              {investigations.map(row => <option value={row.id} key={row.id}>{row.service ?? row.signal?.service} · {row.id}</option>)}
            </select>
          </label>
          <button className="secondary-button" disabled={!symptom || busy} onClick={() => setQuery(symptom ?? '')}>Use current symptoms</button>
        </div>}
        {current && <p className="l2-muted">{symptom || 'No symptom summary recorded.'}</p>}
      </Panel>
      <Panel title={response ? 'Search results' : 'Recorded historical leads'} subtitle={response ? modes[response.mode] + ' · ' + response.latency_ms.toFixed(1) + ' ms · ' + response.results.length + ' matches' : 'Past root causes and recommendations must be checked against current evidence.'}
        action={response && <button className="secondary-button" onClick={() => setResponse(null)}><History size={15} />Recorded leads</button>}>
        {!response && run.error ? <div role="alert" className="l2-error">{run.error}</div>
          : matches.length ? <div className="memory-cards">{matches.map(hit => <MemoryCard key={hit.investigation_id} hit={hit} current={current} onRemove={response && !busy ? () => void execute('remove', hit.investigation_id) : undefined} />)}</div>
          : <Empty>{response ? 'No matches. Try a broader description or lower the minimum score.' : run.loading ? 'Loading recorded leads…' : !info.indexed_count ? 'No reviewed incidents are indexed yet.' : 'No historical leads recorded. Search the local index above.'}</Empty>}
      </Panel>
      <Panel title="Retrieval history" subtitle="Recent local searches">
        {info.history.length ? <div className="intel-scroll"><table className="intel-table">
          <thead><tr><th>Time</th><th>Mode</th><th>Matches</th><th>Latency</th></tr></thead>
          <tbody>{info.history.map((item,i) => <tr key={i}><th>{formatDate(item.timestamp)}</th><td>{modes[item.mode]}</td><td>{item.result_count}</td><td>{item.latency_ms.toFixed(1)} ms</td></tr>)}</tbody>
        </table></div> : <Empty>No retrievals recorded.</Empty>}
      </Panel>
    </>}
  </>;
}

export function MemoryCard({ hit, current, onRemove }: { hit: MemoryMatch; current?: InvestigationSummary; onRemove?: () => void }) {
  const [confirm, setConfirm] = useState(false);
  return <article className="memory-card">
    <div className="intel-meta"><strong>{label(hit.failure_domain)} · {hit.incident_id}</strong><Status value={hit.review_status} /></div>
    <p className="memory-score">{(hit.similarity * 100).toFixed(1)}% similarity</p>
    <div className="memory-compare">
      <div><b>Previous incident</b><p>{hit.symptoms}</p><b>Previous root cause</b><p>{hit.root_cause}</p><b>Recommendation</b><p>{hit.recommendation}</p></div>
      {current && <div><b>Current incident</b><p>{current.signal?.summary || 'Summary unavailable'}</p><b>Current diagnosis</b><p>{current.diagnosis?.root_cause || current.root_cause || 'Unresolved'}</p><b>Evidence check</b><p>{hit.current_evidence_ids?.length ? hit.comparison + ' · ' + hit.current_evidence_ids.join(', ') : hit.comparison ?? 'Verify the historical lead independently.'}</p></div>}
    </div>
    <details className="l2-details"><summary>Historical evidence and provenance</summary>
      <p>{hit.evidence_summary}</p><p>Validation · {hit.validation_results}</p>
      <p>{formatDate(hit.timestamp)} · {hit.source} · {hit.investigation_id}</p>
      <p>Model {hit.model_version} · Embeddings {hit.embedding_version}</p>
    </details>
    {onRemove && (confirm ? <div className="l2-actions"><span>Remove this case from local memory?</span><button className="secondary-button" onClick={() => setConfirm(false)}>Cancel</button><button className="secondary-button" onClick={onRemove}>Confirm removal</button></div> : <button className="inline-link" onClick={() => setConfirm(true)}><Trash2 size={13} /> Remove from index</button>)}
  </article>;
}
