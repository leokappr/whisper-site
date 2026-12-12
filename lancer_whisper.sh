#!/bin/zsh
# Lance le site en local : http://localhost:8501
cd "$(dirname "$0")"
VENV=~/.venvs/whisperweb
if [ ! -d "$VENV" ]; then
  echo "Création de l'environnement Python ($VENV)…"
  python3 -m venv "$VENV" && "$VENV/bin/pip" install -q -r requirements.txt
fi
source "$VENV/bin/activate"
streamlit run whisper_site.py
