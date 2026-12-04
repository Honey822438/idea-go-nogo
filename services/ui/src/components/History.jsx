import React, { useEffect, useState } from "react";
import { api } from "../api.js";
import VerdictCard, { label } from "./VerdictCard.jsx";

export default function History() {
  const [ideas, setIdeas] = useState([]);
  const [picked, setPicked] = useState([]);
  const [versions, setVersions] = useState(null);
  const [comparison, setComparison] = useState(null);
  const [error, setError] = useState("");

  const load = (promise, set) => promise.then(set).catch((e) => setError(e.message));

  useEffect(() => {
    load(api("/ideas"), setIdeas);
  }, []);

  const toggle = (id) =>
    setPicked((p) => (p.includes(id) ? p.filter((x) => x !== id) : [...p, id].slice(-2)));

  return (
    <section>
      <h2>History</h2>
      {ideas.length === 0 && <p>No ideas yet.</p>}
      <ul>
        {ideas.map((idea) => (
          <li key={idea.idea_id}>
            <input type="checkbox" aria-label={`Compare ${idea.title}`}
              checked={picked.includes(idea.idea_id)} onChange={() => toggle(idea.idea_id)} />{" "}
            <strong>{idea.title}</strong> ({idea.source}) {idea.verdict || "no verdict yet"}
            {idea.score !== null && ` ${idea.score}`} {idea.reason}{" "}
            <button onClick={() => load(api(`/ideas/${idea.idea_id}/versions`), setVersions)}>
              Versions
            </button>
          </li>
        ))}
      </ul>
      <button disabled={picked.length !== 2}
        onClick={() => load(api(`/compare?a=${picked[0]}&b=${picked[1]}`), setComparison)}>
        Compare two ideas
      </button>
      {error && <p role="alert">{error}</p>}
      {comparison && (
        <table>
          <thead>
            <tr><th>Dimension</th>{comparison.ideas.map((i) => <th key={i.idea_id}>{i.title}</th>)}</tr>
          </thead>
          <tbody>
            <tr><th>Verdict</th>{comparison.ideas.map((i) => <td key={i.idea_id}>{i.verdict}</td>)}</tr>
            {Object.entries(comparison.dimensions).map(([d, values]) => (
              <tr key={d}>
                <th>{label(d)}</th>
                {values.map((value, i) => <td key={i}>{value ?? "abstained"}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {versions?.map((v) =>
        v.card ? (
          <VerdictCard key={`${v.card.verdict.idea_id}-${v.version}`} card={v.card} />
        ) : (
          <p key={v.version}>Version {v.version}: no verdict yet.</p>
        ),
      )}
    </section>
  );
}
