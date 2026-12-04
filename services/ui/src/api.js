// The browser only ever talks to the gateway. Its address is runtime configuration.
const base = () => window.APP_CONFIG?.apiBase || "/api";

export const session = {
  get token() {
    return window.sessionStorage.getItem("token");
  },
  set token(value) {
    if (value) window.sessionStorage.setItem("token", value);
    else window.sessionStorage.removeItem("token");
  },
};

function headers() {
  const result = { "Content-Type": "application/json" };
  if (session.token) result.Authorization = `Bearer ${session.token}`;
  return result;
}

export async function api(path, { method = "GET", body } = {}) {
  const response = await fetch(base() + path, {
    method,
    headers: headers(),
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = Array.isArray(data.detail)
      ? data.detail.map((d) => `${d.loc?.at(-1)}: ${d.msg}`).join("; ")
      : data.detail;
    const error = new Error(detail || `request failed (${response.status})`);
    error.status = response.status;
    throw error;
  }
  return data;
}

// Server-sent events read through fetch, because EventSource cannot send the login header.
export async function streamEvents(runId, onEvent, signal) {
  const response = await fetch(`${base()}/runs/${runId}/events`, { headers: headers(), signal });
  if (!response.ok || !response.body) return;
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) return;
    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split("\n");
    buffer = lines.pop();
    for (const line of lines) {
      if (!line.startsWith("data:")) continue;
      try {
        onEvent(JSON.parse(line.slice(5)));
      } catch {
        // ignore a malformed event; the run status is polled anyway
      }
    }
  }
}
