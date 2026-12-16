import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { Tab, TabGroup, TabList, TabPanel, TabPanels } from "@headlessui/react";
import { Button } from "@heroui/react/button";
import { api, useSession } from "./session";
import { Player } from "./player";
import "./ui.css";
import "./style.css";
import "./phone.css";

const pct = value => (100 * value).toFixed(1) + "%";
const sec = value => (value / 1000).toFixed(1) + " s";

function Setup({ start, busy }) {
  const [options, setOptions] = useState(null);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  const [profile, setProfile] = useState("");
  const [interest, setInterest] = useState("");
  function begin() {
    if (!options || busy) return;
    start(profile === "" ? null : Number(profile), profile === "" && interest !== "" ? [Number(interest)] : []);
  }
  useEffect(() => {
    let active = true;
    api("/session-options").then(value => { if (active) { setOptions(value); setError(""); } })
      .catch(err => { if (active) setError(err.message); });
    return () => { active = false; };
  }, [retry]);
  return <section className="setup card">
    <div className="section-kicker">GET STARTED</div><h2>Who's watching?</h2>
    <form onSubmit={e => { e.preventDefault(); begin(); }}>
      <label><span>Viewer</span><select value={profile} onChange={e => setProfile(e.target.value)}>
        <option value="">New viewer</option>
        {options?.profiles.map(id => <option key={id} value={id}>Historical viewer {id}</option>)}
      </select></label>
      <label><span>Pick a topic</span><select disabled={profile !== ""} value={profile === "" ? interest : ""} onChange={e => setInterest(e.target.value)}>
        {profile !== "" && <option value="">Using viewer history</option>}
        {profile === "" && <option value="">No preference</option>}
        {options?.categories.filter(c => options.category_names[c]).map(c =>
          <option value={c} key={c}>{options.category_names[c]}</option>)}
      </select></label>
      <Button type="button" className="start-button" isDisabled={!options || busy} isPending={busy}
        onPress={begin}>{busy ? "Starting..." : <>Start watching <span aria-hidden="true">&#8599;</span></>}</Button>
    </form>
    {error && <p role="alert">{error} <button onClick={() => setRetry(v => v + 1)}>Retry</button></p>}
  </section>;
}

function Observations({ s }) {
  const t = s.session_totals;
  return <section className="insight-card activity-card card"><div className="section-kicker">YOUR SESSION</div><h2>Observed activity</h2>
    <table><thead><tr><th>Measure</th><th>This session</th><th>Historical</th></tr></thead><tbody>
      {[
        ["Impressions", t.impressions, s.historical_totals.impressions],
        ["Likes", t.likes, s.historical_totals.likes],
        ["Visible watch time", sec(t.watch_ms), null],
        ["Completions", t.completions, null], ["Short skips", t.skips, null], ["Rewatches", t.rewatches, null]
      ].map(([label, live, past]) => <tr key={label}><th scope="row">{label}</th><td>{live}</td><td>{past ?? "-"}</td></tr>)}
    </tbody></table>
    <p className="note">{t.completions} of {t.impressions} observed impressions reached full duration.</p>
  </section>;
}

function Dashboard({ s }) {
  const item = s.current;
  const top = Object.entries(s.category_watch_affinity).sort((a,b) => b[1]-a[1]).slice(0,5);
  return <>
    <section className="forecast insight-card card"><div className="forecast-head"><div><div className="section-kicker">MODEL READOUT / LIVE</div><h2>How this clip may land</h2></div>
      <span className="category-pill badge badge-outline">&#10022; {item.category_name || ("Category " + item.category)}</span></div>
      <div className="forecast-body"><div><span className="readout">{pct(item.capped_watch_ratio)}</span>
        <p>Predicted watch ratio</p></div><div className="secondary">
        <strong>{item.expected_capped_watch_seconds?.toFixed(1) ?? "--"} s</strong><span>Expected capped watch</span>
        <strong>{pct(item.long_view_probability)}</strong><span>Long-view probability</span></div></div>
      <div className="ruler"><i style={{width:pct(item.capped_watch_ratio)}} /></div>
      <div className="ruler-label"><span>0 s</span><span>{sec(item.duration_ms)}</span></div>
      <p className="clip">Current clip <b>{item.title || item.id}</b></p>
    </section>
    <div className="columns"><Observations s={s}/><section className="insight-card affinity-card card"><div className="section-kicker">AUDIENCE INTELLIGENCE</div><h2>What holds your attention</h2>
      <p className="segment">{s.segment === null ? "Insufficient history for a segment" : "Audience segment " + s.segment}</p>
      {top.map(([c,v]) => <div className="bar" key={c}><span>Category {c}</span><i><b style={{width:pct(v)}} /></i>
        <strong>{pct(v)}</strong></div>)}
      <p className="note">Top five smoothed category watch ratios.</p></section></div>
    <section className="insight-card queue-card card"><div className="section-kicker">PERSONALIZED FOR YOU</div><h2>Up next</h2><div className="scroll"><table><thead><tr>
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
  const [mode, setMode] = useState("Feed");
  const [theme, setTheme] = useState(() => {
    try { return localStorage.getItem("feediq-theme") === "dark" ? "dark" : "light"; }
    catch { return "light"; }
  });
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    document.documentElement.classList.toggle("dark", theme === "dark");
    document.querySelector('meta[name="theme-color"]')?.setAttribute("content", theme === "dark" ? "#151210" : "#f3eee3");
    try { localStorage.setItem("feediq-theme", theme); } catch {}
  }, [theme]);
  return <><header><div className="brand"><i aria-hidden="true">f</i><span>feed<span className="brand-accent">iq</span></span></div>
    <button type="button" className="theme-toggle" aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
      aria-pressed={theme === "dark"} onClick={() => setTheme(value => value === "dark" ? "light" : "dark")}>
      {theme === "dark" ? <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M4.93 4.93l1.42 1.42m11.3 11.3 1.42 1.42M2 12h2m16 0h2M4.93 19.07l1.42-1.42m11.3-11.3 1.42-1.42"/></svg>
        : <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20.2 15.4A8.5 8.5 0 0 1 8.6 3.8 8.5 8.5 0 1 0 20.2 15.4Z"/></svg>}
    </button></header>
    <main>{snapshot && <div className="page-heading"><div><h1>For you<span>.</span></h1></div></div>}{!snapshot && <Setup start={start} busy={busy}/>}
    {error && <p role="alert">{error}</p>}
    {snapshot ? <TabGroup selectedIndex={mode === "Dashboard" ? 1 : 0} onChange={index => setMode(index === 0 ? "Feed" : "Dashboard")}>
      <TabList className="modes tabs tabs-box" aria-label="Viewing mode">
        <Tab className={({ selected }) => `tab${selected ? " tab-active" : ""}`}>Feed</Tab>
        <Tab className={({ selected }) => `tab${selected ? " tab-active" : ""}`}>Insights</Tab>
      </TabList>
      <TabPanels>
        <TabPanel unmount={false} className="tab-panel"><div className="workspace mode-feed pane-player">
          <Player key={snapshot.session_id + ":" + snapshot.impression} session={snapshot} accept={accept} feed={mode === "Feed"} />
        </div></TabPanel>
        <TabPanel className="tab-panel"><div className="workspace mode-dashboard pane-analytics">
          <div className="analytics"><Dashboard s={snapshot}/></div>
        </div></TabPanel>
      </TabPanels>
    </TabGroup> : <p className="empty">{busy ? "Loading viewer history and predictions..." :
      "Start a session to see the model's first prediction and follow how the queue changes."}</p>}</main></>;
}

createRoot(document.getElementById("root")).render(<App/>);
