import React, { useEffect, useState } from "react";
import { api, streamEvents } from "../api.js";
import VerdictCard from "./VerdictCard.jsx";

const FINISHED = ["completed", "failed"];

export default function RunView({ run: initial, pollMs = 2000 }) {
  const [run, setRun] = useState(initial);
  const [events, setEvents] = useState([]);
  const [answer, setAnswer] = useState("");
  const [error, setError] = useState("");
  const finished = FINISHED.includes(run.status);

  const active = ["queued", "running"].includes(run.status);

  // reconnects after an answer or approval; the orchestrator replays the run's events
  useEffect(() => {
    if (!active) return undefined;
    const controller = new AbortController();
    let timer;
    async function connect() {
      const seen = [];
      await streamEvents(run.run_id, (e) => {
        seen.push(e);
        setEvents((all) => (seen.length >= all.length ? [...seen] : all));
      }, controller.signal).catch(() => {});
      if (!controller.signal.aborted) timer = setTimeout(connect, pollMs);
    }
    connect();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [run.run_id, active, pollMs]);

  useEffect(() => {
    if (finished) return undefined;
    const timer = setInterval(async () => {
      try {
        setRun(await api(`/runs/${run.run_id}`));
        setError("");
      } catch (e) {
        setError(e.message);
      }
    }, pollMs);
    return () => clearInterval(timer);
  }, [run.run_id, finished, pollMs]);

  async function send(path, body) {
    try {
      await api(`/runs/${run.run_id}/${path}`, { method: "POST", body });
      setRun({ ...run, status: "running", approval: null, question: null });
    } catch (e) {
      setError(e.message);
    }
  }

  // each event carries the run's total so far
  const spend = Math.max(run.spend_usd || 0, ...events.map((e) => e.cost_usd || 0));
  const ranked = [...run.cards].sort((a, b) => (b.verdict.score ?? -1) - (a.verdict.score ?? -1));

  return (
    <section>
      <h2>Run {run.status.replace("_", " ")}</h2>
      {run.cache_hit && <p><span className="chip">cache hit</span> No new model calls.</p>}
      <p>Spend so far: ${spend.toFixed(4)}</p>
      {events.length > 0 && (
        <ol aria-label="Live progress">
          {events.map((e, i) => (
            <li key={i}>
              <strong>{e.agent}</strong> {e.tool && <code>{e.tool}</code>} {e.message}
            </li>
          ))}
        </ol>
      )}
      {run.status === "waiting_approval" && run.approval && (
        <div className="card" role="alertdialog" aria-label="Approval needed">
          <p>{run.approval.message} Estimated cost: ${run.approval.estimated_cost_usd.toFixed(4)}</p>
          <button onClick={() => send("approve", { approved: true })}>Approve</button>{" "}
          <button onClick={() => send("approve", { approved: false })}>Decline</button>
        </div>
      )}
      {run.status === "waiting_answer" && run.question && (
        <form className="card" onSubmit={(e) => { e.preventDefault(); send("answer", { answer }); }}>
          <label>{run.question}
            <input value={answer} onChange={(e) => setAnswer(e.target.value)} required />
          </label>
          <button>Send answer</button>
        </form>
      )}
      {run.error && <p role="alert">{run.error}</p>}
      {error && <p role="alert">{error}</p>}
      {ranked.map((card) => <VerdictCard key={card.verdict.idea_id} card={card} />)}
    </section>
  );
}
