"""Interface interactive française de YouTube Explorer."""

import argparse
import importlib
import re
from typing import Any, Callable, cast

from config import get_api_key
from services.youtube_service import YouTubeError, YouTubeService

MENU = """
========================================
           YOUTUBE EXPLORER
========================================

1. Tester la connexion à YouTube
2. Rechercher des vidéos
3. Consulter les détails d'une vidéo
4. Consulter les statistiques d'une vidéo
5. Consulter une chaîne
6. Consulter les commentaires
7. Consulter les vidéos d'une chaîne
0. Quitter
"""


def safe_text(value: Any) -> str:
    """Écarter les caractères de contrôle issus des contenus distants."""
    return re.sub(r"[\x00-\x1f\x7f-\x9f]", " ", str(value))


def show_video(video: dict[str, Any]) -> None:
    snippet = video.get("snippet", {})
    identifier = video.get("id", "")
    if isinstance(identifier, dict):
        identifier = identifier.get("videoId", "")
    identifier = video.get("contentDetails", {}).get("videoId", identifier)
    print(f"\nTitre : {safe_text(snippet.get('title', 'Indisponible'))}")
    print(f"Chaîne : {safe_text(snippet.get('videoOwnerChannelTitle', snippet.get('channelTitle', 'Indisponible')))}")
    print(f"Publication : {safe_text(video.get('contentDetails', {}).get('videoPublishedAt', snippet.get('publishedAt', 'Indisponible')))}")
    print(f"Identifiant : {safe_text(identifier)}")
    description = safe_text(snippet.get("description", ""))
    print(f"Description : {description[:200]}{'…' if len(description) > 200 else ''}")
    print(f"URL : https://www.youtube.com/watch?v={safe_text(identifier)}")


def main() -> int:
    parser = argparse.ArgumentParser(description="YouTube Explorer")
    parser.add_argument("--test-connection", action="store_true", help="Effectuer un seul test réel et quitter.")
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument("--gui", action="store_true", help="Lancer l'interface graphique Tkinter.")
    mode_group.add_argument("--cli", action="store_true", help="Forcer le menu en ligne de commande.")
    args = parser.parse_args()
    service = None
    try:
        key = get_api_key()
        if key:
            service = YouTubeService(key)
        if args.test_connection:
            if service is None:
                print("Clé API absente : renseignez YOUTUBE_API_KEY dans .env localement. Aucun appel effectué.")
                return 1
            service.test_connection()
            print(f"Connexion réussie : HTTP {service.last_status_code}.")
            return 0
        if args.gui or not args.cli:
            gui_module = importlib.import_module("gui")
            run_gui = cast(Callable[[YouTubeService | None], int], getattr(gui_module, "run_gui"))
            return run_gui(service)
        if service is None:
            print("Renseignez YOUTUBE_API_KEY dans .env localement, puis relancez l'application.")
        while True:
            print(MENU)
            choice = input("Votre choix : ").strip()
            if choice == "0":
                print("Au revoir !")
                return 0
            if choice not in {"1", "2", "3", "4", "5", "6", "7"}:
                print("Choix invalide.")
                continue
            if service is None:
                print("Clé API absente. Configurez le fichier .env puis relancez le programme.")
                continue
            try:
                if choice == "1":
                    service.test_connection()
                    print(f"Connexion réussie : HTTP {service.last_status_code}.")
                elif choice in {"2", "7"}:
                    videos = service.search_videos(input("Mots-clés : ")) if choice == "2" else service.get_channel_videos(input("Identifiant, @handle ou URL de la chaîne : "))
                    if not videos:
                        print("Aucune vidéo trouvée.")
                    for video in videos:
                        show_video(video)
                elif choice == "3":
                    video = service.get_video_details(input("Identifiant ou URL de la vidéo : "))
                    if video is None:
                        print("Vidéo introuvable ou inaccessible.")
                    else:
                        show_video(video)
                        print(f"Durée ISO 8601 : {safe_text(video.get('contentDetails', {}).get('duration', 'Indisponible'))}")
                elif choice == "4":
                    stats = service.get_video_statistics(input("Identifiant ou URL de la vidéo : "))
                    if stats is None:
                        print("Vidéo introuvable ou inaccessible.")
                    else:
                        for label, field in (("Vues", "viewCount"), ("J'aime", "likeCount"), ("Commentaires", "commentCount")):
                            print(f"{label} : {stats[field] if stats[field] is not None else 'Indisponible'}")
                elif choice == "5":
                    channel = service.get_channel_details(input("Identifiant, @handle ou URL de la chaîne : "))
                    if channel is None:
                        print("Chaîne introuvable ou inaccessible.")
                    else:
                        snippet = channel.get("snippet", {})
                        print(f"Nom : {safe_text(snippet.get('title', ''))}")
                        print(f"Description : {safe_text(snippet.get('description', ''))}")
                        print(f"Publication : {safe_text(snippet.get('publishedAt', ''))}")
                        print(f"URL : https://www.youtube.com/channel/{safe_text(channel.get('id', ''))}")
                        print(f"Statistiques : {safe_text(channel.get('statistics', {}))}")
                elif choice == "6":
                    comments = service.get_video_comments(input("Identifiant ou URL de la vidéo : "))
                    if not comments:
                        print("Aucun commentaire trouvé.")
                    for comment in comments:
                        print(f"{safe_text(comment.get('authorDisplayName', ''))} : {safe_text(comment.get('textDisplay', ''))}")
            except (YouTubeError, ValueError) as error:
                print(str(error))
        return 0
    except YouTubeError as error:
        print(str(error))
        return 1
    except (EOFError, KeyboardInterrupt):
        print("\nAu revoir !")
        return 0
    finally:
        if service is not None:
            service.close()


if __name__ == "__main__":
    raise SystemExit(main())
