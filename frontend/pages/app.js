const view = document.getElementById("view"), tabs = document.querySelectorAll("nav button");
const authButton = document.getElementById("auth-button"), authStatus = document.getElementById("auth-status");
let current = "reco";
function toast(msg) { const t = el("div", { class: "toast" }, msg); document.body.append(t); setTimeout(() => t.remove(), 2500); }
async function guard(fn) { try { return await fn(); } catch (e) { toast("Erreur : " + e.message); } }

async function showReco(refresh = false) {
  view.replaceChildren(el("p", {}, "Calcul des recommandations…"));
  const data = await guard(() => Api.recommendations(refresh)); if (!data) return;
  const onAction = async (kind, item, score) => {
    const id = item.character_id;
    const action = kind === "fav" ? () => Api.addFavorite(id)
      : kind === "rate" ? () => Api.rate(id, score)
      : () => Api.feedback(id, kind);
    const saved = await guard(action);
    if (!saved) return;
    const messages = {
      fav: "❤️ Ajouté aux favoris",
      like: "👍 J'aime enregistré",
      neutral: "😐 Avis neutre enregistré",
      dislike: "👎 Je n'aime pas enregistré",
      not_interested: "🚫 Pris en compte : pas intéressé",
      rate: `⭐ Note de ${score}/10 enregistrée`
    };
    toast(messages[kind] || "Avis enregistré");
    showReco(false);
  };
  view.replaceChildren(
    el("p", {}, `Seuil dynamique : ${data.meta.threshold} % · profil ${Math.round(data.meta.maturity * 100)} % mature · `,
      el("button", { onclick: () => showReco(true) }, "🔄 Nouvelles suggestions")),
    data.items.length ? el("div", { class: "grid" }, data.items.map(i => recommendationCard(i, onAction)))
                      : el("p", {}, "Aucune suggestion : ajoute des favoris depuis le catalogue."));
}

async function showCatalog() {
  const input = el("input", { type: "search", placeholder: "Rechercher un personnage…" });
  const grid = el("div", { class: "grid" });
  const load = async () => {
    const list = await guard(() => Api.characters(input.value.trim())); if (!list) return;
    grid.replaceChildren(...list.map(c => {
      const feedbackButton = (label, value, cls = "") => el("button", {
        type: "button", class: cls,
        onclick: async () => {
          const saved = await guard(() => value === "favorite" ? Api.addFavorite(c.id) : Api.feedback(c.id, value));
          if (saved) toast(value === "favorite" ? "❤️ Ajouté aux favoris" : "Avis enregistré");
        }
      }, label);
      const rating = el("select", {
        class: "rating-select", "aria-label": `Noter ${c.name} sur 10`,
        onchange: async e => {
          const score = Number(e.target.value);
          if (!score) return;
          const saved = await guard(() => Api.rate(c.id, score));
          if (saved) toast(`⭐ Note de ${score}/10 enregistrée`);
          e.target.value = "";
        }
      }, el("option", { value: "" }, "Note /10…"),
         ...Array.from({ length: 10 }, (_, i) => el("option", { value: i + 1 }, `${i + 1}/10`)));
      return characterCard(c, el("div", { class: "actions feedback-actions" },
        feedbackButton("❤️ Favori", "favorite", "favorite-action"),
        feedbackButton("👍 J'aime", "like", "positive-action"),
        feedbackButton("😐 Neutre", "neutral", "ghost"),
        feedbackButton("👎 Je n'aime pas", "dislike", "negative-action"),
        feedbackButton("🚫 Pas intéressé", "not_interested", "ghost"),
        rating));
    }));
  };
  input.addEventListener("input", () => { clearTimeout(input._t); input._t = setTimeout(load, 250); });
  view.replaceChildren(input, el("br"), grid); load();
}

async function showDiscover() {
  const access = await guard(() => Api.catalogSources());
  if (!access) return;
  const canImport = !!access.can_import;
  const providers = [
    { id: "jikan", label: "Jikan · MyAnimeList" },
    { id: "anilist", label: "AniList" },
    { id: "canelacho", label: "Canelacho · recherche par anime" }
  ];
  const provider = el("select", {}, ...providers.map(p => el("option", { value: p.id }, p.label)));
  const query = el("input", { type: "search", placeholder: "Nom d'un personnage ou d'un anime…", autocomplete: "off" });
  const searchButton = el("button", { type: "button", onclick: runSearch }, "🔎 Rechercher");
  const status = el("p", { class: "muted" }, "Recherche dans les catalogues externes, sans importer automatiquement.");
  const results = el("div", { class: "grid" });
  const form = el("form", { class: "discover-form", onsubmit: e => { e.preventDefault(); runSearch(); } },
    el("label", {}, "Source"), provider, el("label", {}, "Recherche"), query, searchButton);
  let lastQuery = "";

  async function runSearch() {
    const q = query.value.trim();
    if (!q) { toast("Saisis un nom avant de rechercher."); query.focus(); return; }
    lastQuery = q;
    searchButton.disabled = true;
    status.textContent = "Recherche en cours…";
    results.replaceChildren();
    try {
      const data = await Api.searchExternal(provider.value, q, 20);
      status.textContent = data.items.length
        ? `${data.items.length} résultat(s) · ${data.source} · vérifie les informations avant import.`
        : "Aucun résultat. Essaie une autre orthographe ou une autre source.";
      results.replaceChildren(...data.items.map(item => {
        const traits = item.traits?.length
          ? el("div", { class: "trait-list" }, ...item.traits.slice(0, 8).map(t =>
              el("span", { class: "trait-chip" }, `${t.category} · ${t.value.replace(/_/g, " ")}`)))
          : el("p", { class: "muted" }, "Aucun trait automatique détecté dans la description.");
        const importButton = el("button", { disabled: !canImport, title: canImport ? "Importer ce personnage" : "Import réservé à l'administrateur du catalogue", onclick: async () => {
          importButton.disabled = true;
          importButton.textContent = "Importation…";
          try {
            const saved = await Api.importExternal(item.source, item.external_id, lastQuery);
            const check = await Api.verifyCatalogImport(saved.id);
            const valid = check.traits_saved >= 0 && check.embedding_saved;
            toast(valid ? `✓ ${check.name} enregistré · ${check.traits_saved} traits · embedding OK`
                        : "Personnage enregistré, mais vérification de l'embedding incomplète.");
            importButton.textContent = "✓ Importé";
            importButton.disabled = true;
            const note = el("p", { class: valid ? "success-text" : "muted" },
              valid ? "Enregistré dans le catalogue et prêt pour les recommandations." :
                "Enregistré, vérification à compléter.");
            importButton.parentElement.append(note);
          } catch (error) {
            toast("Import impossible : " + error.message);
            importButton.disabled = false;
            importButton.textContent = "＋ Importer dans mon catalogue";
          }
        } }, canImport ? "＋ Importer dans mon catalogue" : "Import administrateur");
        return el("article", { class: "card external-card" },
          item.image_url && /^https?:\/\//.test(item.image_url)
            ? el("img", { src: item.image_url, alt: "", loading: "lazy", referrerpolicy: "no-referrer" })
            : el("div", { class: "noimg" }, "✦"),
          el("div", { class: "body" },
            el("div", { class: "meta" }, el("span", { class: "badge" }, item.source),
              el("small", {}, `ID externe : ${item.external_id}`)),
            el("h3", {}, item.name),
            el("p", {}, (item.description || "Aucune description fournie.").slice(0, 320)),
            el("strong", {}, `${item.trait_count} caractéristique(s) détectée(s)`),
            traits,
            el("div", { class: "actions" }, importButton)));
      }));
    } catch (error) {
      status.textContent = "La recherche a échoué.";
      toast("Recherche : " + error.message);
    } finally {
      searchButton.disabled = false;
    }
  }

  view.replaceChildren(el("h2", {}, "Découvrir des personnages"),
    el("p", {}, "Explore Jikan, AniList et Canelacho. Les résultats restent externes tant que tu ne les importes pas."),
    form, status,
    !canImport ? el("p", { class: "muted" }, "La recherche est disponible. Pour importer, ton UUID Supabase doit être ajouté à ADMIN_USER_IDS dans les variables Vercel.") : null,
    results);
}

async function showFavorites() {
  const list = await guard(() => Api.favorites()); if (!list) return;
  view.replaceChildren(list.length ? el("div", { class: "grid" }, list.map(c => characterCard(c, el("div", { class: "actions" },
    el("button", { class: "ghost", onclick: async () => { await guard(() => Api.removeFavorite(c.id)); showFavorites(); } }, "Retirer")))))
    : el("p", {}, "Aucun favori pour l'instant."));
}

async function showProfile() {
  const p = await guard(() => Api.profile()); if (!p) return;
  const row = t => el("li", {}, `${t.trait.split(":")[1].replace(/_/g, " ")} (${t.trait.split(":")[0]}) · poids ${t.weight.toFixed(2)} · confiance ${Math.round(t.confidence * 100)} %`);
  view.replaceChildren(
    el("h2", {}, "Ton profil"), el("p", {}, `${p.n_signals} signaux · ${p.favorites} favoris · ${p.ratings} notes`),
    el("div", { class: "bar" }, el("i", { style: `width:${Math.round(p.maturity * 100)}%` })),
    el("h3", {}, "Traits appréciés"), el("ul", {}, p.top_traits.map(row)),
    el("h3", {}, "Traits évités"), el("ul", {}, p.avoided_traits.map(row)),
    el("h3", {}, "Groupes de goûts"), el("ul", {}, p.taste_groups.map(g => el("li", {}, g.join(", ")))));
}

const pages = { reco: () => showReco(false), catalog: showCatalog, discover: showDiscover, favorites: showFavorites, profile: showProfile };
function go(name) { current = name; tabs.forEach(b => b.classList.toggle("active", b.dataset.page === name)); pages[name](); }
tabs.forEach(b => b.addEventListener("click", () => go(b.dataset.page)));

function showWelcome(message = "Connecte-toi avec Discord pour retrouver tes favoris et obtenir tes recommandations.") {
  view.replaceChildren(el("section", { class: "welcome" },
    el("h2", {}, "Bienvenue sur Waifu Recommendation Engine"),
    el("p", {}, message),
    el("p", {}, "Ton profil et tes interactions seront sauvegardés sur ton compte Supabase.")));
}
async function refreshAuth(user, error) {
  if (error) {
    authStatus.textContent = "Configuration à vérifier";
    authButton.textContent = "Connexion indisponible";
    authButton.disabled = true;
    showWelcome(error.message);
    return;
  }
  authButton.disabled = false;
  if (user) {
    authStatus.textContent = user.user_metadata?.full_name || user.user_metadata?.name || user.email || "Connecté";
    authButton.textContent = "Déconnexion";
    go(current);
  } else {
    authStatus.textContent = "Non connecté";
    authButton.textContent = "Connexion Discord";
    showWelcome();
  }
}
authButton.addEventListener("click", async () => {
  authButton.disabled = true;
  try {
    const user = await Auth.getUser();
    if (user) await Auth.signOut(); else await Auth.signIn();
  } catch (error) {
    toast("Connexion : " + error.message);
    authButton.disabled = false;
  }
});
Auth.onChange((user, error) => refreshAuth(user, error));
