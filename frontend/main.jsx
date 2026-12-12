import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { api, useSession } from "./session";
import { Player } from "./player";
import "./style.css";

const pct = value => (100 * value).toFixed(1) + "%";
const sec = value => (value / 1000).toFixed(1) + " s";

function Setup({ start, busy }) {
  const [options, setOptions] = useState(null);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  const [profile, setProfile] = useState("");
  const [interest, setInterest] = useState("");
  useEffect(() => {
    let active = true;
    api("/session-options").then(value => { if (active) { setOptions(value); setError(""); } })
      .catch(err => { if (active) setError(err.message); });
    return () => { active = false; };
  }, [retry]);
  return <section className="setup">
    <h2>Viewer profile</h2>
    <form onSubmit={e => { e.preventDefault(); start(profile === "" ? null : Number(profile),
      interest === "" ? [] : [Number(interest)]); }}>
      <label>Start with<select value={profile} onChange={e => setProfile(e.target.value)}>
        <option value="">A new viewer</option>
        {options?.profiles.map(id => <option key={id} value={id}>Historical viewer {id}</option>)}
      </select></label>
      <label>Starting interest<select value={interest} onChange={e => setInterest(e.target.value)}>
        <option value="">No preference</option>
        {options?.categories.map(c => <option value={c} key={c}>{options.category_names?.[c] || ("Category " + c)}</option>)}
      </select></label>
      <button disabled={!options || busy}>{busy ? "Opening session..." : "Start session"}</button>
    </form>
    {error && <p role="alert">{error} <button onClick={() => setRetry(v => v + 1)}>Retry</button></p>}
  </section>;
}

function Observations({ s }) {
  const t = s.session_totals;
  return <section><h2>Observed activity</h2>
    <table><thead><tr><th>Measure</th><th>This session</th><th>Historical</th></tr></thead><tbody>
      {[
        ["Impressions", t.impressions, s.historical_totals.impressions],
        ["Likes", t.likes, s.historical_totals.likes],
        ["Visible watch time", sec(t.watch_ms), null],
        ["Completions", t.completions, null], ["Short skips", t.skips, null], ["Rewatches", t.rewatches, null]
      ].map(([label, live, past]) => <tr key={label}><th scope="row">{label}</th><td>{live}</td><td>{past ?? "—"}</td></tr>)}
    </tbody></table>
    <p className="note">{t.completions} of {t.impressions} observed impressions reached full duration.</p>
  </section>;
}

function Dashboard({ s }) {
  const item = s.current;
  const top = Object.entries(s.category_watch_affinity).sort((a,b) => b[1]-a[1]).slice(0,5);
  return <>
    <section className="forecast"><div className="forecast-head"><h2>Current prediction</h2>
      <span>{item.category_name || ("Category " + item.category)}</span></div>
      <div className="forecast-body"><div><span className="readout">{pct(item.capped_watch_ratio)}</span>
        <p>Predicted watch ratio</p></div><div className="secondary">
        <strong>{item.expected_capped_watch_seconds?.toFixed(1) ?? "—"} s</strong><span>Expected capped watch</span>
        <strong>{pct(item.long_view_probability)}</strong><span>Long-view probability</span></div></div>
      <div className="ruler"><i style={{width:pct(item.capped_watch_ratio)}} /></div>
      <div className="ruler-label"><span>0 s</span><span>{sec(item.duration_ms)}</span></div>
      <p className="clip">Current clip <b>{item.title || item.id}</b></p>
    </section>
    <div className="columns"><Observations s={s}/><section><h2>Viewer affinities</h2>
      <p className="segment">{s.segment === null ? "Insufficient history for a segment" : "Audience segment " + s.segment}</p>
      {top.map(([c,v]) => <div className="bar" key={c}><span>Category {c}</span><i><b style={{width:pct(v)}} /></i>
        <strong>{pct(v)}</strong></div>)}
      <p className="note">Top five smoothed category watch ratios.</p></section></div>
    <section><h2>Upcoming queue</h2><div className="scroll"><table><thead><tr>
      {["Clip","Category","Watch ratio","Long view","Category signal","Score"].map(v=><th key={v}>{v}</th>)}
      </tr></thead><tbody>{s.upcoming.map(c=><tr key={c.id}><th scope="row">{c.title || c.id}</th><td>{c.category_name || c.category}</td>
        <td>{pct(c.capped_watch_ratio)}</td><td>{pct(c.long_view_probability)}</td>
        <td>{pct(c.category_signal)}</td><td>{c.score.toFixed(3)}</td></tr>)}</tbody></table></div>
      {!s.upcoming.length && <p>No more clips in this queue.</p>}
      <p className="note">Ranking recipe {s.recipe.replaceAll("_"," ")}. Scores combine predicted watch ratio, long views and category affinity.</p>
    </section>
    <footer>Model <code>{s.model_version}</code><a href={"/api/sessions/"+s.session_id+"/dashboard"}>Session JSON</a><span>Revision {s.revision}</span></footer>
  </>;
}

function App() {
  const {snapshot, start, busy, error, accept} = useSession();
  const [mode, setMode] = useState("Dashboard");
  const [pane, setPane] = useState("Player");
  return <><header><div className="brand"><i aria-hidden="true">▥</i>FeedIQ</div><span>Audience intelligence</span></header>
    <main><h1>Session dashboard</h1><Setup start={start} busy={busy}/>
    {error && <p role="alert">{error}</p>}
    {snapshot ? <><nav className="modes" aria-label="Viewing mode">
      {["Dashboard", "Feed", "Hybrid"].map(m => <button key={m} aria-pressed={mode === m}
        onClick={() => setMode(m)}>{m}</button>)}</nav>
      {mode === "Hybrid" && <nav className="compact-panes" aria-label="Hybrid panel">
        {["Player","Analytics"].map(p => <button key={p} aria-pressed={pane === p}
          onClick={() => setPane(p)}>{p}</button>)}
      </nav>}
      <div className={"workspace mode-" + mode.toLowerCase() + " pane-" + pane.toLowerCase()}>
        <Player key={snapshot.session_id + ":" + snapshot.impression} session={snapshot} accept={accept} feed={mode !== "Dashboard"} />
        <div className="analytics"><Dashboard s={snapshot}/></div>
      </div></> : <p className="empty">{busy ? "Loading viewer history and predictions..." :
      "Start a session to see the model’s first prediction and follow how the queue changes."}</p>}</main></>;
}

createRoot(document.getElementById("root")).render(<App/>);
