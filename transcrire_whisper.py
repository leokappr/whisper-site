#!/usr/bin/env python3
"""
Transcrit un fichier audio en ligne de commande et crée un .txt à côté.

Utilisation :
    python3 transcrire_whisper.py chemin/vers/fichier.m4a [langue]
    (langue : fr par défaut, "auto" pour la détection automatique)
"""
import os
import sys
from pathlib import Path

from openai import OpenAI

LIMITE_OCTETS = 25 * 1024 * 1024


def transcrire_audio(fichier_audio: str, langue: str = "fr") -> None:
    api_key = os.getenv("OPENAI_API_KEY") or os.getenv("WISPER")
    if not api_key:
        sys.exit("❌ Clé API manquante. Vérifie que tu as bien mis ta clé dans ~/.zshrc")

    chemin = Path(fichier_audio).expanduser().resolve()
    if not chemin.exists():
        sys.exit(f"❌ Fichier introuvable : {chemin}")
    if chemin.stat().st_size > LIMITE_OCTETS:
        sys.exit("❌ Fichier de plus de 25 Mo : utilise le site, qui le découpe automatiquement.")

    print("🎧 Transcription en cours...")
    params = {"model": "gpt-4o-transcribe", "response_format": "text"}
    if langue != "auto":
        params["language"] = langue

    try:
        with open(chemin, "rb") as audio:
            transcription = OpenAI(api_key=api_key).audio.transcriptions.create(file=audio, **params)
    except Exception as e:
        sys.exit(f"❌ Erreur API : {e}")

    sortie = chemin.with_suffix(".txt")
    sortie.write_text(str(transcription), encoding="utf-8")
    print("✅ Transcription terminée !")
    print(f"📄 Fichier créé : {sortie}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    transcrire_audio(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "fr")
