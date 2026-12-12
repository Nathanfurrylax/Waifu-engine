# Waifu Recommendation Engine

Moteur hybride de recommandation de personnages : il apprend **pourquoi** tu aimes certains personnages
(traits, notes, favoris, refus) et propose des suggestions pertinentes, variées et explicables.
Une seule API sert le site web et le bot Discord.

## Démarrage rapide (sans base, sans réseau)
```bash
python demo.py                                   # démo du moteur dans le terminal
python -m unittest discover -s tests -t .        # 48 tests (ou : pytest)
```

## Lancer l'API
```bash
pip install -r requirements.txt
cp .env.example .env
uvicorn backend.main:app --reload                # http://localhost:8000/docs
python -m http.server 8080 -d frontend           # http://localhost:8080 (saisis un pseudo : mode dev)
```
Sans `SUPABASE_URL`, l'API tourne en mémoire avec 30 personnages fictifs (données perdues au redémarrage).

## Passer sur Supabase
1. Crée un projet, active l'extension `vector`, exécute `database/schema.sql` (ou `database/migrations/0001_init.sql`).
2. Renseigne `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`, et `SUPABASE_JWT_SECRET` (ou `SUPABASE_JWKS_URL`), puis `AUTH_MODE=supabase`.
3. `python -m database.seed` pour le catalogue de démonstration, ou `python -m database.seed --anilist "kuudere"` pour importer depuis AniList.
4. Dans le frontend, mets `AUTH: "token"` dans `frontend/config.js` (colle un JWT Supabase ; intègre supabase-js pour un vrai login).

## Bot Discord
Renseigne `DISCORD_TOKEN`, `API_URL`, `BOT_API_KEY` (même valeur que côté API), puis `python -m discord_bot.bot`.
Commandes : `/reco`, `/favori`, `/note`, `/profil`. Chaque compte Discord est relié à un utilisateur Supabase (table `discord_links`).

## Comment ça marche
- **Journal d'événements** : favoris, notes, J'aime/Neutre/Je n'aime pas, « pas intéressé ». L'état courant est rejoué depuis le journal ; un changement d'avis n'est jamais compté deux fois.
- **Profil** : poids par trait (0–3, 1 = neutre) + confiance, recalculés depuis zéro à chaque interaction.
- **Score** `S = 0.35·C + 0.20·E + 0.30·P + 0.15·D` : C traits, E embeddings, P profil appris, D découverte. Un composant inconnu est retiré et les autres sont renormalisés : *inconnu ≠ différent*.
- **Compatibilité ≠ confiance** : les deux sont renvoyées.
- **Seuil dynamique** : ~55 % (profil débutant) → ~82 % (avancé), relevé si les candidats abondent, abaissé s'ils manquent (plancher 40).
- **Exploration** : sélection de 20 = 8 directes / 7 découvertes voisines / 5 exploration libre, ajustée selon tes réactions, avec diversification **MMR** et anti-doublons.
- **Ranking supervisé** (LightGBM ou scikit-learn) : entraîné seulement avec ≥ 50 retours, adopté seulement s'il bat le score pondéré sur une validation chronologique.

## APIs externes
- **Jikan** : recherche et import de personnages MyAnimeList (lecture seule, 3 req/s et 60 req/min ; le client applique une temporisation).
- **AniList** : recherche GraphQL et import de personnages, sans clé pour les requêtes publiques.
- **Canelacho** : recherche et import par anime via son API REST publique (GET uniquement).
- **Waifu.best** : récupération d'images depuis l'endpoint public documenté ; aucun filtre de contenu adulte n'est envoyé.
- **NekosAPI** : recherche d'images avec le paramètre `rating=safe` imposé par le backend.
- **MyWaifuList** : client préparé, mais activation reportée : la documentation exige une clé développeur payante et les endpoints de catalogue sûrs doivent être validés avant exposition.

Endpoints ajoutés :
- `GET /catalog/sources` : état des fournisseurs.
- `POST /catalog/import/{provider}?q=...` : import administrateur depuis `jikan`, `anilist` ou `canelacho`.
- `GET /catalog/images/nekosapi?tags=...&limit=...` : images SFW uniquement.
- `GET /catalog/images/waifu_best?tags=...` : images depuis l'endpoint public documenté.

Les APIs externes sont interrogées côté serveur. Les personnages importés sont normalisés puis enregistrés dans le catalogue local et reçoivent un embedding. Le moteur de recommandation continue de lire Supabase/le repository local ; il ne dépend pas directement de la disponibilité des APIs externes.


### Découverte et import individuel du catalogue

L'onglet **Découvrir** du frontend permet de rechercher un personnage sans l'ajouter automatiquement :
- `GET /catalog/search/{provider}?q=...` renvoie un aperçu normalisé (description, image, identifiant externe et traits détectés).
- `POST /catalog/import/{provider}/{external_id}?q=...` importe uniquement le résultat choisi. Cette opération reste réservée aux administrateurs (`ADMIN_USER_IDS`).
- `GET /catalog/verify/{character_id}` confirme la présence du personnage, le nombre de traits et l'existence de l'embedding dans le stockage utilisé.
- Après import, le cache des recommandations est invalidé si la taille du catalogue a changé : le nouveau personnage peut donc entrer dans la prochaine sélection.

Pour autoriser ton compte Supabase à importer, ajoute son UUID utilisateur à la variable Vercel `ADMIN_USER_IDS` (sans clé secrète côté navigateur), puis redéploie. Ne partage jamais la clé `SUPABASE_SERVICE_KEY` dans le frontend.

## API
`GET /characters`, `GET /characters/{id}`, `POST /characters` (admin), `GET|POST|DELETE /favorites[/{id}]`,
`POST|PUT /ratings/{id}`, `POST /feedback/{id}`, `GET /recommendations`, `POST /recommendations/refresh`,
`GET /recommendations/{id}/explanation`, `GET /recommendations/history`, `GET /preferences/profile`, `PUT /preferences/weights`.

## Sécurité
JWT Supabase vérifié (signature, expiration, audience), RLS sur toutes les tables, clé de service côté serveur uniquement,
entrées validées (Pydantic), clé bot comparée à temps constant, démarrage refusé en production avec `AUTH_MODE=dev` ou CORS `*`.
Il n'y a pas encore de limitation de débit : à ajouter (reverse proxy ou middleware) avant une mise en ligne publique.

## Limites connues
- Les connecteurs externes nécessitent des tests d'intégration réseau réels ; les imports Supabase, l'API FastAPI, le bot Discord et le frontend n'ont pas été exécutés de bout en bout (pas de réseau ni de Supabase dans l'environnement de développement) : teste-les sur un projet de test. Le moteur et le service métier sont couverts par les tests.
- L'embedding par défaut (`hashing`) est lexical ; pour de vrais embeddings sémantiques : `EMBEDDER=paraphrase-multilingual-MiniLM-L12-v2`.
- Avec un petit catalogue, le seuil descend à son plancher et la sélection peut être inférieure à la limite demandée.
- La qualité dépend de celle des traits : les traits extraits automatiquement (AniList) sont approximatifs.




Vercel deployment test
