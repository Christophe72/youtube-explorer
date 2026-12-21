# Audit technique — YouTube Explorer (préparation YouTube Analytics)

## 1) Structure du projet

### Arborescence actuelle

```text
youtube-explorer
├── .idea
├── .pytest_cache
├── .venv
├── __pycache__
├── analytics
│   ├── __pycache__
│   ├── __init__.py
│   ├── channel_compare.py
│   └── engagement.py
├── data
│   └── sponsors.json
├── exports
│   └── .gitkeep
├── persistence
│   ├── __pycache__
│   ├── __init__.py
│   └── history_store.py
├── services
│   ├── __pycache__
│   ├── __init__.py
│   ├── input_resolver.py
│   ├── sponsor_detector.py
│   ├── sponsorblock_api.py
│   ├── youtube_api.py
│   └── youtube_service.py
├── tests
│   ├── __pycache__
│   ├── __init__.py
│   ├── test_channel_compare.py
│   ├── test_engagement.py
│   ├── test_export_manager.py
│   ├── test_history_store.py
│   ├── test_input_resolver.py
│   ├── test_matplotlib_charts.py
│   ├── test_sponsor_detector.py
│   ├── test_sponsorblock_api.py
│   ├── test_url_parser.py
│   ├── test_youtube_api.py
│   └── test_youtube_service.py
├── utils
│   ├── __pycache__
│   ├── __init__.py
│   ├── duration_parser.py
│   ├── export_manager.py
│   └── url_parser.py
├── visualization
│   ├── __pycache__
│   ├── __init__.py
│   └── matplotlib_charts.py
├── .env
├── .env.example
├── .gitignore
├── app.py
├── config.py
├── gui.py
├── main.py
├── README.md
└── requirements.txt
```

### Fichier principal

- **Entrée principale globale** : `main.py` (mode GUI Tkinter par défaut, CLI possible avec `--cli`).
- **Entrée Streamlit dédiée** : `app.py` (lancée via `streamlit run app.py`).

### Version Python et bibliothèques

- **Python détecté** : `3.12.10` (`python --version` et `.venv/pyvenv.cfg`).
- **Dépendances déclarées (`requirements.txt`)** :
  - `requests`
  - `python-dotenv`
  - `pytest`
  - `pandas`
  - `openpyxl`
  - `streamlit`
  - `plotly`
  - `matplotlib`
  - + `tkinter` (bibliothèque standard, non pip).

### Bibliothèque graphique utilisée

- **Tkinter / ttk** (`gui.py`) pour l’interface desktop.
- **Streamlit** (`app.py`) pour l’interface web.
- Visualisation : **Plotly** + **Matplotlib**.

---

## 2) Analyse du code

## Inventaire des classes

| Classe | Fichier | Responsabilité | Attributs principaux | Méthodes principales | Dépendances | Problèmes de conception identifiés |
|---|---|---|---|---|---|---|
| `ResultTable` | `gui.py` | Composant tableau triable/reutilisable (Treeview + menu contextuel) | `columns`, `column_ids`, `numeric_columns`, `tree`, `menu`, `_rows_by_item`, `_sort_state` | `set_rows`, `append_rows`, `selected_rows`, `sort_by`, `copy_*`, `open_*` | `tkinter`, `ttk`, `webbrowser` | Mélange UI + logique de formatage/clipboard/navigation dans un seul widget |
| `YouTubeExplorerGUI` | `gui.py` | Orchestration de toute l’UI Tkinter | très nombreux états UI (`StringVar`, `datasets`, tokens, sélections, executor, etc.) | construction des onglets, actions recherche/détails/commentaires/sponsors/export | `YouTubeService`, `SponsorDetector`, `export_manager`, `tkinter` | **Classe monolithique** (>1000 lignes), forte responsabilité multiple, couplage direct service/UI |
| `HistoryStore` | `persistence/history_store.py` | Persistance SQLite de l’historique des recherches | `db_path` | `_connect`, `_init_db`, `add_entry`, `list_recent` | `sqlite3`, `datetime`, `Path` | Pas d’abstraction repository/interface; exceptions SQL non typées côté appelant |
| `ResolvedResource` (dataclass) | `services/input_resolver.py` | Structure normalisée d’entrée YouTube | `resource_type`, `video_id`, `playlist_id`, `channel_identifier` | (dataclass) | `dataclasses`, `url_parser` | Typage `resource_type` en `str` (pas de Literal), donc moins strict |
| `SponsorBlockError` | `services/sponsorblock_api.py` | Exception métier SponsorBlock | — | — | — | RAS |
| `SponsorBlockAPI` | `services/sponsorblock_api.py` | Client HTTP SponsorBlock | `_session`, `_timeout`, `BASE_URL` | `close`, `get_sponsor_segments` | `requests` | Pas de retry/backoff; dépendance réseau synchrone |
| `SponsorDetector` | `services/sponsor_detector.py` | Détection heuristique de sponsoring | `sponsors_file`, `known_brands` | `_load_known_brands`, `_extract_domains`, `_normalize_text`, `analyze_description` | `json`, `re`, `urlparse`, fichier `data/sponsors.json` | Règles heuristiques codées en dur; pas de configuration externe des poids |
| `YouTubeAPIError` | `services/youtube_api.py` | Exception métier client YouTubeAPI | — | — | — | RAS |
| `YouTubeAPI` | `services/youtube_api.py` | Client YouTube API orienté analyse sponsors (normalisation + cache + retry) | `_api_key`, `_session`, `_timeout`, `_cache_ttl`, `_max_retries`, `_retry_backoff`, `_cache`, `quota_estimate` | `_request`, `get_video_details`, `get_playlist_videos`, `get_channel_*`, `get_multiple_video_details`, `_normalize_video` | `requests`, `time`, `copy` | Duplication fonctionnelle avec `YouTubeService`; normalisation partielle (miniatures absentes) |
| `YouTubeError` | `services/youtube_service.py` | Exception métier service YouTube | — | — | — | RAS |
| `YouTubeService` | `services/youtube_service.py` | Service YouTube complet pour GUI/CLI (recherche, commentaires, analyse chaîne) | `_api_key`, `_session`, `_cache`, `last_status_code`, `BASE_URL` | `_request`, `search_videos*`, `get_video_*`, `get_channel_*`, `get_playlist_*`, `analyze_channel` | `requests`, `input_resolver`, `datetime`, `re`, `Counter` | **Très large surface** (responsabilités multiples), complexité élevée |
| `ParsedYouTubeURL` (dataclass) | `utils/url_parser.py` | Résultat structuré d’analyse d’URL YouTube | `raw_url`, `resource_type`, `video_id`, `playlist_id`, `channel_identifier`, `candidates` | (dataclass) | `dataclasses`, `urllib.parse` | RAS |
| `URLParseError` | `utils/url_parser.py` | Exception parsing URL | — | — | — | RAS |

### Fonctions hors classes (inventaire)

- `app.py` : `_build_clients`, `_extract_video_list`, `_to_dataframe`, `_download_excel_bytes`, `_download_json_bytes`, `_flatten_sponsors`, `_as_list`, `main`
- `main.py` : `safe_text`, `show_video`, `main`
- `config.py` : `get_api_key`
- `analytics/engagement.py` : `_to_int`, `compute_engagement_metrics`
- `analytics/channel_compare.py` : `build_channel_comparison`
- `services/input_resolver.py` : `_required`, `_is_url`, `parse_input_resource`, `resolve_video_id`, `resolve_playlist_id`, `resolve_channel_identifier`
- `utils/url_parser.py` : `_normalize_netloc`, `_strip_slashes`, `parse_youtube_url`, `parse_video_ids_input`
- `utils/duration_parser.py` : `iso8601_to_seconds`
- `utils/export_manager.py` : `_normalize_records`, `export_to_csv`, `export_to_excel`, `export_to_json`
- `visualization/matplotlib_charts.py` : `build_monthly_sponsored_figure`, `build_channel_engagement_figure`
- `gui.py` : `safe_text`, `_short_text`, `run_gui`

### Problèmes transverses de conception

1. **Double implémentation API YouTube** (`YouTubeService` et `YouTubeAPI`) : duplication de responsabilités et divergences potentielles.
2. **Couplage UI / logique métier** :
   - `app.py` et `gui.py` pilotent directement appels API, transformation, scoring, export.
3. **Monolithes** :
   - `gui.py` et `YouTubeService` concentrent trop de responsabilités.
4. **Incohérence contractuelle détectée** :
   - `app.py` utilise `detection["liens_affiliation"]` et `detection["affiliation_detectee"]`,
   - mais `SponsorDetector.analyze_description()` ne renvoie pas ces clés (risque d’exception à l’exécution Streamlit).
5. **Exceptions larges** :
   - `except Exception` dans `app.py` (historique) et traitement générique dans GUI : robustesse UI ok, mais diagnostic réduit.

---

## 3) Analyse de l’API YouTube

### Endpoints utilisés

#### YouTube Data API v3 (`https://www.googleapis.com/youtube/v3`)

- `search`
- `videos`
- `channels`
- `playlistItems`
- `commentThreads`
- `videoCategories` (test connexion)

#### API externe complémentaire

- SponsorBlock : `https://sponsor.ajay.app/api/skipSegments`

### Paramètres de requêtes observés

- **`search`** : `part`, `type=video`, `q`, `maxResults`, `pageToken`, filtres (`publishedAfter`, `publishedBefore`, `relevanceLanguage`, `regionCode`, `videoCategoryId`, `order`, `channelId`).
- **`videos`** : `part` (`snippet`, `statistics`, `contentDetails`, `paidProductPlacementDetails` selon client), `id`, `maxResults`.
- **`channels`** : `part`, `id` ou `forHandle`.
- **`playlistItems`** : `part`, `playlistId`, `maxResults`, `pageToken`.
- **`commentThreads`** : `part`, `videoId`, `maxResults`, `textFormat`, `order`, `pageToken`.
- **`videoCategories`** : `part`, `regionCode`, `fields`.
- **SponsorBlock** : `videoID`, `categories=["sponsor"]`.

### Données récupérées

- Métadonnées vidéo : titre, description, chaîne, date, tags, URL, durée ISO.
- Statistiques vidéo : vues, likes, commentaires.
- Données chaîne : snippet/statistiques/contentDetails.
- Commentaires : top-level + réponses (avec likes/auteur/dates).
- Playlist/chaîne : itération des IDs vidéos.
- SponsorBlock : segments sponsorisés (début/fin/durée).
- Données dérivées locales : taux d’engagement, score confiance sponsor, verdict.

### Gestion de la clé API

- Chargement via `python-dotenv` dans `config.get_api_key()` depuis `.env`.
- Clé transmise aux appels HTTP via en-tête `X-Goog-Api-Key` (pas dans l’URL).
- Messages d’erreur nettoyés pour éviter exposition de la clé.
- **La valeur de clé n’est pas affichée dans ce rapport**.

### Gestion des erreurs HTTP

- Mapping explicite dans `YouTubeService` et `YouTubeAPI` :
  - quota/rate limit (403/429),
  - clé invalide (400/401/403 selon reason),
  - accès refusé,
  - JSON illisible / format inattendu,
  - erreurs réseau/timeouts.
- SponsorBlock : traitement dédié (404 vide, 429/5xx en erreurs métier).

### Pagination

- Gérée via `nextPageToken` / `pageToken` pour :
  - recherche vidéo,
  - commentaires,
  - playlistItems,
  - collecte vidéos de chaîne (playlist uploads).

### Consommation estimée du quota

- `YouTubeAPI.quota_estimate` incrémente **+1 par requête réussie**.
- Cette estimation est **approximative et sous-estimée** pour certains endpoints (ex: `search` coûte typiquement plus qu’1 unité).
- `YouTubeService` ne maintient pas de compteur quota dédié.

### Problèmes de sécurité potentiels

1. Présence d’un fichier `.env` à la racine : risque de fuite si mal géré hors `.gitignore`/pipeline.
2. Ouverture d’URLs externes depuis données API (menu contextuel GUI) sans validation supplémentaire.
3. Pas de limitation forte globale côté UI sur certains flux multi-appels (ex. enrichissement sponsor par détails vidéo), pouvant accélérer l’épuisement quota.
4. Captures d’exception larges réduisant la traçabilité fine des erreurs.

---

## 4) Analyse de l’interface graphique (état par fonctionnalité)

| Fonctionnalité | État | Observations |
|---|---|---|
| Connexion | **Opérationnelle** | Bouton “Tester la connexion” (Tkinter) + test connexion service; contrôles erreurs présents |
| Recherche | **Opérationnelle** | Recherche avancée + filtres natifs/locaux + pagination |
| Détails vidéo | **Opérationnelle** | Consultation ID/URL, affichage snippet/stats/durée/URL |
| Statistiques vidéo | **Opérationnelle** | Vues/likes/commentaires récupérés via service |
| Détails chaîne | **Opérationnelle** | Consultation par ID/@handle/URL |
| Commentaires | **Opérationnelle** | Top-level + réponses, filtres auteur/date/mot-clé, tri likes, pagination |
| Vidéos chaîne | **Opérationnelle (via Analyse chaîne)** | Onglet “Analyse chaîne” : vidéos populaires + dernières publications |

### Statut de complétude / testabilité

- **Non testé automatiquement côté UI** : `gui.py` et `app.py` ne sont pas couverts par tests d’intégration UI.
- **Incomplet côté cohérence Streamlit** : bug contractuel entre `app.py` et `SponsorDetector` (clés attendues absentes).
- **Absent** (dans l’état actuel) :
  - gestion de playlists “produit” complète (création/édition/suivi de playlists),
  - authentification utilisateur (application locale clé API seulement),
  - tableaux “data-grid” avancés dans Streamlit (tri multi-colonnes persistant, filtres structurés type BI).

---

## 5) Préparation des évolutions vers YouTube Analytics

| Évolution demandée | Faisabilité | Évaluation |
|---|---|---|
| Architecture orientée objet | **Élevée** | Déjà partiellement OO; nécessite découpage des classes monolithiques |
| Séparation interface / logique métier | **Élevée** | Faisable via couche `application/services/use_cases` dédiée |
| Base SQLite | **Déjà présente (partielle)** | `HistoryStore` existe; extension possible à analytics complets |
| Recherche de sponsors | **Déjà présente (heuristique)** | À fiabiliser et centraliser (pipeline, score explicable) |
| Détection des liens d’affiliation | **Partielle/incohérente** | Contrat incomplet entre détecteur et Streamlit |
| Gestion des playlists | **Partielle** | Lecture playlist OK; manque gestion fonctionnelle étendue |
| Tableaux de données triables | **Présente** | Tkinter: tri natif; Streamlit: tableau standard |
| Graphiques statistiques | **Présente** | Plotly + Matplotlib en place |
| Historique des recherches | **Présente (Streamlit)** | Persisté SQLite; absent dans parcours Tkinter |
| Export CSV/JSON/Excel | **Présent** | Disponible Streamlit et Tkinter |
| Mode sombre | **Partiel** | Streamlit: mode clair/sombre; Tkinter: absent |

---

## 6) Proposition d’architecture cible (orientation)

## Cible recommandée (modulaire)

1. **`domain/`**  
   Entités (`Video`, `Channel`, `Comment`, `SponsorSignal`), règles, objets valeur.
2. **`application/`**  
   Cas d’usage (`SearchVideos`, `AnalyzeSponsors`, `AnalyzeChannel`, `ExportData`, `GetHistory`).
3. **`infrastructure/`**  
   Clients externes (`YouTubeGateway`, `SponsorBlockGateway`), persistance SQLite (repositories), mapping DTO.
4. **`presentation/`**  
   Adaptateurs UI (`streamlit_app`, `tkinter_app`, éventuellement CLI), sans logique métier.
5. **`shared/`**  
   erreurs métier communes, config, logging, utilitaires.

## Décisions structurantes

- Unifier `YouTubeService` et `YouTubeAPI` derrière une seule abstraction API.
- Formaliser des modèles de sortie stables (éviter les dictionnaires ad hoc).
- Introduire un calcul quota robuste (par endpoint et coût réel).
- Déporter l’analyse sponsor dans un service dédié versionné/configurable.

---

## Recommandations priorisées

### Priorité P0 (bloquants / fiabilité)

1. Corriger l’incohérence `SponsorDetector` ↔ `app.py` (clés manquantes).
2. Unifier les deux clients YouTube (`YouTubeService` / `YouTubeAPI`) pour éviter dérives.
3. Introduire des tests d’intégration minimaux sur parcours Streamlit/Tkinter critiques.

### Priorité P1 (architecture)

1. Extraire la logique métier des UI (`app.py`, `gui.py`) vers des use cases.
2. Réduire la taille de `YouTubeExplorerGUI` et `YouTubeService` (découpage en composants spécialisés).
3. Standardiser les DTO (vidéo/chaîne/commentaire/sponsor).

### Priorité P2 (analytics produit)

1. Étendre SQLite pour stocker résultats analytiques historisés (pas seulement métriques globales).
2. Ajouter tableaux analytiques triables/paginables côté Streamlit (expérience BI).
3. Renforcer estimation quota et pilotage coût API.

### Priorité P3 (UX)

1. Harmoniser mode sombre sur Tkinter.
2. Ajouter gestion playlists orientée usage analytics (suivi, regroupements, comparaisons).

---

## Résultats des vérifications effectuées

- **Version Python vérifiée** : `Python 3.12.10`.
- **Suite de tests exécutée** : `pytest -q`.
- **Résultat** : `70 passed in 2.45s`.
- **Nature des tests présents** :
  - forte couverture services/utilitaires/persistance,
  - absence de tests UI automatisés (`gui.py`, `app.py`).

