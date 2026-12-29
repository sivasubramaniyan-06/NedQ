import { useEffect, useState } from 'react';
import {
  Activity, ArrowLeft, ArrowRight, Boxes, CheckCheck, ClipboardCheck, Database, FileSearch,
  FlaskConical, History, Network, Pause, Play, RotateCcw, ScanLine, ShieldCheck, Stethoscope,
  UserCheck, Waypoints, Wrench,
} from 'lucide-react';
import { isRunning } from './api';
import { display, formatDate, label, type Agent, type AgentEvent, type MemoryMatch, type SemanticReport } from './intelligence';
import type { Evidence, Investigation } from './types';
import { Empty, JsonDetails, List, Panel, Status } from './WorkspaceUI';

const roles = {
  detection: ['Detection', Activity, 'Classify the incoming signal using scoped telemetry.'],
  log_investigation: ['Log investigation', FileSearch, 'Review retrieved logs, errors and deployment observations.'],
  data_quality: ['Data quality', CheckCheck, 'Compare schemas, record identities and freshness.'],
  dependency_impact: ['Dependency & impact', Network, 'Trace dependencies and assess downstream impact.'],
  semantic_integrity: ['Semantic integrity', ScanLine, 'Check field values against the versioned business rules.'],
  incident_memory: ['Incident memory', History, 'Find reviewed incidents that may inform the investigation.'],
  root_cause: ['Root cause', Stethoscope, 'Assess competing explanations against current evidence.'],
  remediation_planning: ['Remediation planning', Wrench, 'Prepare advisory options and their validation steps.'],
  simulation: ['Digital twin', FlaskConical, 'Test registered transformations on isolated snapshots.'],
  independent_critic: ['Independent critic', ShieldCheck, 'Check contradictions and challenge unsupported conclusions.'],
  approval_package: ['Approval package', ClipboardCheck, 'Assemble a versioned advisory for human review.'],
  human: ['Human approval', UserCheck, 'A reviewer records a decision in Approval Center. No target changes are executed.'],
  master: ['Orchestrator', Waypoints, 'Route the investigation and coordinate specialists.'],
  tools: ['Tool connections', Boxes, 'Inspect tools actually recorded by the specialists.'],
  evidence: ['Shared evidence', Database, 'Inspect evidence exchanged during this investigation.'],
} as const;
type Node = keyof typeof roles;
const left: Node[] = ['detection','log_investigation','data_quality','dependency_impact','semantic_integrity','incident_memory'];
const center: Node[] = ['master','tools','evidence'];
const right: Node[] = ['root_cause','remediation_planning','simulation','independent_critic','approval_package','human'];

const unique = (items: string[]) => Array.from(new Set(items));
const getRole = (value: string): Node => Object.hasOwn(roles,value) ? value as Node : 'master';
type Data = {
  investigation_id: string; status: string; agents: Agent[]; events: AgentEvent[]
  memory?: { matches: MemoryMatch[] }; semantic_integrity?: SemanticReport
};
type Advisory = { status: string; version: number; critic: { status: string; findings: { description: string }[] }; blockers: string[] };

export function ControlRoom({ data, investigation, advisory }: { data: Data; investigation: Investigation | null; advisory: Advisory | null }) {
  const [selected, setSelected] = useState<Node>('master');
  const [step, setStep] = useState<number | null>(null);
  const [playing, setPlaying] = useState(false);
  const replay = step !== null;
  const events = replay ? data.events.slice(0,step + 1) : data.events;
  const current = events.at(-1);
  const canReplay = data.events.length > 0 && ['review_ready', 'blocked', 'completed', 'cancelled', 'failed'].includes(data.status) && !isRunning(investigation?.status);
  const evidence = investigation?.evidence ?? [];
  const visible = data.agents.map(agent => {
    if (!replay) return agent;
    const history = events.filter(e => e.role === agent.role);
    const last = history.at(-1);
    // Never disclose later observations or final totals as facts at an earlier step.
    const tools = history.flatMap(row => row.tool ? [row.tool] : []);
    return { ...agent, status: last?.status ?? 'waiting', summary: last?.summary, evidence_ids: unique(history.flatMap(row => row.evidence_ids ?? [])), tools };
  });
  const toolNames = unique(visible.flatMap(row => row.tools));
  const ids = unique(replay ? events.flatMap(row => row.evidence_ids ?? []) : [...evidence.map(e => e.id), ...visible.flatMap(row => row.evidence_ids)]);
  const find = (node: Node) => visible.find(a => a.role === node);
  const active = visible.filter(a => ['running', 'collecting_evidence'].includes(a.status));
  const resolved = visible.filter(a => !['waiting','running','collecting_evidence'].includes(a.status));
  const agent = find(selected);
  function choose(index: number) {
    setPlaying(false);
    setStep(index);
    setSelected(getRole(data.events[index].role));
  }
  useEffect(() => {
    if (!playing || step === null) return;
    const timer = window.setTimeout(() => {
      const next = step + 1;
      if (next >= data.events.length) { setPlaying(false); return; }
      setStep(next);
      setSelected(getRole(data.events[next].role));
    }, 1600);
    return () => window.clearTimeout(timer);
  }, [step, playing, data.events]);
  function state(node: Node) {
    if (node === 'master') return replay ? 'recorded_replay' : data.status;
    if (node === 'tools') return toolNames.length + ' tools';
    if (node === 'evidence') return ids.length + ' references';
    if (node === 'human') return replay ? 'outside_replay' : advisory?.status ?? 'unrecorded';
    return find(node)?.status ?? 'unrecorded';
  }
  function nodeButton(node: Node) {
    const [name, Icon] = roles[node];
    const status = state(node);
    return <button key={node} className={'agent-node ' + node} data-state={status} aria-pressed={selected === node}
      onClick={() => { setPlaying(false); setSelected(node); }}>
      <Icon size={17} />
      <span>{name}<small><i />{label(status)}</small></span>
    </button>;
  }
  function edges(nodes: Node[], mirror: boolean) {
    return <svg className="agent-wires" viewBox="0 0 100 600" preserveAspectRatio="none" aria-hidden="true">
      <g transform={mirror ? 'translate(100,0) scale(-1,1)' : undefined}>
        {nodes.map((node,i) => {
          const row = find(node);
          const route = (y: number) => 'M0 ' + (50 + i * 100) + ' C60 ' + (50 + i * 100) + ',40 ' + y + ',100 ' + y;
          return <g key={node}>
            {node !== 'human' && <path d={route(100)} className={selected === node ? 'focus' : ''} />}
            {!!row?.tools.length && <path d={route(300)} className={selected === node || selected === 'tools' ? 'recorded focus' : 'recorded'} />}
            {!!row?.evidence_ids.length && <path d={route(500)} className={selected === node || selected === 'evidence' ? 'recorded focus' : 'recorded'} />}
            {node === 'human' && <path d="M0 450 Q75 500 0 550" className={!replay && advisory ? 'recorded' : ''} />}
          </g>;
        })}
      </g>
    </svg>;
  }
  return <>
    <Panel title="Master orchestrator" subtitle={data.investigation_id + ' · ' + (replay ? 'Recorded events only' : label(data.status))}
      action={replay ? <button className="secondary-button" onClick={() => { setPlaying(false); setStep(null); setSelected('master'); }}>Exit replay</button>
        : <button className="secondary-button" disabled={!canReplay} onClick={() => choose(0)}><RotateCcw size={14} />Replay investigation</button>}>
      {replay && current && <div className="replay-bar">
        <div className="intel-meta"><strong>RECORDED REPLAY</strong><span>Step {step + 1} of {data.events.length} · {formatDate(current.at)}</span></div>
        <div className="replay-actions">
          <button aria-label="Previous event" disabled={!step} onClick={() => choose(step-1)}><ArrowLeft size={15} /></button>
          <button aria-label={playing ? 'Pause replay' : 'Play replay'} onClick={() => {
            if (step === data.events.length - 1) choose(0);
            setPlaying(!playing);
          }}>{playing ? <Pause size={15} /> : <Play size={15} />}</button>
          <button aria-label="Next event" disabled={step >= data.events.length - 1} onClick={() => choose(step+1)}><ArrowRight size={15} /></button>
          <input aria-label="Replay step" type="range" min={0} max={data.events.length - 1} value={step} onChange={e => choose(Number(e.target.value))} />
        </div>
        <p><b>{label(current.role)}</b> · {current.summary}</p>
        <References ids={current.evidence_ids ?? []} evidence={evidence} />
      </div>}
      <div className="agent-counts"><span>{resolved.length} / {visible.length} resolved</span><span>{active.length} active</span><span>{toolNames.length} distinct tools</span><span>{ids.length} references</span></div>
      <div className="agent-workbench">
        <div>
          <p className="graph-hint">Swipe horizontally to inspect the graph. Select a node to see its details below.</p>
          <div className="graph-scroll" tabIndex={0} aria-label="Scrollable agent map">
            <div className="agent-map" role="group" aria-label="Specialist graph">
              <div>{left.map(nodeButton)}</div>{edges(left,false)}
              <div>{center.map(nodeButton)}</div>{edges(right,true)}
              <div>{right.map(nodeButton)}</div>
            </div>
          </div>
          <p className="l2-muted">Dashed lines show routing. Solid lines show recorded tool use, evidence and review. Select a node for details.</p>
        </div>
        <section className="agent-inspector" aria-label="Node details">
          <div className="eyebrow">{replay ? 'RECORDED REPLAY' : 'NODE DETAILS'}</div>
          <h3>{roles[selected][0]}</h3><Status value={state(selected)} />
          <p>{roles[selected][2]}</p>
          {agent && <>
            <h4>Input</h4><p>{agent.spec?.input_schema ?? investigation?.signal?.summary ?? 'Input summary unavailable.'}</p>
            <h4>Outcome</h4><p>{agent.summary || 'No outcome recorded.'}</p>
            {!replay && <dl className="l2-impact-values">
              <div><dt>Duration</dt><dd>{agent.duration_ms == null ? 'Unknown' : agent.duration_ms.toFixed(1) + ' ms'}</dd></div>
              <div><dt>Tool calls</dt><dd>{agent.tool_calls}</dd></div>
              <div><dt>Model calls</dt><dd>{agent.llm_calls}</dd></div>
              <div><dt>Model</dt><dd>{agent.model || (agent.llm_calls ? 'Unknown' : 'None')}</dd></div>
              <div><dt>Tokens in / out</dt><dd>{display(agent.token_usage?.input)} / {display(agent.token_usage?.output)}</dd></div>
              <div><dt>Retries</dt><dd>{agent.retries}</dd></div>
            </dl>}
            <h4>Tools called</h4><List items={agent.tools} empty="No tool calls recorded." />
            <h4>Evidence</h4><References ids={agent.evidence_ids} evidence={evidence} />
          </>}
          {selected === 'master' && <>
            <h4>Signal</h4><p>{investigation?.signal?.summary || 'No summary available.'}</p>
            <h4>Last event</h4><p>{current?.summary || 'No events yet.'}</p>
            {!replay && <p>Input tokens · {display(investigation?.token_usage?.input)}<br />Output tokens · {display(investigation?.token_usage?.output)}</p>}
          </>}
          {selected === 'evidence' && <References ids={ids} evidence={evidence} />}
          {selected === 'tools' && <List items={visible.flatMap(a => a.tools.map(t => label(a.role) + ' · ' + t))} empty="No tool calls recorded." />}
          {!replay && selected === 'independent_critic' && advisory && <><h4>Critic decision</h4><Status value={advisory.critic.status} /><List items={advisory.critic.findings.map(f => f.description)} empty="No findings recorded." /></>}
          {!replay && selected === 'human' && advisory && <><h4>Version {advisory.version}</h4><List items={advisory.blockers} empty="No blockers recorded." /></>}
          {!replay && selected === 'incident_memory' && <List items={data.memory?.matches?.map(hit => hit.incident_id + ' · ' + (hit.similarity * 100).toFixed(1) + '% similarity')} empty="No historical leads recorded." />}
          {!replay && selected === 'semantic_integrity' && data.semantic_integrity && <Status value={data.semantic_integrity.status} />}
        </section>
      </div>
    </Panel>
    <Panel title="Decision timeline" subtitle="Select a recorded event to inspect its evidence.">
      {data.events.length ? <ol className="l2-timeline">{data.events.map((event,index) => <li key={index}>
        <span className="l2-timeline-dot" /><div><strong>{label(event.role)}</strong> <Status value={event.status} />
          <p>{event.summary}</p><small>{formatDate(event.at)}{event.tool ? ' · ' + event.tool : ''}</small>
          {canReplay && <button className="inline-link event-button" onClick={() => { choose(index); window.scrollTo(0,0); }}>Replay step {index + 1}</button>}
        </div>
      </li>)}</ol> : <Empty>No specialist events have been recorded.</Empty>}
    </Panel>
  </>;
}

function References({ ids, evidence }: { ids: string[]; evidence: Evidence[] }) {
  if (!ids.length) return <p className="l2-muted">No evidence references recorded at this step.</p>;
  return <div className="event-references">{ids.map(id => {
    const item = evidence.find(row => row.id === id);
    return item ? <JsonDetails key={id} title={id + ' · ' + (item.tool || item.source)} value={item} /> : <p key={id}>{id} · Detail unavailable</p>;
  })}</div>;
}
