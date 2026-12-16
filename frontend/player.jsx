import React, { useCallback, useEffect, useRef, useState } from "react";
import { api } from "./session";
import { VideoControls } from "./VideoControls";

// Only media time traversed while playing on screen contributes to watch time.
export function Player({ session, accept, feed }) {
  const video = useRef(null);
  const panel = useRef(null);
  const newest = useRef(session);
  newest.current = session;
  const visible = useRef(false);
  const lastTime = useRef(null);
  const elapsed = useRef(0);
  const endedPasses = useRef(0);
  const pending = useRef(null);
  const locked = useRef(false);
  const acknowledged = useRef(-1);
  const leaving = useRef(false);
  const [liked, setLiked] = useState(false);
  const [muted, setMuted] = useState(true);
  const [playing, setPlaying] = useState(false);
  const [saving, setSaving] = useState(false);
  const [problem, setProblem] = useState("");
  const [failed, setFailed] = useState(false);
  const [retry, setRetry] = useState(false);
  const swipe = useRef(null);
  const wheelTime = useRef(0);
  const item = session.current;

  const sample = useCallback((stop = false) => {
    const v = video.current;
    if (!v) return;
    if (lastTime.current !== null)
      elapsed.current += Math.max(0, v.currentTime - lastTime.current) * 1000;
    lastTime.current = stop ? null : v.currentTime;
  }, []);

  function play(v) {
    if (v.ended) v.currentTime = 0;
    lastTime.current = v.currentTime;
    return v.play().catch(() => { lastTime.current = null; });
  }

  function watchedMs() {
    if (lastTime.current !== null) sample();
    // The catalogue rounds each pass to milliseconds, as does the store's
    // full-replay check. Avoid losing one millisecond across multiple passes.
    const measured = Math.round(elapsed.current);
    const completedMs = endedPasses.current * item.duration_ms;
    return Math.abs(measured - completedMs) <= endedPasses.current ? completedMs : measured;
  }

  function body(advance, like) {
    const watch = watchedMs();
    return {event_id: crypto.randomUUID(), sequence: newest.current.revision + 1,
      impression: session.impression, watch_ms: watch, liked: like, advance,
      rewatches: Math.max(0, Math.min(endedPasses.current, Math.floor(watch / item.duration_ms)) - 1)};
  }

  async function send(advance, like) {
    if (locked.current || leaving.current) return;
    if (advance) video.current?.pause();
    const event = pending.current || body(advance, like);
    pending.current = event;
    locked.current = true;
    setSaving(true);
    setProblem("");
    try {
      const next = await api("/sessions/" + session.session_id + "/events", event, "POST");
      acknowledged.current = event.watch_ms;
      leaving.current = event.advance;
      pending.current = null;
      setRetry(false);
      setLiked(event.liked);
      accept(next);
    } catch (err) {
      setProblem(err.message);
      setRetry(true);
    } finally {
      locked.current = false;
      setSaving(false);
    }
  }

  const onExit = useRef(null);
  onExit.current = () => {
    if (leaving.current || locked.current) return;
    const event = pending.current || body(false, liked);
    if (!pending.current && event.watch_ms <= Math.max(0, acknowledged.current)) return;
    pending.current = event;
    fetch("/api/sessions/" + session.session_id + "/events", {
      method: "POST", headers: {"Content-Type":"application/json"},
      body: JSON.stringify(event), keepalive: true
    }).catch(() => {});
  };

  useEffect(() => {
    const v = video.current;
    if (!v) return;
    visible.current = false;
    const pauseHidden = () => { if (document.hidden || !visible.current) { sample(true); v.pause(); } };
    const observer = new IntersectionObserver(([entry]) => {
      const entered = !visible.current && entry.intersectionRatio >= 0.5;
      visible.current = entry.intersectionRatio >= 0.5;
      pauseHidden();
      if (entered && feed && !document.hidden && v.paused && !v.ended) play(v);
    }, {threshold: [0, 0.5]});
    observer.observe(v);
    document.addEventListener("visibilitychange", pauseHidden);
    const exit = () => onExit.current?.();
    window.addEventListener("pagehide", exit);
    return () => {
      observer.disconnect();
      document.removeEventListener("visibilitychange", pauseHidden);
      window.removeEventListener("pagehide", exit);
    };
  }, [feed, sample]);

  useEffect(() => () => onExit.current?.(), []);

  // Keep the impression alive across tabs and publish any newly watched time.
  useEffect(() => {
    if (feed || saving || retry) return;
    video.current?.pause();
    sample(true);
    if (watchedMs() > Math.max(0, acknowledged.current)) send(false, liked);
  }, [feed, saving, retry, liked, sample]);

  // Scroll gestures are scoped to the player. Momentum from the previous
  // impression cannot immediately skip the freshly mounted clip.
  useEffect(() => {
    const node = panel.current;
    if (!feed || !node) return;
    const mounted = performance.now();
    let distance = 0;
    function scroll(e) {
      if (Math.abs(e.deltaX) > Math.abs(e.deltaY) || e.deltaY <= 0) return;
      e.preventDefault();
      const now = performance.now();
      const gap = now - wheelTime.current;
      wheelTime.current = now;
      if (now - mounted < 600 || retry) return;
      if (gap > 180) distance = 0;
      distance += e.deltaY;
      if (distance >= 65) { distance = 0; send(true, liked); }
    }
    node.addEventListener("wheel", scroll, {passive:false});
    return () => node.removeEventListener("wheel", scroll);
  }, [feed, liked, retry]);

  return <div className="player" ref={panel}
    onTouchStart={e => {swipe.current = e.touches[0].clientY;}}
    onTouchEnd={e => {if (feed && !retry && swipe.current !== null &&
      swipe.current - e.changedTouches[0].clientY > 65) send(true, liked); swipe.current = null;}}>
    <div className="stage">
      {failed || !item.media_url ? <p>Playback unavailable for this clip.</p> :
      <video ref={video} muted={muted} playsInline preload="metadata" src={item.media_url}
        aria-label={item.title || item.id} onError={() => setFailed(true)}
        onPlay={() => {if (visible.current && !document.hidden) sample();}}
        onPlaying={() => {if (!document.hidden && visible.current) {sample(); setPlaying(true);}
          else video.current?.pause();}}
        onTimeUpdate={() => {if (lastTime.current !== null) sample();}}
        onWaiting={() => setPlaying(false)}
        onPause={() => {sample(true); setPlaying(false);}}
        onEnded={() => {sample(true); endedPasses.current++; setPlaying(false);
          if (!pending.current) send(false, liked);}} />}
      <aside className="watch-insight" aria-label="Predicted engagement for this video">
        <div><strong>{(item.capped_watch_ratio * 100).toFixed(0)}%</strong><span>watch</span></div>
        <i aria-hidden="true" />
        <div><strong>{item.expected_capped_watch_seconds?.toFixed(1) ?? "--"}<small>s</small></strong><span>predicted</span></div>
        <i aria-hidden="true" />
        <div><strong>{(item.long_view_probability * 100).toFixed(0)}%</strong><span>long view</span></div>
      </aside>
    </div>
    <VideoControls
      playing={playing}
      muted={muted}
      liked={liked}
      vertical
      playDisabled={failed || saving}
      actionDisabled={saving || retry}
      onTogglePlay={() => {const v = video.current; if (!v) return; if (v.paused) play(v); else v.pause();}}
      onToggleMute={() => setMuted(v => !v)}
      onLike={next => send(false, next)}
      onNext={() => send(true, liked)}
    />
    <div className="player-controls">
      <div className="clip-label"><small><span className="sparkle">&#10022;</span> {item.category_name}</small><h2>{item.title || item.id}</h2></div>
      {problem && <p role="alert">{problem} {retry && <button onClick={() => send(false, liked)}>Retry event</button>}</p>}
    </div>
  </div>;
}
