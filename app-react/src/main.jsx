import React, {useEffect, useState} from 'react';
import {createRoot} from 'react-dom/client';
import JSONbig from 'json-bigint';
import './styles.css';

// Preserve nanosecond timestamps and integer tick values beyond JS's safe integer range.
const preciseJSON = JSONbig({storeAsString: true, strict: true});
async function api(path, params = {}, signal) {
  const query = new URLSearchParams(params);
  const res = await fetch('/api/' + path + (query.size ? '?' + query : ''), {signal});
  const body = preciseJSON.parse(await res.text());
  if (!res.ok) throw new Error(body.error || `HTTP ${res.status}`);
  return body;
}

function useApi(path, params = {}, enabled = true) {
  const key = JSON.stringify(params);
  const [state, setState] = useState({key:null, data:null, error:null});
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    if (!enabled) return;
    const controller = new AbortController();
    setState({key, data:null, error:null});
    api(path, JSON.parse(key), controller.signal)
      .then(data => { if (!controller.signal.aborted) setState({key,data,error:null}); })
      .catch(error => { if (!controller.signal.aborted) setState({key,data:null,error:error.message}); });
    return () => controller.abort();
  }, [path,key,enabled,retry]);
  return {...(state.key === key && enabled ? state : {data:null,error:null}), retry:()=>setRetry(n=>n+1)};
}

const branches = {damaged:'Damaged · withheld event',clean:'Clean · full reference',repaired:'Repaired · controlled replay'};
const value = n => n == null ? '—' : String(n);
const volatility = n => n == null ? 'Withheld' : Number(n).toExponential(5);
function currency(ticks, half = false) {
  if (ticks == null) return '—';
  // One tick = $0.01; one half-tick = $0.005. Exact decimal display without floating point.
  try {
    const raw = BigInt(ticks) * (half ? 5n : 10n);
    const absolute = raw < 0n ? -raw : raw;
    return `${raw < 0n ? '-' : ''}$${(absolute / 1000n).toLocaleString('en-US')}.${(absolute % 1000n).toString().padStart(3,'0').slice(0,half ? 3 : 2)}`;
  } catch { return '—'; }
}
function Badge({children}) {
  const status = String(children ?? '');
  const cls = status === 'VALID' || status === 'ACCEPTED' ? 'good' :
    /REJECT|INCOMPLETE|MISSING|BLOCKED/.test(status) ? 'fault' : 'neutral';
  return <span className={'badge '+cls}>{status || 'UNAVAILABLE'}</span>;
}
function Result({state, children, label}) {
  if (state.error) return <div className="error" role="alert"><p>{label}: {state.error}</p><button onClick={state.retry}>Retry</button></div>;
  if (!state.data) return <p className="loading" role="status">Loading {label}…</p>;
  return children(state.data);
}
function Metric({name, children}) {
  return <article className="metric"><h3>{name}</h3><div>{children}</div></article>;
}
function Overview({overview, openIncident}) {
  return <Result state={overview} label="run overview">{d => <>
    <section className="panel-heading"><div><p className="eyebrow">01 · Current state</p><h2>Run overview</h2><p className="mono muted">{d.run_id} · {d.instrument}</p></div><button className="primary" onClick={openIncident}>Investigate deliveries →</button></section>
    <div className="metric-grid">
      <Metric name="Book quality"><Badge>{d.current_book_state}</Badge></Metric>
      <Metric name="Arrivals">{value(d.total_events)}</Metric>
      <Metric name="Accepted / rejected or dropped">{value(d.accepted_count)} / {value(d.rejected_count)}</Metric>
      <Metric name="Best bid">{d.current_book_state === 'VALID' ? currency(d.best_bid_ticks) : 'Withheld'}</Metric>
      <Metric name="Best ask">{d.current_book_state === 'VALID' ? currency(d.best_ask_ticks) : 'Withheld'}</Metric>
      <Metric name="Midpoint">{d.current_book_state === 'VALID' ? currency(d.midpoint_half_ticks,true) : 'Withheld'}</Metric>
      <Metric name="Spread">{d.current_book_state === 'VALID' && d.spread_ticks != null ? `${d.spread_ticks} ticks · ${currency(d.spread_ticks)}` : 'Withheld'}</Metric>
    </div>
    <article className="context"><h3>Evidence, not live quotes</h3><p>Record source: <strong>{d.record_source}</strong>. This is a synthetic, credential-free replay study. Local historical calculations use SQLite. Current book validity is not proof that earlier calculation windows are valid.</p></article>
  </>}</Result>;
}
function JsonPanel({title, data}) {
  return <details><summary>{title}</summary><pre>{JSON.stringify(data,null,2)}</pre></details>;
}
function Detail({detail}) {
  return <Result state={detail} label="incident detail">{d => {
    const event=d.event || {}, snap=d.nearest_snapshot, fault=d.injected_fault_info, v=d.volatility_result;
    return <>
      <div className="detail-title"><div><p className="eyebrow">Selected delivery</p><h3 className="mono">{d.delivery_id}</h3></div><Badge>{d.decision?.resulting_book_state}</Badge></div>
      <div className="tag-row"><Badge>{d.source_classification}</Badge><Badge>{d.decision?.code}</Badge></div>
      <p>{d.decision?.reason}</p>
      <dl className="detail-dl"><dt>Record source</dt><dd>{value(d.record_source)}</dd><dt>Provider sequence</dt><dd>{value(event.provider_sequence)}</dd><dt>Receive timestamp</dt><dd>{value(event.receive_time_ns)} ns</dd><dt>Replay timestamp</dt><dd>{value(event.replay_time_ns)} ns</dd><dt>Type / side</dt><dd>{value(event.message_kind)} / {value(event.side)}</dd></dl>
      {fault && <div className="callout fault"><strong>{fault.fault_type}</strong><p>{fault.comment}</p></div>}
      <div className="callout"><strong>Nearest prior valid snapshot</strong>{snap ? <p className="mono">{snap.delivery_id} · Seq {value(snap.provider_sequence)} · {value(snap.receive_time_ns)} ns</p> : <p>No prior valid snapshot in this branch.</p>}</div>
      <div className="callout"><strong>Local 11-sample volatility</strong><p><Badge>{v?.status ?? 'NO UPDATE SAMPLE'}</Badge> {v ? volatility(v.numeric_value) : 'No calculation'}</p></div>
      <h3>Typed dependency path</h3><ol className="chain">{(d.depgraph_chain || []).map(n=><li key={n.node_id}><div><strong>{n.stage}</strong> <span className="muted">({n.units})</span><p>{n.desc}</p><span className="mono muted">Window: [{value(n.time_window?.[0])}, {value(n.time_window?.[1])}] ns</span></div><Badge>{n.status}</Badge></li>)}</ol>
      <JsonPanel title="Engine decision payload" data={d.decision}/><JsonPanel title="Raw event envelope" data={event}/><JsonPanel title="Book metrics" data={d.metrics}/>
    </>;
  }}</Result>;
}
function Investigation({timeline, branch, selected, setSelected}) {
  const [filter,setFilter]=useState('all');
  const [search,setSearch]=useState('');
  const events=timeline.data?.timeline || [];
  const selection=events.some(item=>item.delivery_id===selected) ? selected : null;
  useEffect(()=>{
    if (!events.length || selection) return;
    setSelected(events.find(i=>i.delivery_id==='inc_0061')?.delivery_id || events[0].delivery_id);
  },[events,selection,setSelected]);
  const detail=useApi('incident-detail',{type:branch,delivery_id:selection||''},Boolean(selection));
  const shown=events.filter(e=> (filter==='all'||(filter==='fault' && (e.decision_code !== 'ACCEPTED'||e.resulting_book_state !== 'VALID'))||(filter==='snapshot' && e.message_kind==='SNAPSHOT')) && e.delivery_id.toLowerCase().includes(search.toLowerCase()));
  return <>
    <section className="panel-heading"><div><p className="eyebrow">02 · Event lineage</p><h2>Incident investigation</h2><p className="muted">Inspect arrival order and trace effects on dependent calculations.</p></div></section>
    <div className="incident-grid">
      <section className="panel timeline"><h3>Delivery timeline</h3><label htmlFor="search">Find delivery</label><input id="search" value={search} onChange={e=>setSearch(e.target.value)} placeholder="e.g. inc_0061"/>
        <label htmlFor="filter">Show</label><select id="filter" value={filter} onChange={e=>setFilter(e.target.value)}><option value="all">All arrivals</option><option value="fault">Non-valid or rejected</option><option value="snapshot">Snapshots</option></select>
        <Result state={timeline} label="timeline">{()=><><p className="muted" aria-live="polite">{shown.length} of {events.length} deliveries</p><ul className="event-list">{shown.map(e=><li key={e.delivery_id}><button aria-pressed={e.delivery_id===selection} onClick={()=>setSelected(e.delivery_id)}><span className="mono">{e.delivery_id}</span><span className="muted">{e.side} · {e.message_kind}</span><Badge>{e.decision_code}</Badge></button></li>)}</ul>{!shown.length && <p>No matching deliveries.</p>}</>}</Result>
      </section>
      <section className="panel inspector"><h3 className="sr-only">Delivery inspector</h3>{selection ? <Detail detail={detail}/> : <p>Select an arrival to inspect its record.</p>}</section>
    </div>
  </>;
}
function Recovery({comparison}) {
  const [onlyAffected,setOnlyAffected]=useState(false);
  return <>
    <section className="panel-heading"><div><p className="eyebrow">03 · Historical effects</p><h2>Recovery comparison</h2><p className="muted">Compare clean, damaged and separately repaired volatility windows.</p></div></section>
    <article className="context"><strong>Snapshot recovery does not repair history.</strong><p>Controlled replay reinserts the withheld synthetic event in its original order; it does not imply reconstruction from live data or versioned revision storage.</p></article>
    <Result state={comparison} label="comparison">{d=>{
      const affected=d.comparison.filter(r=>r.is_affected).length;
      const rows=d.comparison.filter(r=>!onlyAffected||r.is_affected);
      return <><div className="summary"><span><b>{d.comparison.length}</b> windows</span><span><b>{affected}</b> affected</span><span><b>{d.comparison.length-affected}</b> unchanged</span></div>
        <p className="muted">{Object.entries(d.record_sources || {}).map(([b,s])=>`${b}: ${s}`).join(' · ')}</p><p>{d.revision_note}</p>
        <label className="check"><input type="checkbox" checked={onlyAffected} onChange={e=>setOnlyAffected(e.target.checked)}/> Show only affected windows</label>
        <div className="table-wrap" tabIndex={0} aria-label="Scrollable recovery comparison"><table><caption className="sr-only">Rolling volatility by replay branch</caption><thead><tr><th scope="col">Delivery</th><th scope="col">Clean</th><th scope="col">Damaged</th><th scope="col">Repaired</th><th scope="col">Window (ns)</th><th scope="col">Affected</th><th scope="col">Explanation</th></tr></thead><tbody>{rows.map(r=><tr key={r.delivery_id}><th scope="row" className="mono">{r.delivery_id}</th>{[['clean_status','clean_value'],['damaged_status','damaged_value'],['recovered_status','recovered_value']].map(([s,v])=><td key={s}><Badge>{r[s]}</Badge><div className="mono">{volatility(r[v])}</div></td>)}<td className="mono">{value(r.window_start_ns)}<br/>{value(r.window_end_ns)}</td><td>{r.is_affected?'Yes':'No'}</td><td>{r.explanation}</td></tr>)}</tbody></table></div></>;
    }}</Result>
  </>;
}
function App() {
  const [branch,setBranch]=useState('damaged');
  const [view,setView]=useState('overview');
  const [selected,setSelected]=useState(null);
  const status=useApi('status');
  const overview=useApi('run-overview',{type:branch});
  const timeline=useApi('timeline',{type:branch},view==='incident');
  const comparison=useApi('recovery-comparison',{},view==='recovery');
  return <>
    <a className="skip" href="#main">Skip to content</a>
    <header><div className="brand"><span className="mark" aria-hidden="true">MT</span><div><h1>MarketTrace</h1><p>Order-book replay workbench</p></div></div><div className="header-status"><Result state={status} label="system status">{d=><><Badge>{d.mode}</Badge><Badge>{d.cloud_status}</Badge><span className="mono">{d.version}</span></>}</Result></div></header>
    <main id="main">
      <div className="toolbar"><nav aria-label="Investigation views">{[['overview','Run overview'],['incident','Incident investigation'],['recovery','Recovery comparison']].map(([id,label])=><button key={id} aria-current={view===id?'page':undefined} onClick={()=>setView(id)}>{label}</button>)}</nav><div className="branch"><label htmlFor="branch">Dataset</label><select id="branch" value={branch} onChange={e=>{setSelected(null);setBranch(e.target.value);}}>{Object.entries(branches).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></div></div>
      <div className="source" aria-live="polite">Synthetic fixture · {overview.data?.record_source ?? 'Replay source loading'} · {branch}</div>
      {view==='overview'?<Overview overview={overview} openIncident={()=>setView('incident')}/>:view==='incident'?<Investigation key={branch} branch={branch} timeline={timeline} selected={selected} setSelected={setSelected}/>:<Recovery comparison={comparison}/>}
    </main><footer>MarketTrace · Vishnu Sai Padyala · Local synthetic investigation</footer>
  </>;
}
createRoot(document.getElementById('root')).render(<App/>);
