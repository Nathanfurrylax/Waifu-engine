const Api = (() => {
  async function headers() {
    const h = { "Content-Type": "application/json" };
    const token = await Auth.getAccessToken();
    if (!token) throw new Error("Connecte-toi avec Discord pour continuer.");
    h.Authorization = "Bearer " + token;
    return h;
  }
  async function call(method, path, body) {
    const r = await fetch((window.APP_CONFIG.API_URL || "") + path, {
      method, headers: await headers(), body: body ? JSON.stringify(body) : undefined
    });
    const data = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(data.detail ? (typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail)) : r.statusText);
    return data;
  }
  return {
    characters: q => call("GET", "/characters?limit=100" + (q ? "&q=" + encodeURIComponent(q) : "")),
    favorites: () => call("GET", "/favorites"),
    addFavorite: id => call("POST", `/favorites/${id}`),
    removeFavorite: id => call("DELETE", `/favorites/${id}`),
    rate: (id, score) => call("POST", `/ratings/${id}`, { score }),
    feedback: (id, value) => call("POST", `/feedback/${id}`, { value }),
    recommendations: refresh => call(refresh ? "POST" : "GET", refresh ? "/recommendations/refresh" : "/recommendations"),
    profile: () => call("GET", "/preferences/profile"),
    catalogSources: () => call("GET", "/catalog/sources"),
    searchExternal: (provider, q, limit = 20) => call("GET", `/catalog/search/${encodeURIComponent(provider)}?q=${encodeURIComponent(q)}&limit=${limit}`),
    importExternal: (provider, externalId, q) => call("POST", `/catalog/import/${encodeURIComponent(provider)}/${encodeURIComponent(externalId)}?q=${encodeURIComponent(q)}`),
    verifyCatalogImport: id => call("GET", `/catalog/verify/${encodeURIComponent(id)}`),
    importCatalog: (provider, q, limit = 20) => call("POST", `/catalog/import/${encodeURIComponent(provider)}?q=${encodeURIComponent(q)}&limit=${limit}`),
    catalogImages: (provider, tags = [], limit = 10) => call("GET", `/catalog/images/${encodeURIComponent(provider)}?tags=${encodeURIComponent(tags.join(","))}&limit=${limit}`),
  };
})();
