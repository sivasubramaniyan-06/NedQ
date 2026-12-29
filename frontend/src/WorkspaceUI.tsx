import type { ReactNode } from 'react';
import { Activity } from 'lucide-react';
import { label } from './intelligence';

export function Status({ value }: { value: string }) {
  const tone = ['completed', 'approved', 'accepted', 'verified', 'passed', 'supported'].includes(value.toLowerCase()) ? 'good' : ['violations', 'failed', 'blocked', 'rejected', 'error'].includes(value.toLowerCase()) ? 'bad' : value === 'collecting_evidence' ? 'collecting' : ['warning', 'suspicious', 'partial'].includes(value) ? 'warning' : ['running', 'pending', 'investigating'].includes(value.toLowerCase()) ? 'active' : 'neutral';
  return <span className={`l2-status l2-${tone}`}><i />{label(value)}</span>;
}
export function Panel({ title, subtitle, children, action }: { title: string; subtitle?: string; children: ReactNode; action?: ReactNode }) {
  return <section className="panel l2-panel"><header className="l2-panel-head"><div><h2>{title}</h2>{subtitle && <p>{subtitle}</p>}</div>{action}</header>{children}</section>;
}
export function Empty({ children }: { children: ReactNode }) { return <div className="l2-empty"><Activity size={19} /><span>{children}</span></div>; }
export function List({ items, empty = 'No information recorded.' }: { items?: string[]; empty?: string }) {
  return items?.length ? <ul className="l2-list">{items.map((item, index) => <li key={`${item}-${index}`}>{item}</li>)}</ul> : <p className="l2-muted">{empty}</p>;
}
export function JsonDetails({ value, title = 'Inspect recorded data' }: { value: unknown; title?: string }) {
  return <details className="l2-details"><summary>{title}</summary><pre>{JSON.stringify(value, null, 2)}</pre></details>;
}
