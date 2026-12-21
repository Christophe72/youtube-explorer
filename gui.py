"""Interface graphique Tkinter pour YouTube Explorer."""

from __future__ import annotations

from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime
import re
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Any, Callable
from urllib.parse import urlparse
import webbrowser

from services.sponsor_detector import SponsorDetector
from services.youtube_service import YouTubeError, YouTubeService
from utils.export_manager import export_to_csv, export_to_excel, export_to_json


def safe_text(value: Any) -> str:
    """Retirer les caractères de contrôle issus des réponses distantes."""
    return re.sub(r"[\x00-\x1f\x7f-\x9f]", " ", str(value))


def _short_text(value: str, max_len: int = 160) -> str:
    text = safe_text(value)
    if len(text) <= max_len:
        return text
    return f"{text[: max_len - 1]}…"


class ResultTable(ttk.Frame):
    def __init__(
        self,
        master: tk.Misc,
        columns: list[dict[str, Any]],
        *,
        on_selection_changed: Callable[[list[dict[str, Any]]], None] | None = None,
        on_double_click: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        super().__init__(master)
        self.columns = columns
        self.column_ids = [str(column["id"]) for column in columns]
        self.numeric_columns = {str(column["id"]) for column in columns if bool(column.get("numeric"))}
        self.on_selection_changed = on_selection_changed
        self.on_double_click = on_double_click
        self._rows_by_item: dict[str, dict[str, Any]] = {}
        self._sort_state: dict[str, bool] = {}
        self._menu_row_id: str | None = None
        self._menu_column_id: str | None = None

        self.tree = ttk.Treeview(self, columns=self.column_ids, show="headings", selectmode="extended")
        for column in columns:
            column_id = str(column["id"])
            self.tree.heading(column_id, text=str(column.get("title", column_id)), command=lambda cid=column_id: self.sort_by(cid))
            self.tree.column(
                column_id,
                width=int(column.get("width", 140)),
                anchor=str(column.get("anchor", "w")),
                stretch=bool(column.get("stretch", True)),
            )

        y_scroll = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        x_scroll = ttk.Scrollbar(self, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=y_scroll.set, xscrollcommand=x_scroll.set)

        self.tree.grid(row=0, column=0, sticky="nsew")
        y_scroll.grid(row=0, column=1, sticky="ns")
        x_scroll.grid(row=1, column=0, sticky="ew")
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)

        self.menu = tk.Menu(self, tearoff=0)
        self.menu.add_command(label="Copier la cellule", command=self.copy_cell)
        self.menu.add_command(label="Copier l'identifiant vidéo", command=self.copy_video_id)
        self.menu.add_command(label="Copier l'URL vidéo", command=self.copy_video_url)
        self.menu.add_command(label="Copier l'URL chaîne", command=self.copy_channel_url)
        self.menu.add_separator()
        self.menu.add_command(label="Ouvrir la vidéo", command=self.open_video)
        self.menu.add_command(label="Ouvrir la chaîne", command=self.open_channel)

        self.tree.bind("<<TreeviewSelect>>", self._handle_selection_changed)
        self.tree.bind("<Double-1>", self._handle_double_click)
        self.tree.bind("<Button-3>", self._handle_right_click)

    def set_rows(self, rows: list[dict[str, Any]]) -> None:
        self.tree.delete(*self.tree.get_children())
        self._rows_by_item.clear()
        for row in rows:
            values = [safe_text(row.get(column_id, "")) for column_id in self.column_ids]
            item_id = self.tree.insert("", "end", values=values)
            self._rows_by_item[item_id] = row

    def append_rows(self, rows: list[dict[str, Any]]) -> None:
        for row in rows:
            values = [safe_text(row.get(column_id, "")) for column_id in self.column_ids]
            item_id = self.tree.insert("", "end", values=values)
            self._rows_by_item[item_id] = row

    def selected_rows(self) -> list[dict[str, Any]]:
        return [self._rows_by_item[item_id] for item_id in self.tree.selection() if item_id in self._rows_by_item]

    def _value_for_sort(self, row: dict[str, Any], column_id: str) -> Any:
        value = row.get(column_id)
        if column_id in self.numeric_columns:
            try:
                return float(value)
            except (TypeError, ValueError):
                return float("-inf")
        if isinstance(value, str):
            return value.lower()
        return value

    def sort_by(self, column_id: str) -> None:
        rows = [self._rows_by_item[item_id] for item_id in self.tree.get_children() if item_id in self._rows_by_item]
        ascending = not self._sort_state.get(column_id, False)
        rows.sort(key=lambda row: self._value_for_sort(row, column_id), reverse=not ascending)
        self._sort_state[column_id] = ascending
        self.set_rows(rows)

    def _handle_selection_changed(self, _event: tk.Event[tk.Misc]) -> None:
        if self.on_selection_changed is not None:
            self.on_selection_changed(self.selected_rows())

    def _handle_double_click(self, event: tk.Event[tk.Misc]) -> None:
        item_id = self.tree.identify_row(event.y)
        if not item_id or item_id not in self._rows_by_item:
            return
        row = self._rows_by_item[item_id]
        if self.on_double_click is not None:
            self.on_double_click(row)

    def _handle_right_click(self, event: tk.Event[tk.Misc]) -> None:
        self._menu_row_id = self.tree.identify_row(event.y)
        self._menu_column_id = self.tree.identify_column(event.x)
        if self._menu_row_id:
            self.tree.selection_set(self._menu_row_id)
        self.menu.tk_popup(event.x_root, event.y_root)

    def _menu_row(self) -> dict[str, Any] | None:
        if self._menu_row_id and self._menu_row_id in self._rows_by_item:
            return self._rows_by_item[self._menu_row_id]
        selection = self.selected_rows()
        return selection[0] if selection else None

    def _clipboard(self, value: str) -> None:
        self.clipboard_clear()
        self.clipboard_append(value)

    @staticmethod
    def _is_allowed_url(url: str) -> bool:
        parsed = urlparse(url.strip())
        return parsed.scheme.lower() in {"http", "https"} and bool(parsed.netloc.strip())

    @staticmethod
    def _open_allowed_url(url: str) -> None:
        if ResultTable._is_allowed_url(url):
            webbrowser.open_new_tab(url)
            return
        messagebox.showwarning("URL bloquée", "Seules les URLs HTTP/HTTPS valides sont autorisées.")

    def copy_cell(self) -> None:
        row = self._menu_row()
        if row is None:
            return
        if self._menu_column_id and self._menu_column_id.startswith("#"):
            index = int(self._menu_column_id[1:]) - 1
            if 0 <= index < len(self.column_ids):
                value = safe_text(row.get(self.column_ids[index], ""))
                if value:
                    self._clipboard(value)

    def copy_video_id(self) -> None:
        row = self._menu_row()
        if row is None:
            return
        video_id = safe_text(row.get("videoId", row.get("id", "")))
        if video_id:
            self._clipboard(video_id)

    def copy_video_url(self) -> None:
        row = self._menu_row()
        if row is None:
            return
        url = safe_text(row.get("videoUrl", row.get("url", "")))
        if not url:
            video_id = safe_text(row.get("videoId", row.get("id", "")))
            if video_id:
                url = f"https://www.youtube.com/watch?v={video_id}"
        if url:
            self._clipboard(url)

    def copy_channel_url(self) -> None:
        row = self._menu_row()
        if row is None:
            return
        channel_id = safe_text(row.get("channelId", ""))
        url = safe_text(row.get("channelUrl", ""))
        if not url and channel_id:
            url = f"https://www.youtube.com/channel/{channel_id}"
        if url:
            self._clipboard(url)

    def open_video(self) -> None:
        row = self._menu_row()
        if row is None:
            return
        url = safe_text(row.get("videoUrl", row.get("url", "")))
        if not url:
            video_id = safe_text(row.get("videoId", row.get("id", "")))
            if video_id:
                url = f"https://www.youtube.com/watch?v={video_id}"
        if url:
            self._open_allowed_url(url)

    def open_channel(self) -> None:
        row = self._menu_row()
        if row is None:
            return
        url = safe_text(row.get("channelUrl", ""))
        channel_id = safe_text(row.get("channelId", ""))
        if not url and channel_id:
            url = f"https://www.youtube.com/channel/{channel_id}"
        if url:
            self._open_allowed_url(url)


class YouTubeExplorerGUI:
    def __init__(self, service: YouTubeService | None) -> None:
        self.service = service
        self.detector = SponsorDetector()
        self.executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="youtube-explorer")
        self.root = tk.Tk()
        self.root.title("YouTube Explorer")
        self.root.geometry("1280x820")
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        self.search_next_page_token: str | None = None
        self.comments_next_page_token: str | None = None
        self.current_search_query = ""
        self.current_search_filters: dict[str, Any] = {}
        self.current_comments_video_id = ""
        self.current_dataset_name = "search"
        self.datasets: dict[str, list[dict[str, Any]]] = {"search": [], "comments": [], "channel": [], "sponsors": []}
        self.selected_video_ids: list[str] = []
        self.selected_channel_ids: list[str] = []

        self.search_query = tk.StringVar()
        self.search_page_size = tk.StringVar(value="20")
        self.search_keyword = tk.StringVar()
        self.search_published_after = tk.StringVar()
        self.search_published_before = tk.StringVar()
        self.search_relevance_language = tk.StringVar(value="fr")
        self.search_region_code = tk.StringVar(value="FR")
        self.search_min_views = tk.StringVar()
        self.search_max_views = tk.StringVar()
        self.search_min_duration = tk.StringVar()
        self.search_max_duration = tk.StringVar()
        self.search_category_id = tk.StringVar()
        self.search_order = tk.StringVar(value="relevance")
        self.search_filter_info = tk.StringVar(value="Filtres API : aucun | Filtres locaux : aucun")

        self.video_details_id = tk.StringVar()
        self.video_stats_id = tk.StringVar()
        self.channel_details_id = tk.StringVar()
        self.channel_analysis_id = tk.StringVar()
        self.comments_video_id = tk.StringVar()
        self.comments_page_size = tk.StringVar(value="50")
        self.comments_keyword = tk.StringVar()
        self.comments_author = tk.StringVar()
        self.comments_date_from = tk.StringVar()
        self.comments_date_to = tk.StringVar()
        self.comments_order = tk.StringVar(value="time")
        self.comments_sort_likes = tk.BooleanVar(value=False)
        self.sponsors_target = tk.StringVar()

        self._build_layout()

    def _build_layout(self) -> None:
        info_text = "API prête." if self.service is not None else "Clé API absente : configurez .env pour activer les actions."
        ttk.Label(self.root, text=info_text).pack(anchor="w", padx=12, pady=(12, 4))

        controls = ttk.Frame(self.root)
        controls.pack(fill="x", padx=12, pady=(0, 6))
        ttk.Button(controls, text="Tester la connexion", command=self.test_connection).pack(side="left")
        self.status_label = ttk.Label(controls, text="Prêt.")
        self.status_label.pack(side="left", padx=(12, 0))
        ttk.Button(controls, text="Effacer les résultats actifs", command=self.clear_active_table).pack(side="right")

        notebook = ttk.Notebook(self.root)
        notebook.pack(fill="both", expand=True, padx=12, pady=(0, 6))
        notebook.bind("<<NotebookTabChanged>>", self._on_tab_changed)

        self.search_tab = ttk.Frame(notebook, padding=8)
        self.video_tab = ttk.Frame(notebook, padding=8)
        self.comments_tab = ttk.Frame(notebook, padding=8)
        self.channel_tab = ttk.Frame(notebook, padding=8)
        self.sponsors_tab = ttk.Frame(notebook, padding=8)
        notebook.add(self.search_tab, text="Recherche avancée")
        notebook.add(self.video_tab, text="Vidéo / Chaîne")
        notebook.add(self.comments_tab, text="Commentaires")
        notebook.add(self.channel_tab, text="Analyse chaîne")
        notebook.add(self.sponsors_tab, text="Sponsors")

        self._build_search_tab()
        self._build_video_tab()
        self._build_comments_tab()
        self._build_channel_tab()
        self._build_sponsors_tab()

        export_frame = ttk.LabelFrame(self.root, text="Exportation")
        export_frame.pack(fill="x", padx=12, pady=(0, 12))
        ttk.Label(export_frame, text="Jeu de données :").pack(side="left", padx=(8, 6), pady=8)
        self.export_dataset = tk.StringVar(value="search")
        ttk.Combobox(
            export_frame,
            textvariable=self.export_dataset,
            state="readonly",
            width=14,
            values=("search", "comments", "channel", "sponsors"),
        ).pack(side="left", pady=8)
        ttk.Button(export_frame, text="Exporter CSV", command=lambda: self.export_dataset_file("csv")).pack(side="left", padx=8)
        ttk.Button(export_frame, text="Exporter Excel", command=lambda: self.export_dataset_file("xlsx")).pack(side="left", padx=8)
        ttk.Button(export_frame, text="Exporter JSON", command=lambda: self.export_dataset_file("json")).pack(side="left", padx=8)

    def _build_search_tab(self) -> None:
        form = ttk.LabelFrame(self.search_tab, text="Paramètres")
        form.pack(fill="x", pady=(0, 8))
        self._add_labeled_entry(form, "Mots-clés requête", self.search_query, 0, 0, width=30)
        self._add_labeled_entry(form, "Mot-clé local", self.search_keyword, 0, 2, width=20)
        self._add_labeled_entry(form, "Publié après (YYYY-MM-DD)", self.search_published_after, 1, 0, width=20)
        self._add_labeled_entry(form, "Publié avant (YYYY-MM-DD)", self.search_published_before, 1, 2, width=20)
        self._add_labeled_entry(form, "Langue", self.search_relevance_language, 2, 0, width=10)
        self._add_labeled_entry(form, "Région", self.search_region_code, 2, 2, width=10)
        self._add_labeled_entry(form, "Vues min", self.search_min_views, 3, 0, width=10)
        self._add_labeled_entry(form, "Vues max", self.search_max_views, 3, 2, width=10)
        self._add_labeled_entry(form, "Durée min (s)", self.search_min_duration, 4, 0, width=10)
        self._add_labeled_entry(form, "Durée max (s)", self.search_max_duration, 4, 2, width=10)
        self._add_labeled_entry(form, "Catégorie ID", self.search_category_id, 5, 0, width=10)

        ttk.Label(form, text="Ordre").grid(row=5, column=2, sticky="w", padx=(8, 6), pady=4)
        ttk.Combobox(
            form,
            textvariable=self.search_order,
            state="readonly",
            width=16,
            values=("relevance", "date", "viewCount", "rating", "title", "videoCount"),
        ).grid(row=5, column=3, sticky="w", pady=4)
        ttk.Label(form, text="Résultats/page").grid(row=6, column=0, sticky="w", padx=(8, 6), pady=4)
        ttk.Combobox(
            form,
            textvariable=self.search_page_size,
            state="readonly",
            width=8,
            values=("10", "20", "30", "50"),
        ).grid(row=6, column=1, sticky="w", pady=4)
        ttk.Button(form, text="Rechercher", command=self.search_videos).grid(row=6, column=2, padx=8, pady=4)
        self.search_load_button = ttk.Button(form, text="Charger plus", command=self.search_videos_more)
        self.search_load_button.grid(row=6, column=3, padx=8, pady=4, sticky="w")
        self.search_load_button.configure(state="disabled")
        ttk.Label(form, textvariable=self.search_filter_info).grid(row=7, column=0, columnspan=4, sticky="w", padx=8, pady=(4, 8))
        form.columnconfigure(1, weight=1)
        form.columnconfigure(3, weight=1)

        self.search_table = ResultTable(
            self.search_tab,
            [
                {"id": "id", "title": "ID vidéo", "width": 130},
                {"id": "title", "title": "Titre", "width": 300},
                {"id": "channelTitle", "title": "Chaîne", "width": 200},
                {"id": "publishedAt", "title": "Publication", "width": 170},
                {"id": "viewCount", "title": "Vues", "width": 120, "numeric": True, "anchor": "e"},
                {"id": "durationSeconds", "title": "Durée (s)", "width": 100, "numeric": True, "anchor": "e"},
                {"id": "url", "title": "URL", "width": 320},
                {"id": "channelId", "title": "ID chaîne", "width": 160},
            ],
            on_selection_changed=self._reuse_selected_rows,
            on_double_click=self._open_video_details_from_row,
        )
        self.search_table.pack(fill="both", expand=True)

    def _build_video_tab(self) -> None:
        form = ttk.LabelFrame(self.video_tab, text="Consultation")
        form.pack(fill="x", pady=(0, 8))
        self._add_labeled_entry(form, "ID/URL vidéo", self.video_details_id, 0, 0, width=42)
        ttk.Button(form, text="Détails vidéo", command=self.video_details).grid(row=0, column=2, padx=8, pady=4)
        self._add_labeled_entry(form, "ID/URL vidéo stats", self.video_stats_id, 1, 0, width=42)
        ttk.Button(form, text="Statistiques vidéo", command=self.video_stats).grid(row=1, column=2, padx=8, pady=4)
        self._add_labeled_entry(form, "ID/@/URL chaîne", self.channel_details_id, 2, 0, width=42)
        ttk.Button(form, text="Détails chaîne", command=self.channel_details).grid(row=2, column=2, padx=8, pady=4)
        form.columnconfigure(1, weight=1)

        self.video_info = tk.Text(self.video_tab, height=18, wrap="word")
        self.video_info.pack(fill="both", expand=True)

    def _build_comments_tab(self) -> None:
        form = ttk.LabelFrame(self.comments_tab, text="Paramètres commentaires")
        form.pack(fill="x", pady=(0, 8))
        self._add_labeled_entry(form, "ID/URL vidéo", self.comments_video_id, 0, 0, width=35)
        self._add_labeled_entry(form, "Mot-clé", self.comments_keyword, 0, 2, width=20)
        self._add_labeled_entry(form, "Auteur", self.comments_author, 1, 0, width=20)
        self._add_labeled_entry(form, "Date min", self.comments_date_from, 1, 2, width=14)
        self._add_labeled_entry(form, "Date max", self.comments_date_to, 1, 4, width=14)
        ttk.Label(form, text="Ordre").grid(row=2, column=0, sticky="w", padx=(8, 6), pady=4)
        ttk.Combobox(
            form,
            textvariable=self.comments_order,
            state="readonly",
            width=12,
            values=("time", "relevance"),
        ).grid(row=2, column=1, sticky="w", pady=4)
        ttk.Checkbutton(form, text="Trier par likes (desc)", variable=self.comments_sort_likes).grid(row=2, column=2, sticky="w", pady=4, padx=8)
        ttk.Label(form, text="Résultats/page").grid(row=2, column=3, sticky="e", padx=(8, 6), pady=4)
        ttk.Combobox(
            form,
            textvariable=self.comments_page_size,
            state="readonly",
            width=8,
            values=("20", "50", "100"),
        ).grid(row=2, column=4, sticky="w", pady=4)
        ttk.Button(form, text="Charger commentaires", command=self.video_comments).grid(row=2, column=5, padx=8, pady=4)
        self.comments_load_button = ttk.Button(form, text="Charger plus", command=self.video_comments_more)
        self.comments_load_button.grid(row=2, column=6, padx=8, pady=4)
        self.comments_load_button.configure(state="disabled")

        self.comments_table = ResultTable(
            self.comments_tab,
            [
                {"id": "commentId", "title": "ID commentaire", "width": 150},
                {"id": "parentCommentId", "title": "Parent", "width": 140},
                {"id": "authorDisplayName", "title": "Auteur", "width": 180},
                {"id": "likeCount", "title": "Likes", "width": 90, "numeric": True, "anchor": "e"},
                {"id": "publishedAt", "title": "Publié", "width": 170},
                {"id": "isReply", "title": "Réponse", "width": 80},
                {"id": "textDisplay", "title": "Commentaire", "width": 600},
            ],
        )
        self.comments_table.pack(fill="both", expand=True)

    def _build_channel_tab(self) -> None:
        form = ttk.LabelFrame(self.channel_tab, text="Analyse")
        form.pack(fill="x", pady=(0, 8))
        self._add_labeled_entry(form, "ID/@/URL chaîne", self.channel_analysis_id, 0, 0, width=42)
        ttk.Button(form, text="Analyser la chaîne", command=self.analyze_channel).grid(row=0, column=2, padx=8, pady=4)
        form.columnconfigure(1, weight=1)
        self.channel_stats = tk.StringVar(value="Aucune analyse.")
        ttk.Label(form, textvariable=self.channel_stats).grid(row=1, column=0, columnspan=3, sticky="w", padx=8, pady=(4, 8))

        splitter = ttk.Panedwindow(self.channel_tab, orient="vertical")
        splitter.pack(fill="both", expand=True)
        top_frame = ttk.Labelframe(splitter, text="Vidéos populaires")
        bottom_frame = ttk.Labelframe(splitter, text="Dernières publications")
        splitter.add(top_frame, weight=1)
        splitter.add(bottom_frame, weight=1)

        self.channel_popular_table = ResultTable(
            top_frame,
            [
                {"id": "id", "title": "ID vidéo", "width": 130},
                {"id": "title", "title": "Titre", "width": 360},
                {"id": "viewCount", "title": "Vues", "width": 120, "numeric": True, "anchor": "e"},
                {"id": "publishedAt", "title": "Publication", "width": 170},
                {"id": "durationSeconds", "title": "Durée (s)", "width": 100, "numeric": True, "anchor": "e"},
                {"id": "url", "title": "URL", "width": 320},
                {"id": "channelId", "title": "ID chaîne", "width": 160},
            ],
            on_selection_changed=self._reuse_selected_rows,
            on_double_click=self._open_video_details_from_row,
        )
        self.channel_popular_table.pack(fill="both", expand=True)
        self.channel_latest_table = ResultTable(
            bottom_frame,
            [
                {"id": "id", "title": "ID vidéo", "width": 130},
                {"id": "title", "title": "Titre", "width": 360},
                {"id": "publishedAt", "title": "Publication", "width": 170},
                {"id": "viewCount", "title": "Vues", "width": 120, "numeric": True, "anchor": "e"},
                {"id": "durationSeconds", "title": "Durée (s)", "width": 100, "numeric": True, "anchor": "e"},
                {"id": "url", "title": "URL", "width": 320},
                {"id": "channelId", "title": "ID chaîne", "width": 160},
            ],
            on_selection_changed=self._reuse_selected_rows,
            on_double_click=self._open_video_details_from_row,
        )
        self.channel_latest_table.pack(fill="both", expand=True)

    def _build_sponsors_tab(self) -> None:
        form = ttk.LabelFrame(self.sponsors_tab, text="Détection")
        form.pack(fill="x", pady=(0, 8))
        self._add_labeled_entry(form, "Cible (ID vidéo, URL, @chaîne, playlist)", self.sponsors_target, 0, 0, width=46)
        ttk.Button(form, text="Analyser", command=self.analyze_sponsors).grid(row=0, column=2, padx=8, pady=4)
        ttk.Button(form, text="Analyser sélection", command=self.analyze_sponsors_from_selection).grid(row=0, column=3, padx=8, pady=4)
        form.columnconfigure(1, weight=1)

        self.sponsors_table = ResultTable(
            self.sponsors_tab,
            [
                {"id": "videoId", "title": "ID vidéo", "width": 130},
                {"id": "title", "title": "Titre", "width": 280},
                {"id": "status", "title": "Statut", "width": 110},
                {"id": "score", "title": "Confiance", "width": 90, "numeric": True, "anchor": "e"},
                {"id": "sponsors", "title": "Sponsors", "width": 220},
                {"id": "evidence", "title": "Texte justificatif", "width": 480},
                {"id": "videoUrl", "title": "URL vidéo", "width": 320},
                {"id": "channelId", "title": "ID chaîne", "width": 160},
            ],
            on_selection_changed=self._reuse_selected_rows,
            on_double_click=self._open_video_details_from_row,
        )
        self.sponsors_table.pack(fill="both", expand=True)

    @staticmethod
    def _add_labeled_entry(
        parent: ttk.Frame,
        label: str,
        variable: tk.StringVar,
        row: int,
        col: int,
        *,
        width: int = 20,
    ) -> None:
        ttk.Label(parent, text=label).grid(row=row, column=col, sticky="w", padx=(8, 6), pady=4)
        ttk.Entry(parent, textvariable=variable, width=width).grid(row=row, column=col + 1, sticky="we", pady=4)

    def _on_tab_changed(self, _event: tk.Event[tk.Misc]) -> None:
        self.export_dataset.set(self.current_dataset_name)

    def _on_close(self) -> None:
        self.executor.shutdown(wait=False, cancel_futures=True)
        self.root.destroy()

    def _require_service(self) -> bool:
        if self.service is None:
            messagebox.showwarning("Clé API absente", "Configurez YOUTUBE_API_KEY dans .env puis relancez l'application.")
            return False
        return True

    def _set_status(self, value: str) -> None:
        self.status_label.configure(text=value)

    @staticmethod
    def _read_int(value: str, *, minimum: int | None = None, maximum: int | None = None) -> int | None:
        text = value.strip()
        if not text:
            return None
        try:
            number = int(text)
        except ValueError:
            return None
        if minimum is not None and number < minimum:
            return None
        if maximum is not None and number > maximum:
            return None
        return number

    def _run_background(
        self,
        task: Callable[[], Any],
        on_success: Callable[[Any], None],
        *,
        busy_message: str,
    ) -> None:
        if not self._require_service():
            return
        self._set_status(busy_message)
        future: Future[Any] = self.executor.submit(task)

        def finish() -> None:
            try:
                result = future.result()
            except (YouTubeError, ValueError) as error:
                self._set_status("Erreur.")
                messagebox.showerror("Erreur", str(error))
                return
            except (AssertionError, AttributeError, KeyError, RuntimeError, TypeError):
                self._set_status("Erreur inattendue.")
                messagebox.showerror("Erreur", "Erreur inattendue pendant l'exécution.")
                return
            on_success(result)
            self._set_status("Terminé.")

        future.add_done_callback(lambda _f: self.root.after(0, finish))

    def _reuse_selected_rows(self, rows: list[dict[str, Any]]) -> None:
        video_ids = []
        channel_ids = []
        for row in rows:
            video_id = str(row.get("videoId") or row.get("id") or "").strip()
            channel_id = str(row.get("channelId") or "").strip()
            if video_id:
                video_ids.append(video_id)
            if channel_id:
                channel_ids.append(channel_id)
        if not video_ids and not channel_ids:
            return
        self.selected_video_ids = list(dict.fromkeys(video_ids))
        self.selected_channel_ids = list(dict.fromkeys(channel_ids))
        if self.selected_video_ids:
            first_video = self.selected_video_ids[0]
            self.video_details_id.set(first_video)
            self.video_stats_id.set(first_video)
            self.comments_video_id.set(first_video)
            self.sponsors_target.set(first_video)
        if self.selected_channel_ids:
            first_channel = self.selected_channel_ids[0]
            self.channel_details_id.set(first_channel)
            self.channel_analysis_id.set(first_channel)

    def _open_video_details_from_row(self, row: dict[str, Any]) -> None:
        video_id = str(row.get("videoId") or row.get("id") or "").strip()
        if not video_id:
            return
        self.video_details_id.set(video_id)
        self.video_details()

    def _append_video_info(self, text: str) -> None:
        self.video_info.insert(tk.END, f"{text}\n")
        self.video_info.see(tk.END)

    def clear_active_table(self) -> None:
        dataset = self.export_dataset.get().strip()
        if dataset == "search":
            self.search_table.set_rows([])
            self.datasets["search"] = []
        elif dataset == "comments":
            self.comments_table.set_rows([])
            self.datasets["comments"] = []
        elif dataset == "channel":
            self.channel_popular_table.set_rows([])
            self.channel_latest_table.set_rows([])
            self.datasets["channel"] = []
        elif dataset == "sponsors":
            self.sponsors_table.set_rows([])
            self.datasets["sponsors"] = []

    def export_dataset_file(self, kind: str) -> None:
        dataset = self.export_dataset.get().strip()
        rows = self.datasets.get(dataset, [])
        if not rows:
            messagebox.showinfo("Export", "Aucune donnée à exporter.")
            return
        output_dir = filedialog.askdirectory(title="Choisir le dossier d'export")
        if not output_dir:
            return
        if kind == "csv":
            path = export_to_csv(rows, output_dir=output_dir)
        elif kind == "xlsx":
            path = export_to_excel(rows, output_dir=output_dir)
        else:
            path = export_to_json(rows, output_dir=output_dir)
        messagebox.showinfo("Export", f"Fichier exporté : {path}")

    def test_connection(self) -> None:
        def task() -> int | None:
            assert self.service is not None
            self.service.test_connection()
            return self.service.last_status_code

        def on_success(status_code: int | None) -> None:
            messagebox.showinfo("Connexion", f"Connexion réussie : HTTP {status_code}.")

        self._run_background(task, on_success, busy_message="Test de connexion en cours…")

    def _search_filters(self) -> dict[str, Any]:
        return {
            "keyword": self.search_keyword.get().strip(),
            "published_after": self.search_published_after.get().strip(),
            "published_before": self.search_published_before.get().strip(),
            "relevance_language": self.search_relevance_language.get().strip(),
            "region_code": self.search_region_code.get().strip(),
            "min_views": self._read_int(self.search_min_views.get(), minimum=0) if self.search_min_views.get().strip() else None,
            "max_views": self._read_int(self.search_max_views.get(), minimum=0) if self.search_max_views.get().strip() else None,
            "min_duration_seconds": self._read_int(self.search_min_duration.get(), minimum=0) if self.search_min_duration.get().strip() else None,
            "max_duration_seconds": self._read_int(self.search_max_duration.get(), minimum=0) if self.search_max_duration.get().strip() else None,
            "category_id": self.search_category_id.get().strip(),
            "order": self.search_order.get().strip(),
        }

    def search_videos(self) -> None:
        query = self.search_query.get().strip()
        if not query:
            messagebox.showwarning("Saisie invalide", "Veuillez saisir des mots-clés de requête.")
            return
        page_size = self._read_int(self.search_page_size.get(), minimum=1, maximum=50)
        if page_size is None:
            raise ValueError("Nombre de résultats/page invalide.")
        filters = self._search_filters()
        self.current_search_query = query
        self.current_search_filters = filters

        def task() -> tuple[list[dict[str, Any]], str | None, dict[str, list[str]]]:
            assert self.service is not None
            return self.service.search_videos_advanced_page(query, max_results=page_size, filters=filters)

        def on_success(payload: tuple[list[dict[str, Any]], str | None, dict[str, list[str]]]) -> None:
            rows, next_token, filter_info = payload
            self.search_next_page_token = next_token
            self.search_load_button.configure(state=("normal" if next_token else "disabled"))
            self.search_table.set_rows(rows)
            self.datasets["search"] = rows
            self.current_dataset_name = "search"
            self.export_dataset.set("search")
            api_filters = ", ".join(filter_info["native"]) if filter_info["native"] else "aucun"
            local_filters = ", ".join(filter_info["local"]) if filter_info["local"] else "aucun"
            self.search_filter_info.set(f"Filtres API : {api_filters} | Filtres locaux : {local_filters}")

        self._run_background(task, on_success, busy_message="Recherche avancée en cours…")

    def search_videos_more(self) -> None:
        if not self.search_next_page_token:
            self.search_load_button.configure(state="disabled")
            return
        page_size = self._read_int(self.search_page_size.get(), minimum=1, maximum=50)
        if page_size is None:
            raise ValueError("Nombre de résultats/page invalide.")
        query = self.current_search_query
        filters = self.current_search_filters

        def task() -> tuple[list[dict[str, Any]], str | None, dict[str, list[str]]]:
            assert self.service is not None
            return self.service.search_videos_advanced_page(
                query,
                max_results=page_size,
                page_token=self.search_next_page_token,
                filters=filters,
            )

        def on_success(payload: tuple[list[dict[str, Any]], str | None, dict[str, list[str]]]) -> None:
            rows, next_token, _filter_info = payload
            self.search_next_page_token = next_token
            self.search_load_button.configure(state=("normal" if next_token else "disabled"))
            self.search_table.append_rows(rows)
            self.datasets["search"].extend(rows)
            self.current_dataset_name = "search"
            self.export_dataset.set("search")

        self._run_background(task, on_success, busy_message="Chargement des résultats suivants…")

    def video_details(self) -> None:
        value = self.video_details_id.get().strip()
        if not value:
            messagebox.showwarning("Saisie invalide", "Veuillez saisir un identifiant ou une URL vidéo.")
            return

        def task() -> dict[str, Any] | None:
            assert self.service is not None
            return self.service.get_video_details(value)

        def on_success(video: dict[str, Any] | None) -> None:
            self.video_info.delete("1.0", tk.END)
            if video is None:
                self._append_video_info("Vidéo introuvable ou inaccessible.")
                return
            snippet = video.get("snippet", {}) if isinstance(video.get("snippet"), dict) else {}
            content = video.get("contentDetails", {}) if isinstance(video.get("contentDetails"), dict) else {}
            statistics = video.get("statistics", {}) if isinstance(video.get("statistics"), dict) else {}
            video_id = str(video.get("id") or "")
            channel_id = str(snippet.get("channelId") or "")
            self._append_video_info(f"Titre : {safe_text(snippet.get('title', ''))}")
            self._append_video_info(f"Chaîne : {safe_text(snippet.get('channelTitle', ''))}")
            self._append_video_info(f"Publié : {safe_text(snippet.get('publishedAt', ''))}")
            self._append_video_info(f"Durée ISO8601 : {safe_text(content.get('duration', ''))}")
            self._append_video_info(f"Vues : {safe_text(statistics.get('viewCount', ''))}")
            self._append_video_info(f"Likes : {safe_text(statistics.get('likeCount', ''))}")
            self._append_video_info(f"Commentaires : {safe_text(statistics.get('commentCount', ''))}")
            self._append_video_info(f"ID vidéo : {video_id}")
            self._append_video_info(f"URL vidéo : https://www.youtube.com/watch?v={video_id}")
            if channel_id:
                self._append_video_info(f"URL chaîne : https://www.youtube.com/channel/{channel_id}")
            self._append_video_info(f"Description : {_short_text(str(snippet.get('description') or ''), max_len=800)}")

        self._run_background(task, on_success, busy_message="Chargement des détails vidéo…")

    def video_stats(self) -> None:
        value = self.video_stats_id.get().strip()
        if not value:
            messagebox.showwarning("Saisie invalide", "Veuillez saisir un identifiant ou une URL vidéo.")
            return

        def task() -> dict[str, int | None] | None:
            assert self.service is not None
            return self.service.get_video_statistics(value)

        def on_success(stats: dict[str, int | None] | None) -> None:
            self.video_info.delete("1.0", tk.END)
            if stats is None:
                self._append_video_info("Vidéo introuvable ou inaccessible.")
                return
            self._append_video_info(f"Vues : {stats.get('viewCount')}")
            self._append_video_info(f"J'aime : {stats.get('likeCount')}")
            self._append_video_info(f"Commentaires : {stats.get('commentCount')}")

        self._run_background(task, on_success, busy_message="Chargement des statistiques vidéo…")

    def channel_details(self) -> None:
        value = self.channel_details_id.get().strip()
        if not value:
            messagebox.showwarning("Saisie invalide", "Veuillez saisir un identifiant, @handle ou URL de chaîne.")
            return

        def task() -> dict[str, Any] | None:
            assert self.service is not None
            return self.service.get_channel_details(value)

        def on_success(channel: dict[str, Any] | None) -> None:
            self.video_info.delete("1.0", tk.END)
            if channel is None:
                self._append_video_info("Chaîne introuvable ou inaccessible.")
                return
            snippet = channel.get("snippet", {}) if isinstance(channel.get("snippet"), dict) else {}
            stats = channel.get("statistics", {}) if isinstance(channel.get("statistics"), dict) else {}
            channel_id = str(channel.get("id") or "")
            self._append_video_info(f"Nom : {safe_text(snippet.get('title', ''))}")
            self._append_video_info(f"Publication : {safe_text(snippet.get('publishedAt', ''))}")
            self._append_video_info(f"Abonnés : {safe_text(stats.get('subscriberCount', ''))}")
            self._append_video_info(f"Vidéos : {safe_text(stats.get('videoCount', ''))}")
            self._append_video_info(f"Vues totales : {safe_text(stats.get('viewCount', ''))}")
            self._append_video_info(f"URL : https://www.youtube.com/channel/{channel_id}")
            self._append_video_info(f"Description : {_short_text(str(snippet.get('description') or ''), max_len=1200)}")

        self._run_background(task, on_success, busy_message="Chargement des détails chaîne…")

    def video_comments(self) -> None:
        video_id = self.comments_video_id.get().strip()
        if not video_id:
            messagebox.showwarning("Saisie invalide", "Veuillez saisir un identifiant ou URL vidéo.")
            return
        page_size = self._read_int(self.comments_page_size.get(), minimum=1, maximum=100)
        if page_size is None:
            raise ValueError("Taille de page commentaires invalide.")
        self.current_comments_video_id = video_id

        def task() -> tuple[list[dict[str, Any]], str | None]:
            assert self.service is not None
            return self.service.get_video_comments_with_replies_page(
                video_id,
                max_results=page_size,
                order=self.comments_order.get(),
                keyword=self.comments_keyword.get().strip() or None,
                author=self.comments_author.get().strip() or None,
                date_from=self.comments_date_from.get().strip() or None,
                date_to=self.comments_date_to.get().strip() or None,
                sort_by_likes_desc=self.comments_sort_likes.get(),
            )

        def on_success(payload: tuple[list[dict[str, Any]], str | None]) -> None:
            rows, next_token = payload
            self.comments_next_page_token = next_token
            self.comments_load_button.configure(state=("normal" if next_token else "disabled"))
            self.comments_table.set_rows(rows)
            self.datasets["comments"] = rows
            self.current_dataset_name = "comments"
            self.export_dataset.set("comments")

        self._run_background(task, on_success, busy_message="Chargement des commentaires…")

    def video_comments_more(self) -> None:
        if not self.comments_next_page_token:
            self.comments_load_button.configure(state="disabled")
            return
        page_size = self._read_int(self.comments_page_size.get(), minimum=1, maximum=100)
        if page_size is None:
            raise ValueError("Taille de page commentaires invalide.")
        video_id = self.current_comments_video_id

        def task() -> tuple[list[dict[str, Any]], str | None]:
            assert self.service is not None
            return self.service.get_video_comments_with_replies_page(
                video_id,
                max_results=page_size,
                page_token=self.comments_next_page_token,
                order=self.comments_order.get(),
                keyword=self.comments_keyword.get().strip() or None,
                author=self.comments_author.get().strip() or None,
                date_from=self.comments_date_from.get().strip() or None,
                date_to=self.comments_date_to.get().strip() or None,
                sort_by_likes_desc=self.comments_sort_likes.get(),
            )

        def on_success(payload: tuple[list[dict[str, Any]], str | None]) -> None:
            rows, next_token = payload
            self.comments_next_page_token = next_token
            self.comments_load_button.configure(state=("normal" if next_token else "disabled"))
            self.comments_table.append_rows(rows)
            self.datasets["comments"].extend(rows)
            self.current_dataset_name = "comments"
            self.export_dataset.set("comments")

        self._run_background(task, on_success, busy_message="Chargement des commentaires suivants…")

    def analyze_channel(self) -> None:
        channel_id = self.channel_analysis_id.get().strip()
        if not channel_id:
            messagebox.showwarning("Saisie invalide", "Veuillez saisir un identifiant, @handle ou URL de chaîne.")
            return

        def task() -> dict[str, Any]:
            assert self.service is not None
            return self.service.analyze_channel(channel_id)

        def on_success(payload: dict[str, Any]) -> None:
            latest = payload.get("latest_videos", [])
            popular = payload.get("popular_videos", [])
            self.channel_latest_table.set_rows(latest)
            self.channel_popular_table.set_rows(popular)
            channel_rows = list(popular) + list(latest)
            self.datasets["channel"] = channel_rows
            self.current_dataset_name = "channel"
            self.export_dataset.set("channel")

            stats = payload.get("stats", {})
            keywords = payload.get("top_keywords", [])
            keyword_text = ", ".join(f"{row.get('keyword')} ({row.get('count')})" for row in keywords[:8]) if keywords else "n/a"
            self.channel_stats.set(
                "Abonnés: {subs} | Vues chaîne: {views} | Vidéos: {videos} | Vues moyennes (récentes): {recent} | "
                "Vues moyennes (populaires): {popular} | Mots-clés: {keywords}".format(
                    subs=safe_text(stats.get("subscriberCount", "n/a")),
                    views=safe_text(stats.get("viewCount", "n/a")),
                    videos=safe_text(stats.get("videoCount", "n/a")),
                    recent=safe_text(round(stats["latestAverageViews"], 2) if isinstance(stats.get("latestAverageViews"), (int, float)) else "n/a"),
                    popular=safe_text(round(stats["popularAverageViews"], 2) if isinstance(stats.get("popularAverageViews"), (int, float)) else "n/a"),
                    keywords=keyword_text,
                )
            )

        self._run_background(task, on_success, busy_message="Analyse de chaîne en cours…")

    def _build_sponsor_rows_from_videos(self, videos: list[dict[str, Any]]) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for video in videos:
            if "snippet" in video:
                snippet = video.get("snippet", {}) if isinstance(video.get("snippet"), dict) else {}
                details = video.get("paidProductPlacementDetails", {}) if isinstance(video.get("paidProductPlacementDetails"), dict) else {}
                video_id = str(video.get("id") or "")
                title = str(snippet.get("title") or "")
                description = str(snippet.get("description") or "")
                channel_id = str(snippet.get("channelId") or "")
                video_url = f"https://www.youtube.com/watch?v={video_id}" if video_id else ""
                declared = details.get("hasPaidProductPlacement") if "hasPaidProductPlacement" in details else None
            else:
                video_id = str(video.get("id") or video.get("video_id") or "")
                title = str(video.get("title") or "")
                description = str(video.get("description") or "")
                channel_id = str(video.get("channelId") or "")
                video_url = str(video.get("url") or f"https://www.youtube.com/watch?v={video_id}")
                declared = video.get("product_placement_declared")

            detection = self.detector.analyze_description(description, declared_paid_promotion=declared)
            evidence_parts: list[str] = []
            if detection.get("justification"):
                evidence_parts.append("; ".join(str(x) for x in detection["justification"]))
            elif detection.get("phrases_detectees"):
                evidence_parts.append("phrases: " + ", ".join(str(x) for x in detection["phrases_detectees"][:3]))
            if detection.get("codes_promo"):
                evidence_parts.append("codes: " + ", ".join(str(x) for x in detection["codes_promo"][:3]))
            if detection.get("liens_commerciaux"):
                evidence_parts.append("liens: " + ", ".join(str(x) for x in detection["liens_commerciaux"][:2]))
            evidence = " | ".join(evidence_parts) if evidence_parts else "indices faibles"
            status = "confirmé" if detection.get("sponsor_confirme") or declared is True else "potentiel"

            has_signal = bool(
                detection.get("sponsors_potentiels")
                or detection.get("liens_commerciaux")
                or detection.get("codes_promo")
                or detection.get("partenariat_explicite")
                or declared
            )
            if not has_signal:
                continue
            rows.append(
                {
                    "videoId": video_id,
                    "title": _short_text(title, 120),
                    "status": status,
                    "score": int(detection.get("confiance", 0)),
                    "sponsors": " | ".join(str(x) for x in detection.get("sponsors_potentiels", [])),
                    "evidence": _short_text(evidence, 400),
                    "videoUrl": video_url,
                    "channelId": channel_id,
                }
            )
        return rows

    def analyze_sponsors(self) -> None:
        target = self.sponsors_target.get().strip()
        if not target:
            messagebox.showwarning("Saisie invalide", "Veuillez saisir un identifiant ou URL YouTube.")
            return

        def task() -> list[dict[str, Any]]:
            assert self.service is not None
            # Support playlist, chaîne ou vidéo via la logique existante.
            if target.startswith("PL") or "playlist?list=" in target:
                videos = self.service.get_playlist_videos(target, max_results=100)
                normalized = [
                    {
                        "video_id": row.get("contentDetails", {}).get("videoId"),
                        "id": row.get("contentDetails", {}).get("videoId"),
                        "title": row.get("snippet", {}).get("title", ""),
                        "description": row.get("snippet", {}).get("description", ""),
                        "channelId": row.get("snippet", {}).get("channelId", ""),
                        "url": f"https://www.youtube.com/watch?v={row.get('contentDetails', {}).get('videoId', '')}",
                    }
                    for row in videos
                ]
                ids = [str(row.get("id") or "") for row in normalized if str(row.get("id") or "")]
                return self._build_sponsor_rows_from_videos(self.service.get_videos_details(ids))
            if target.startswith("@") or target.startswith("UC") or "/channel/" in target:
                videos = self.service.get_channel_videos(target, max_results=50)
                ids = [str(row.get("contentDetails", {}).get("videoId") or "") for row in videos]
                return self._build_sponsor_rows_from_videos(self.service.get_videos_details([i for i in ids if i]))
            video = self.service.get_video_details(target)
            return self._build_sponsor_rows_from_videos([video] if isinstance(video, dict) else [])

        def on_success(rows: list[dict[str, Any]]) -> None:
            self.sponsors_table.set_rows(rows)
            self.datasets["sponsors"] = rows
            self.current_dataset_name = "sponsors"
            self.export_dataset.set("sponsors")

        self._run_background(task, on_success, busy_message="Analyse sponsors en cours…")

    def analyze_sponsors_from_selection(self) -> None:
        if not self.selected_video_ids:
            messagebox.showinfo("Sponsors", "Sélectionnez d'abord une ou plusieurs vidéos.")
            return
        selected_ids = list(self.selected_video_ids)

        def task() -> list[dict[str, Any]]:
            assert self.service is not None
            return self._build_sponsor_rows_from_videos(self.service.get_videos_details(selected_ids))

        def on_success(rows: list[dict[str, Any]]) -> None:
            self.sponsors_table.set_rows(rows)
            self.datasets["sponsors"] = rows
            self.current_dataset_name = "sponsors"
            self.export_dataset.set("sponsors")

        self._run_background(task, on_success, busy_message="Analyse sponsors (sélection) en cours…")

    def run(self) -> int:
        self.root.mainloop()
        return 0


def run_gui(service: YouTubeService | None) -> int:
    app = YouTubeExplorerGUI(service)
    return app.run()
