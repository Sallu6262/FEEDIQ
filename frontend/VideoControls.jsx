import React, { useState } from "react";
import "./VideoControls.css";

/** Video actions stay controlled by Player so API state and playback remain in sync. */
export function VideoControls({
  playing,
  muted,
  liked,
  onTogglePlay,
  onToggleMute,
  onLike,
  onNext,
  playDisabled = false,
  actionDisabled = false,
  vertical = true,
}) {
  const [burst, setBurst] = useState(0);

  function toggleLike() {
    const next = !liked;
    if (next) setBurst(value => value + 1);
    onLike?.(next);
  }

  return <div className={`vc-row ${vertical ? "vc-vertical" : ""}`} role="group" aria-label="Video controls">
    <button className="vc-key vc-glass" data-label={playing ? "Pause" : "Play"}
      aria-label={playing ? "Pause video" : "Play video"} aria-pressed={playing}
      disabled={playDisabled} onClick={onTogglePlay}>
      <svg viewBox="0 0 24 24" className={`vc-icon ${playing ? "is-playing" : ""}`}>
        <path className="vc-play" fill="currentColor" d="M8 5.6v12.8a1 1 0 0 0 1.52.85l10.2-6.4a1 1 0 0 0 0-1.7L9.52 4.75A1 1 0 0 0 8 5.6z" />
        <g className="vc-pause" fill="currentColor">
          <rect x="6" y="4.5" width="4.2" height="15" rx="1.6" />
          <rect x="13.8" y="4.5" width="4.2" height="15" rx="1.6" />
        </g>
      </svg>
    </button>

    <button className="vc-key vc-glass" data-label={muted ? "Sound on" : "Mute"}
      aria-label={muted ? "Turn sound on" : "Mute video"} aria-pressed={muted}
      disabled={actionDisabled} onClick={onToggleMute}>
      <svg viewBox="0 0 24 24" className={`vc-icon ${muted ? "is-muted" : ""}`}>
        <path fill="currentColor" d="M3 9.6a1 1 0 0 1 1-1h3l4.3-3.6a1 1 0 0 1 1.7.77v13.46a1 1 0 0 1-1.7.77L7 15.4H4a1 1 0 0 1-1-1z" />
        <g fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
          <path className="vc-wave vc-wave-1" d="M16 9.2a4 4 0 0 1 0 5.6" />
          <path className="vc-wave vc-wave-2" d="M18.8 6.4a8 8 0 0 1 0 11.2" />
          <path className="vc-slash" d="M16.2 9.6l5 4.8M21.2 9.6l-5 4.8" />
        </g>
      </svg>
    </button>

    <button className={`vc-key vc-rust ${liked ? "is-liked" : ""}`} data-label={liked ? "Unlike" : "Like"}
      aria-label={liked ? "Unlike video" : "Like video"} aria-pressed={liked}
      disabled={actionDisabled} onClick={toggleLike}>
      <svg viewBox="0 0 24 24" className="vc-icon vc-heart">
        <path fill="currentColor" d="M12 21c-.4 0-.8-.1-1.1-.4C6 17.4 2 13.8 2 9.5 2 6.5 4.3 4 7.2 4c1.9 0 3.7 1 4.8 2.7C13.1 5 14.9 4 16.8 4 19.7 4 22 6.5 22 9.5c0 4.3-4 7.9-8.9 11.1-.3.3-.7.4-1.1.4z" />
      </svg>
      {burst > 0 && liked && <span className="vc-burst" key={burst} aria-hidden="true">
        {Array.from({ length: 8 }).map((_, i) => <i key={i} style={{ "--a": `${i * 45}deg` }} />)}
      </span>}
    </button>

    <button className="vc-key vc-orange vc-next" data-label="Next" aria-label="Next video"
      disabled={actionDisabled} onClick={onNext}>
      <svg viewBox="0 0 24 24" className="vc-icon">
        <path className="vc-tri" fill="currentColor" d="M5 5.9v12.2a1 1 0 0 0 1.55.83l8.3-6.1a1 1 0 0 0 0-1.66l-8.3-6.1A1 1 0 0 0 5 5.9z" />
        <rect className="vc-bar" x="17.2" y="4.8" width="3" height="14.4" rx="1.5" fill="currentColor" />
      </svg>
    </button>
  </div>;
}
