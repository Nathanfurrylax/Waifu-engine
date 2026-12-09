const Api = (() => {
  const cfg = window.APP_CONFIG;
  const store = { get: k => { try { return localStorage.getItem(k); } catch { return null; } },
                  set: (k, v) => { try { localStorage.setItem(k, v); } catch {} } };
  function headers() {
    const h = { "Content-Type": "application/json" };
    const cred = store.get("credential") || "";
    if (cfg.AUTH === "dev") h["X-Dev-User"] = cred; else h["Authorization"] = "Bearer " + cred;
    return h;
  }
  async function call(method, path, body) {
    const r = await fetch(cfg.API_URL + path, { method, headers: headers(), body: body ? JSON.stringify(body) : undefined });
    const data = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(data.detail ? (typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail)) : r.statusText);
    return data;
  }
  return {
    credential: () => store.get("credential"), setCredential: v => store.set("credential", v),
    characters: q => call("GET", "/characters?limit=100" + (q ? "&q=" + encodeURIComponent(q) : "")),
    favorites: () => call("GET", "/favorites"),
    addFavorite: id => call("POST", `/favorites/${id}`), removeFavorite: id => call("DELETE", `/favorites/${id}`),
    rate: (id, score) => call("POST", `/ratings/${id}`, { score }),
    feedback: (id, value) => call("POST", `/feedback/${id}`, { value }),
    recommendations: refresh => call(refresh ? "POST" : "GET", refresh ? "/recommendations/refresh" : "/recommendations"),
    profile: () => call("GET", "/preferences/profile"),
  };
})();
