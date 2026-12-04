import React, { useEffect, useState } from "react";
import { api, session } from "../api.js";
import RunView from "./RunView.jsx";

const list = (text) => text.split(",").map((s) => s.trim()).filter(Boolean);

export function Login({ onDone }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");

  async function submit(path) {
    try {
      const result = await api(path, { method: "POST", body: { email, password } });
      session.token = result.token;
      onDone(path === "/auth/register");
    } catch (e) {
      setError(e.message);
    }
  }

  return (
    <form className="card" onSubmit={(e) => { e.preventDefault(); submit("/auth/login"); }}>
      <h2>Log in</h2>
      <label>Email
        <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
      </label>
      <label>Password (at least 8 characters)
        <input type="password" value={password} minLength={8}
          onChange={(e) => setPassword(e.target.value)} required />
      </label>
      <button>Log in</button>{" "}
      <button type="button" onClick={() => submit("/auth/register")}>Create account</button>
      {error && <p role="alert">{error}</p>}
    </form>
  );
}

const EMPTY = {
  skills: "", interests: "", hours_per_week: 10, weeks_available: 12, team_size: 2,
  compute: "laptop", goal: "portfolio",
};

export function Profile() {
  const [form, setForm] = useState(EMPTY);
  const [message, setMessage] = useState("");

  useEffect(() => {
    api("/profile")
      .then((p) => setForm({ ...p, skills: p.skills.join(", "), interests: p.interests.join(", ") }))
      .catch(() => {});
  }, []);

  const field = (name) => ({
    value: form[name],
    onChange: (e) => setForm({ ...form, [name]: e.target.value }),
  });

  async function save(e) {
    e.preventDefault();
    try {
      const body = {
        skills: list(form.skills),
        interests: list(form.interests),
        hours_per_week: Number(form.hours_per_week),
        weeks_available: Number(form.weeks_available),
        team_size: Number(form.team_size),
        compute: form.compute,
        goal: form.goal,
      };
      const saved = await api("/profile", { method: "PUT", body });
      setMessage(`Saved profile version ${saved.version}.`);
    } catch (error) {
      setMessage(error.message);
    }
  }

  return (
    <form className="card" onSubmit={save}>
      <h2>Your profile</h2>
      <label>Skills (comma separated)<input {...field("skills")} /></label>
      <label>Interests (comma separated)<input {...field("interests")} /></label>
      <label>Hours per week<input type="number" min="0" max="168" {...field("hours_per_week")} /></label>
      <label>Weeks available<input type="number" min="0" max="520" {...field("weeks_available")} /></label>
      <label>Team size<input type="number" min="1" max="20" {...field("team_size")} /></label>
      <label>Compute
        <select {...field("compute")}>
          <option value="laptop">Laptop</option>
          <option value="free_gpu">Free GPU</option>
          <option value="paid">Paid</option>
        </select>
      </label>
      <label>Goal
        <select {...field("goal")}>
          <option value="startup">Startup</option>
          <option value="portfolio">Portfolio</option>
          <option value="course_project">Course project</option>
        </select>
      </label>
      <button>Save profile</button>
      {message && <p role="status">{message}</p>}
    </form>
  );
}

function useRun() {
  const [run, setRun] = useState(null);
  const [error, setError] = useState("");
  async function start(path, body) {
    setError("");
    setRun(null);
    try {
      setRun(await api(path, { method: "POST", body }));
    } catch (e) {
      setError(e.message);
    }
  }
  return { run, error, start };
}

export function Discover() {
  const [niche, setNiche] = useState("");
  const { run, error, start } = useRun();
  return (
    <>
      <form className="card"
        onSubmit={(e) => { e.preventDefault(); start("/discover", { niche: niche || null }); }}>
        <h2>Discover ideas</h2>
        <label>Niche (leave empty for any)
          <input value={niche} maxLength={200} onChange={(e) => setNiche(e.target.value)} />
        </label>
        <button>Find ideas</button>
      </form>
      {error && <p role="alert">{error}</p>}
      {run && <RunView key={run.run_id} run={run} />}
    </>
  );
}

export function Validate() {
  const [title, setTitle] = useState("");
  const [text, setText] = useState("");
  const { run, error, start } = useRun();
  return (
    <>
      <form className="card"
        onSubmit={(e) => { e.preventDefault(); start("/validate", { title, text }); }}>
        <h2>Validate your idea</h2>
        <label>Title
          <input value={title} minLength={3} maxLength={120} required
            onChange={(e) => setTitle(e.target.value)} />
        </label>
        <label>Describe it (who it is for and what it does)
          <textarea value={text} minLength={20} maxLength={4000} rows={5} required
            onChange={(e) => setText(e.target.value)} />
        </label>
        <button>Validate</button>
      </form>
      {error && <p role="alert">{error}</p>}
      {run && <RunView key={run.run_id} run={run} />}
    </>
  );
}
