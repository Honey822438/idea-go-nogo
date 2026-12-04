import React, { useState } from "react";
import { api } from "../api.js";

const LABELS = {
  demand_pain: "Demand and pain",
  competition: "Competition",
  differentiation: "Differentiation",
  feasibility: "Feasibility",
  risk: "Risk",
  learning: "Learning value",
};

export const label = (dimension) => LABELS[dimension] || dimension;

const safeLink = (url) => (/^https?:\/\//i.test(url) ? url : undefined);

function Evidence({ ids, evidence }) {
  return ids.map((id) => {
    const item = evidence.find((e) => e.evidence_id === id);
    return (
      <a key={id} className="chip" href={safeLink(item?.url)} title={item?.quote}
        target="_blank" rel="noreferrer">
        {id}
      </a>
    );
  });
}

export default function VerdictCard({ card: initial }) {
  const [card, setCard] = useState(initial);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const v = card.verdict;
  const path = `/ideas/${v.idea_id}`;

  async function act(action) {
    setBusy(true);
    setMessage("");
    try {
      await action();
    } catch (error) {
      setMessage(error.message);
    } finally {
      setBusy(false);
    }
  }

  const apply = (option) =>
    act(async () => {
      const next = await api(`${path}/whatif`, {
        method: "POST",
        body: { changes: { [option.dimension]: option.to_score } },
      });
      setCard(next);
      setMessage(`Version ${next.verdict.version} computed by the engine.`);
    });

  const challenge = (dimension) =>
    act(async () => {
      const result = await api(`${path}/challenge`, { method: "POST", body: { dimension } });
      setCard(result.card);
      setMessage(`Claim ${result.action}: ${result.why}`);
    });

  return (
    <article className="card">
      <h3>{card.title} <small>version {v.version}</small></h3>
      <p>
        <strong className={`verdict ${v.verdict}`}>{v.verdict.replace("_", " ")}</strong>{" "}
        <span className="chip">{v.stability}</span>
        {v.score !== null && <span> Score {v.score} / 100.</span>}
        {v.confidence !== null && <span> Confidence {Math.round(v.confidence * 100)}%.</span>}
      </p>
      {v.reasons?.map((reason) => <p key={reason}>{reason}</p>)}
      {v.missing?.length > 0 && (
        <section aria-label="What was missing">
          <h4>What was missing</h4>
          <ul>{v.missing.map((m) => <li key={m}>{m}</li>)}</ul>
        </section>
      )}
      <p>
        {Object.entries(v.gates).map(([gate, result]) => (
          <span key={gate} className={`chip gate-${result}`}>{gate}: {result.replace("_", " ")}</span>
        ))}
      </p>
      <table>
        <thead>
          <tr><th>Dimension</th><th>Score</th><th>Weight</th><th>Reason and evidence</th><th /></tr>
        </thead>
        <tbody>
          {v.scores.map((s) => (
            <tr key={s.dimension}>
              <th>{label(s.dimension)}{v.weakest_dimension === s.dimension && " (weakest)"}</th>
              <td>{s.score === null ? "abstained" : `${s.score} / 5`}</td>
              <td>{Math.round(v.weights[s.dimension])}</td>
              <td>{s.reason} <Evidence ids={s.evidence_ids} evidence={card.evidence || []} /></td>
              <td>
                {s.score !== null && (
                  <button disabled={busy} onClick={() => challenge(s.dimension)}>Challenge</button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {v.flips?.length > 0 && (
        <section>
          <h4>What flips this verdict</h4>
          <ul>{v.flips.map((f) => <li key={f.change}>{f.change}: {f.new_verdict}</li>)}</ul>
        </section>
      )}
      {v.what_would_make_go?.length > 0 && (
        <section>
          <h4>What would make this {v.verdict === "GO" ? "a stable GO" : "GO"}?</h4>
          <ul>
            {v.what_would_make_go.map((o) => (
              <li key={o.dimension}>
                {o.change}: score {o.new_score}, {o.stable ? "stable" : "borderline"}{" "}
                <button disabled={busy} onClick={() => apply(o)}>Apply</button>
              </li>
            ))}
          </ul>
        </section>
      )}
      <p className="muted">
        {v.sensitivity.flipped} of {v.sensitivity.runs} sensitivity runs flipped. Engine{" "}
        {v.versions.engine}, rubrics {v.versions.rubrics}, weights {v.versions.profile_weights}.
        Decision support, not a prediction of success.
      </p>
      {message && <p role="status">{message}</p>}
    </article>
  );
}
