# YouTube Sponsor Finder

Application Python modulaire (français) pour explorer YouTube et analyser les sponsors dans des contenus vidéo, playlists et chaînes.

![Accueil de l'application Streamlit](docs/images/accueil.png)

## Aperçu

Exemple d'analyse des 20 dernières vidéos d'une chaîne :

**Filtres et tableau des résultats**

![Filtres et tableau des résultats](docs/images/resultats.png)

**Tableau de bord et comparaison multi-chaînes**

![Tableau de bord](docs/images/tableau-de-bord.png)

**Graphiques des sponsors**

![Graphiques des sponsors](docs/images/graphiques.png)

## Fonctionnalités

- Reconnaissance automatique des URL YouTube dans `utils/url_parser.py`.
- Collecte des métadonnées via YouTube Data API v3 dans `services/youtube_api.py`.
- Détection heuristique de sponsor (phrases, domaines, codes promo, marques connues) dans `services/sponsor_detector.py`.
- Intégration SponsorBlock dans `services/sponsorblock_api.py`.
- Calcul d'indicateurs d'engagement (likes/vues, commentaires/vues, engagement global) dans `analytics/engagement.py`.
- Comparaison multi-chaines dans `analytics/channel_compare.py`.
- Historique SQLite des recherches dans `persistence/history_store.py`.
- Graphiques Matplotlib complementaires dans `visualization/matplotlib_charts.py`.
- Interface Streamlit complète dans `app.py`, organisée en onglets :
  - **Sponsors** : analyse d'une vidéo, playlist ou chaîne (filtres par contenu, top des plus gros sponsors, statistiques, graphiques Plotly/Matplotlib, export CSV/Excel/JSON),
  - **Découverte sponsors** : échantillonne des vidéos YouTube (thème, langue, région, période) et classe les sponsors par taux de participation (part des vidéos et des chaînes où ils apparaissent),
  - **Recherche avancée** : filtres API natifs + filtres locaux (vues, durée, mot-clé), pagination « Charger plus »,
  - **Vidéo / Chaîne** : détails et statistiques d'une vidéo ou d'une chaîne,
  - **Commentaires** : commentaires + réponses, filtres auteur/date/mot-clé, tri par likes, pagination,
  - **Analyse chaîne** : vidéos populaires, dernières publications, mots-clés dominants.

  Les onglets autres que Sponsors sont définis dans `web_tabs.py` et `discovery_tab.py`.
- Interface Tkinter enrichie dans `gui.py` :
  - tableaux `ttk.Treeview` triables avec barres de défilement,
  - menu contextuel clic droit (copie ID/URL, ouverture navigateur),
  - double-clic pour consulter une vidéo,
  - réutilisation automatique des IDs sélectionnés entre onglets,
  - requêtes API en arrière-plan (thread pool, interface non bloquante),
  - export CSV / Excel / JSON des jeux de résultats.

## Installation (Windows)

```powershell
Set-Location C:\dev\youtube-explorer
python -m venv .venv
& .\.venv\Scripts\python.exe -m pip install --upgrade pip
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Configuration

Le fichier `.env` doit contenir :

```env
YOUTUBE_API_KEY=
```

La clé est lue par `config.py` via `python-dotenv`. La clé n'est jamais affichée dans les messages.

## Lancement

### Application Streamlit (recommandée)

```powershell
Set-Location C:\dev\youtube-explorer
& .\.venv\Scripts\python.exe -m streamlit run app.py
```

### Interface Tkinter (onglets)

```powershell
Set-Location C:\dev\youtube-explorer
& .\.venv\Scripts\python.exe main.py
```

Onglets principaux disponibles :

- **Recherche avancée** : filtres API natifs + filtres locaux (vues/durée/mot-clé).
- **Vidéo / Chaîne** : détails vidéo, statistiques vidéo, détails chaîne.
- **Commentaires** : commentaires + réponses, pagination, filtres auteur/date/mot-clé, tri likes.
- **Analyse chaîne** : vidéos populaires, dernières publications, mots-clés dominants, statistiques.
- **Sponsors** : détection d'indices commerciaux avec texte justificatif et statut confirmé/potentiel.

### Interface CLI historique

```powershell
Set-Location C:\dev\youtube-explorer
& .\.venv\Scripts\python.exe main.py --cli
& .\.venv\Scripts\python.exe main.py --test-connection
```

## Formats URL supportés

- `https://www.youtube.com/watch?v=VIDEO_ID`
- `https://youtu.be/VIDEO_ID`
- `https://www.youtube.com/shorts/VIDEO_ID`
- `https://www.youtube.com/live/VIDEO_ID`
- `https://www.youtube.com/playlist?list=PLAYLIST_ID`
- `https://www.youtube.com/@NomChaine`
- `https://www.youtube.com/@NomChaine/videos`
- `https://www.youtube.com/channel/CHANNEL_ID`

Quand une URL contient à la fois `v` et `list`, l'application propose le choix vidéo ou playlist.

## Données récupérées

Pour chaque vidéo :

- `video_id`, `title`, `description`, `url`
- `channel_title`, `published_at`
- `view_count`, `like_count`, `comment_count`
- `duration` (ISO) et conversion secondes
- `tags`
- `product_placement_declared` (si disponible)
- `thumbnail_default`, `thumbnail_medium`, `thumbnail_high`

## Separation des sources de donnees

Chaque resultat distingue explicitement :

- `youtube_data` : donnees factuelles issues de YouTube Data API v3.
- `calculated_indicators` : mesures derivees calculees localement (ex. engagement).
- `detected_text_signals` : signaux de sponsor detectes par analyse heuristique du texte.

## Détection sponsor

La détection repose sur :

- expressions explicites (FR/EN),
- marques connues (`data/sponsors.json`),
- liens et domaines,
- liens d'affiliation (ex. `ref`, `aff`, `tag`, `utm_*`),
- codes promo,
- indice de confiance (0 à 100).

Le verdict distingue mention possible et partenariat probable. Une détection faible/moyenne n'est jamais présentée comme une confirmation.

## SponsorBlock

Endpoint utilisé : `https://sponsor.ajay.app/api/skipSegments`

Sorties principales :

- segments `start/end/duration`,
- nombre de segments,
- durée totale sponsorisée.

L'absence de segment SponsorBlock n'est pas une preuve d'absence de sponsor.

## Dashboard et filtres

`app.py` inclut :

- limite de vidéos à analyser,
- progression,
- filtres sponsor/chaîne/date/vues/confiance,
- métriques globales,
- graphiques (fréquence, temporalité, sponsors par chaîne, vues par sponsor),
- export CSV, Excel et JSON.

## Historique local

Les analyses Streamlit sont enregistrees localement dans `data/history.db` (SQLite) :

- date et source de recherche,
- nombre de videos analysees,
- videos sponsor potentiel,
- vues totales,
- engagement moyen,
- estimation de quota YouTube.

## Architecture

```text
youtube-explorer/
├── app.py
├── discovery_tab.py
├── web_tabs.py
├── main.py
├── gui.py
├── config.py
├── requirements.txt
├── README.md
├── data/
│   └── sponsors.json
├── exports/
├── services/
│   ├── __init__.py
│   ├── youtube_service.py
│   ├── youtube_api.py
│   ├── sponsor_detector.py
│   └── sponsorblock_api.py
├── utils/
│   ├── __init__.py
│   ├── url_parser.py
│   ├── duration_parser.py
│   └── export_manager.py
└── tests/
    ├── test_youtube_service.py
    ├── test_url_parser.py
    ├── test_youtube_api.py
    ├── test_sponsor_detector.py
    ├── test_sponsorblock_api.py
    └── test_export_manager.py
```

## Tests

```powershell
Set-Location C:\dev\youtube-explorer
& .\.venv\Scripts\python.exe -m pytest -q
```

Les tests mockent les API externes afin d'éviter la consommation de quota YouTube.

## Conformité YouTube Data API v3

- Les appels sensibles sont limités par cache court côté client pour éviter les requêtes inutiles.
- Les erreurs HTTP/quota sont traduites en messages utilisateur non sensibles (clé API jamais affichée).
- Les statistiques calculées localement sont explicitement distinguées des données natives API.
- Respecter les [YouTube API Services Terms of Service](https://developers.google.com/youtube/terms/api-services-terms-of-service), en particulier les règles sur les statistiques dérivées, l'agrégation et la conservation des données.
