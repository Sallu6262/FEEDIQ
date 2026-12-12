import { useEffect, useRef, useState } from "react";

export async function api(path, body, method = "GET") {
  const res = await fetch("/api" + path, {
    method,
    ...(body === undefined ? {} : {
      headers: { "Content-Type": "application/json" }, body: JSON.stringify(body)
    })
  });
  if (!res.ok) throw new Error("The API returned " + res.status + ". Check the connection and retry.");
  return res.json();
}

export function useSession() {
  const [snapshot, setSnapshot] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const generation = useRef(0);

  async function start(profile, interests) {
    const token = ++generation.current;
    setSnapshot(null);
    setBusy(true);
    setError("");
    try {
      const next = await api("/sessions", { profile_id: profile, interests }, "POST");
      if (token === generation.current) setSnapshot(next);
    } catch (err) {
      if (token === generation.current) setError(err.message);
    } finally {
      if (token === generation.current) setBusy(false);
    }
  }

  const id = snapshot?.session_id;
  useEffect(() => {
    if (!id) return;
    let active = true;
    let timer;
    const token = generation.current;
    async function poll() {
      try {
        const next = await api("/sessions/" + id + "/dashboard");
        if (active && token === generation.current) {
          setSnapshot(previous => previous?.session_id === id && previous.revision <= next.revision ? next : previous);
          setError("");
        }
      } catch (err) {
        if (active && token === generation.current) setError(err.message);
      } finally {
        if (active) timer = setTimeout(poll, 2500);
      }
    }
    timer = setTimeout(poll, 2500);
    return () => { active = false; clearTimeout(timer); };
  }, [id]);
  function accept(next) {
    setSnapshot(previous => previous?.session_id === next.session_id && previous.revision <= next.revision
      ? next : previous);
  }
  return { snapshot, error, busy, start, accept };
}
