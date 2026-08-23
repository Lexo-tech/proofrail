const API_URL = import.meta.env.VITE_API_URL || "http://127.0.0.1:9090";

async function request(path, options = {}) {
  const token = localStorage.getItem("proofrail_token");
  const response = await fetch(`${API_URL}${path}`, {
    ...options,
    headers: { Accept: "application/json", ...(options.body ? { "Content-Type": "application/json" } : {}), ...(token ? { Authorization: `Bearer ${token}` } : {}), ...options.headers },
  });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body.detail || `Request failed (${response.status})`);
  return body;
}

export const api = {
  get: (path) => request(path),
  post: (path, body) => request(path, { method: "POST", body: JSON.stringify(body) }),
  patch: (path, body) => request(path, { method: "PATCH", body: JSON.stringify(body) }),
  signIn(token, user) { localStorage.setItem("proofrail_token", token); localStorage.setItem("proofrail_user", JSON.stringify(user)); },
  signOut() { localStorage.removeItem("proofrail_token"); localStorage.removeItem("proofrail_user"); },
  user: () => JSON.parse(localStorage.getItem("proofrail_user") || "null"),
};
