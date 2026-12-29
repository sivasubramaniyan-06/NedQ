import { useState } from 'react';
import { ArrowRight, CheckCircle2, CircleHelp, CircleX, Database, RefreshCw, ScanLine, ShieldAlert } from 'lucide-react';
import type { InvestigationSummary } from './types';
import { type SemanticReport, label, display, formatDate } from './intelligence';
import { Empty, List, Panel, Status } from './WorkspaceUI';
import { useReport } from './useReport';

type Stored = { semantic_integrity?: SemanticReport | null };
const number = (value?: number | null) => value?.toLocaleString() ?? 'Unknown';

export function SemanticIntegrity({ investigations, onSelect }: { investigations: InvestigationSummary[]; onSelect: (id: string) => void }) {
  const [id, setId] = useState('');
  const { data, loading, error, refresh } = useReport<SemanticReport | Stored>(id ? '/intelligence/' + encodeURIComponent(id) : '/semantic-integrity');
  const report = data && 'contract_version' in data ? data : data?.semantic_integrity;
  return <>
    <div className="page-heading">
      <div><div className="eyebrow">OBSERVE · DATA CONTRACTS</div><h1>Semantic Integrity</h1><p>Check shipment values against business rules, even when record counts and IDs match.</p></div>
      <button className="secondary-button" onClick={refresh} disabled={loading}><RefreshCw size={15} />{loading ? 'Checking…' : 'Refresh'}</button>
    </div>
    <div className="l2-toolbar">
      <label>Report source
        <select value={id} onChange={e => setId(e.target.value)}>
          <option value="">Latest observation</option>
          {investigations.map(item => <option value={item.id} key={item.id}>Recorded · {item.service ?? item.signal?.service} · {item.id}</option>)}
        </select>
      </label>
      {id && <button className="secondary-button" onClick={() => onSelect(id)}>Open evidence <ArrowRight size={15} /></button>}
    </div>
    {error ? <div className="l2-error" role="alert">{error}</div> : !report
      ? <Empty>{loading ? 'Checking shipment integrity…' : 'No semantic report was recorded for this investigation.'}</Empty>
      : <>
        <IntegritySummary report={report} />
        <IntegrityBreakdown key={id + (report.observed_at ?? '')} report={report} />
      </>}
  </>;
}

function Match({ value, title, note }: { value: boolean | null; title: string; note: string }) {
  const Icon = value == null ? CircleHelp : value ? CheckCircle2 : CircleX;
  return <article className={value == null ? '' : value ? 'pass' : 'fail'}>
    <div>{title}<Icon size={18} /></div>
    <strong>{value == null ? 'Unverified' : value ? 'Matched' : 'Mismatch'}</strong>
    <small>{note}</small>
  </article>;
}

export function IntegritySummary({ report: r }: { report: SemanticReport }) {
  const unknown = r.status === 'unavailable';
  return <>
    <div className="intel-stats">
      <Match value={r.count_match} title="Record counts" note={number(r.source_count) + ' source · ' + number(r.processed_count) + ' output'} />
      <Match value={r.identity_match} title="Record identity" note="Shipment ID comparison" />
      <article className={r.status === 'verified' ? 'pass' : r.status === 'violations' ? 'fail' : ''}>
        <div>Field correctness<ScanLine size={18} /></div>
        <strong>{label(r.status)}</strong><small>{r.affected_fields.length ? r.affected_fields.map(label).join(', ') : 'Business contract ' + (r.contract_version ?? 'unavailable')}</small>
      </article>
      <article className={r.status === 'violations' ? 'fail' : ''}>
        <div>Affected shipments<ShieldAlert size={18} /></div>
        <strong>{number(r.affected_records)}{r.affected_percent != null && <em>{number(r.affected_percent)}%</em>}</strong>
        <small>{unknown ? 'No comparable snapshot' : r.findings.length === 1 ? '1 rule finding' : r.findings.length + ' rule findings'}</small>
      </article>
    </div>
    <Panel title="Shipment flow" subtitle={'Contract ' + (r.contract_version ?? 'unavailable') + ' · ' + formatDate(r.observed_at)} action={<Status value={r.status} />}>
      <div className="shipment-flow">
        <span><Database size={15} />Source <strong>{number(r.source_count)}</strong></span><ArrowRight size={16} />
        <span>Processed <strong>{number(r.processed_count)}</strong></span><ArrowRight size={16} />
        <span className={r.status}>Affected <strong>{number(r.affected_records)}</strong></span>
      </div>
      <div className="intel-meta"><span>Confidence <b>{display(r.confidence)}</b></span><span>Evidence <b>{r.evidence_ids.join(' · ') || 'Unavailable'}</b></span></div>
      {r.uncertainty.length > 0 && <><h3 className="l2-subhead">Uncertainty</h3><List items={r.uncertainty} /></>}
    </Panel>
  </>;
}

function IntegrityBreakdown({ report: r }: { report: SemanticReport }) {
  const [filter, setFilter] = useState('');
  const findings = r.findings.filter(f => !filter || f.field === filter);
  const regions = Object.entries(r.affected_regions).sort((a,b) => b[1]-a[1]);
  return <>
    <div className="integrity-charts">
      <Panel title="Affected regions" subtitle="Affected shipments by region">
        {regions.length ? regions.map(([region, count]) => <div key={region} className="region-row">
          <span>{region}</span><div><i style={{ width: (100 * count / Math.max(1, regions[0][1])) + '%' }} /></div><b>{number(count)}</b>
        </div>) : <Empty>No affected regions reported.</Empty>}
      </Panel>
      <Panel title="Distribution drift" subtitle="Share change in percentage points">
        {r.distribution.length ? <div className="intel-scroll"><table className="intel-table">
          <thead><tr><th>Field / category</th><th>Source</th><th>Output</th><th>Change</th></tr></thead>
          <tbody>{r.distribution.map((row, i) => <tr key={i}>
            <th>{label(row.field)} · {row.category}</th><td>{number(row.source_count)}</td><td>{number(row.processed_count)}</td>
            <td className={row.change_pp ? 'drift' : ''}>{row.change_pp > 0 ? '+' : ''}{row.change_pp.toFixed(2)} pp</td>
          </tr>)}</tbody>
        </table></div> : <Empty>No comparable category distributions.</Empty>}
      </Panel>
    </div>
    <Panel title="Business-rule findings" subtitle="Redacted examples compare expected and observed values. A shipment can violate multiple rules."
      action={r.findings.length > 0 && <select className="intel-select" aria-label="Filter by field" value={filter} onChange={e => setFilter(e.target.value)}><option value="">All fields</option>{Array.from(new Set(r.findings.map(f => f.field))).map(field => <option key={field} value={field}>{label(field)}</option>)}</select>}>
      {findings.length ? findings.map((finding,i) => <article className="rule-finding" key={i}>
        <div className="intel-meta"><b>{finding.rule_id} · {label(finding.field)}</b><span>{label(finding.severity)} · {number(finding.affected_records)} affected</span></div>
        <p>{finding.description}</p>
        {finding.examples.length > 0 && <div className="intel-scroll"><table className="intel-table">
          <thead><tr><th>Redacted record</th><th>Expected</th><th>Observed</th></tr></thead>
          <tbody>{finding.examples.map((example,j) => <tr key={j}><th>{example.record}</th><td>{display(example.expected)}</td><td className="drift">{display(example.observed)}</td></tr>)}</tbody>
        </table></div>}
        <small>Evidence · {finding.evidence_ids.join(', ') || 'Unavailable'}</small>
      </article>) : <Empty>{r.status === 'verified' ? 'No violations found in the compared records.' : 'No field-level findings are available.'}</Empty>}
    </Panel>
  </>;
}
