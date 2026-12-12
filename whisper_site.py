from __future__ import annotations

import hmac
import html
import io
import json
import os
import shutil
import subprocess
import tempfile
import time
from datetime import datetime
from pathlib import Path
from typing import Callable

import streamlit as st
import streamlit.components.v1 as components
from openai import OpenAI

# Exports
from docx import Document
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.lib.units import cm

# ---------- Config ----------
st.set_page_config(page_title="Whisper // Transcripteur", page_icon="🎧", layout="wide")

# Formats acceptés par l'API OpenAI (+ ceux que ffmpeg sait convertir)
FORMATS = ["mp3", "m4a", "wav", "mp4", "mpeg", "mpga", "webm", "ogg", "oga", "flac", "mov"]

MODELES = {
    "gpt-4o-transcribe (le plus précis)": "gpt-4o-transcribe",
    "gpt-4o-mini-transcribe (rapide, moins cher)": "gpt-4o-mini-transcribe",
    "whisper-1 (classique)": "whisper-1",
}

LANGUES = {
    "Détection automatique": None,
    "Français": "fr",
    "Anglais": "en",
    "Espagnol": "es",
    "Portugais": "pt",
    "Allemand": "de",
    "Italien": "it",
}

API_LIMIT_BYTES = 24 * 1024 * 1024   # limite OpenAI = 25 Mo, on garde une marge
CHUNK_SECONDS = 10 * 60              # morceaux de 10 minutes pour les longs fichiers


# ---------- Style futuriste ----------
CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Orbitron:wght@500;700;900&family=Rajdhani:wght@400;500;600&display=swap');

:root {
  --cyan: #00f0ff;
  --violet: #a855f7;
  --rose: #ff2bd6;
  --bg: #04050d;
  --panel: rgba(13, 18, 40, 0.55);
  --border: rgba(0, 240, 255, 0.25);
  --text: #dbe7ff;
}

/* Fond : dégradé sombre + grille néon qui défile */
.stApp {
  background:
    radial-gradient(ellipse at 15% 0%, rgba(168, 85, 247, 0.18), transparent 50%),
    radial-gradient(ellipse at 85% 100%, rgba(0, 240, 255, 0.14), transparent 50%),
    var(--bg);
  color: var(--text);
  font-family: 'Rajdhani', sans-serif;
}
.stApp::before {
  content: "";
  position: fixed; inset: 0;
  background-image:
    linear-gradient(rgba(0, 240, 255, 0.05) 1px, transparent 1px),
    linear-gradient(90deg, rgba(0, 240, 255, 0.05) 1px, transparent 1px);
  background-size: 48px 48px;
  animation: grid-move 20s linear infinite;
  pointer-events: none; z-index: 0;
}
@keyframes grid-move { to { background-position: 48px 48px; } }

[data-testid="stHeader"] { background: transparent; }
footer { visibility: hidden; }
.block-container { padding-top: 2rem; max-width: 1100px; position: relative; z-index: 1; }

html, body, p, label, li, textarea, input, button, .stMarkdown { font-family: 'Rajdhani', sans-serif !important; }
h1, h2, h3 { font-family: 'Orbitron', sans-serif !important; letter-spacing: 0.08em; }

/* En-tête */
.hero { text-align: center; margin: 0.5rem 0 2rem; }
.hero-title {
  font-family: 'Orbitron', sans-serif; font-weight: 900;
  font-size: clamp(2rem, 5vw, 3.4rem); letter-spacing: 0.12em;
  background: linear-gradient(90deg, var(--cyan), var(--violet), var(--rose), var(--cyan));
  background-size: 300% auto;
  -webkit-background-clip: text; background-clip: text; color: transparent;
  animation: shine 6s linear infinite;
  filter: drop-shadow(0 0 18px rgba(0, 240, 255, 0.35));
}
@keyframes shine { to { background-position: 300% center; } }
.hero-sub {
  font-size: 1.05rem; letter-spacing: 0.35em; text-transform: uppercase;
  color: rgba(219, 231, 255, 0.6); margin-top: 0.3rem;
}
.hero-line {
  height: 2px; width: 220px; margin: 1rem auto 0;
  background: linear-gradient(90deg, transparent, var(--cyan), transparent);
  box-shadow: 0 0 12px var(--cyan);
}

/* Titres de section façon HUD */
.section-title {
  font-family: 'Orbitron', sans-serif; font-size: 0.95rem; letter-spacing: 0.25em;
  color: var(--cyan); text-transform: uppercase; margin: 1.2rem 0 0.6rem;
  text-shadow: 0 0 10px rgba(0, 240, 255, 0.6);
}
.section-title::before { content: "▍"; color: var(--rose); margin-right: 0.4rem; }

/* Petites pastilles d'info */
.chips { display: flex; flex-wrap: wrap; gap: 0.5rem; margin-bottom: 1rem; }
.chip {
  padding: 0.25rem 0.8rem; border-radius: 999px; font-size: 0.9rem; letter-spacing: 0.05em;
  border: 1px solid var(--border); background: rgba(0, 240, 255, 0.06); color: var(--text);
}
.chip b { color: var(--cyan); font-weight: 600; }

/* Barre latérale */
[data-testid="stSidebar"] {
  background: linear-gradient(180deg, rgba(10, 14, 34, 0.95), rgba(4, 5, 13, 0.95));
  border-right: 1px solid var(--border);
}
[data-testid="stSidebar"] .stRadio label { font-size: 1.1rem; padding: 0.35rem 0; }
.side-logo {
  font-family: 'Orbitron', sans-serif; font-weight: 700; letter-spacing: 0.2em;
  color: var(--cyan); text-shadow: 0 0 12px rgba(0, 240, 255, 0.7); margin-bottom: 1rem;
}

/* Zone de dépôt */
[data-testid="stFileUploaderDropzone"] {
  background: var(--panel); backdrop-filter: blur(10px);
  border: 1.5px dashed rgba(0, 240, 255, 0.45); border-radius: 18px;
  padding: 2rem; transition: all 0.3s ease;
  box-shadow: inset 0 0 30px rgba(0, 240, 255, 0.05);
}
[data-testid="stFileUploaderDropzone"]:hover {
  border-color: var(--cyan);
  box-shadow: 0 0 25px rgba(0, 240, 255, 0.25), inset 0 0 30px rgba(0, 240, 255, 0.1);
}

/* Zone de texte */
.stTextArea textarea {
  background: var(--panel) !important; backdrop-filter: blur(10px);
  border: 1px solid var(--border) !important; border-radius: 14px !important;
  color: var(--text) !important; font-size: 1.08rem !important; line-height: 1.6;
}
.stTextArea textarea:focus { border-color: var(--cyan) !important; box-shadow: 0 0 18px rgba(0, 240, 255, 0.3) !important; }

/* Boutons */
.stButton button, .stDownloadButton button {
  background: linear-gradient(135deg, rgba(0, 240, 255, 0.12), rgba(168, 85, 247, 0.12));
  border: 1px solid var(--border); border-radius: 12px; color: var(--text);
  font-weight: 600; letter-spacing: 0.05em; transition: all 0.25s ease;
}
.stButton button:hover, .stDownloadButton button:hover {
  border-color: var(--cyan); color: #fff; transform: translateY(-2px);
  box-shadow: 0 0 20px rgba(0, 240, 255, 0.4);
}

/* Listes déroulantes, encadrés, alertes */
[data-baseweb="select"] > div { background: var(--panel); border-color: var(--border); border-radius: 12px; }
[data-testid="stExpander"] { background: var(--panel); border: 1px solid var(--border); border-radius: 14px; }
[data-testid="stAlert"] { background: var(--panel); border: 1px solid var(--border); border-radius: 14px; }

/* ===== Écran de connexion ===== */
.lock {
  width: 86px; height: 86px; margin: 0.5rem auto 1rem; border-radius: 50%;
  display: flex; align-items: center; justify-content: center; font-size: 2.2rem;
  border: 2px solid var(--cyan); background: rgba(0, 240, 255, 0.06);
  box-shadow: 0 0 25px rgba(0, 240, 255, 0.35), inset 0 0 20px rgba(0, 240, 255, 0.15);
  animation: lock-glow 2.4s ease-in-out infinite;
}
@keyframes lock-glow {
  0%,100% { box-shadow: 0 0 18px rgba(0,240,255,0.3), inset 0 0 14px rgba(0,240,255,0.1); }
  50% { box-shadow: 0 0 38px rgba(168,85,247,0.55), inset 0 0 26px rgba(0,240,255,0.25); }
}
.login-title {
  text-align: center; font-family: 'Orbitron', sans-serif; letter-spacing: 0.3em;
  color: #fff; text-shadow: 0 0 12px var(--cyan); margin-bottom: 0.3rem;
}
.login-sub { text-align: center; color: rgba(219,231,255,0.6); letter-spacing: 0.12em; margin-bottom: 1rem; }
[data-testid="stForm"] {
  background: var(--panel); backdrop-filter: blur(12px);
  border: 1px solid var(--border); border-radius: 22px; padding: 1.5rem 1.8rem;
  box-shadow: 0 0 40px rgba(0, 240, 255, 0.12);
}
.stTextInput input {
  background: rgba(4, 5, 13, 0.6) !important; color: var(--text) !important;
  border-radius: 12px !important; font-size: 1.1rem !important; letter-spacing: 0.15em;
}
[data-testid="stFormSubmitButton"] button {
  background: linear-gradient(135deg, rgba(0, 240, 255, 0.25), rgba(168, 85, 247, 0.25));
  border: 1px solid var(--cyan); border-radius: 12px; color: #fff;
  font-family: 'Orbitron', sans-serif !important; letter-spacing: 0.2em; transition: all 0.25s ease;
}
[data-testid="InputInstructions"] { display: none; }
[data-testid="stFormSubmitButton"] button:hover { box-shadow: 0 0 22px rgba(0, 240, 255, 0.5); transform: translateY(-2px); }

/* Message de fin */
.done {
  text-align: center; font-family: 'Orbitron', sans-serif; letter-spacing: 0.2em;
  color: var(--cyan); padding: 0.8rem; border: 1px solid var(--border); border-radius: 14px;
  background: rgba(0, 240, 255, 0.06); animation: pop 0.6s ease-out;
  text-shadow: 0 0 10px rgba(0, 240, 255, 0.7);
}
@keyframes pop { from { opacity: 0; transform: scale(0.9); } to { opacity: 1; transform: scale(1); } }

/* ===== Animation de chargement ===== */
.loader {
  position: relative; overflow: hidden;
  display: flex; flex-direction: column; align-items: center; gap: 1.4rem;
  padding: 2.5rem 1rem; margin: 1rem 0;
  background: var(--panel); backdrop-filter: blur(12px);
  border: 1px solid var(--border); border-radius: 22px;
  box-shadow: 0 0 40px rgba(0, 240, 255, 0.12);
}
/* ligne de scan qui balaie le panneau */
.loader::after {
  content: ""; position: absolute; left: 0; right: 0; height: 80px; top: -80px;
  background: linear-gradient(180deg, transparent, rgba(0, 240, 255, 0.12), transparent);
  animation: scan 2.6s linear infinite;
}
@keyframes scan { to { top: 100%; } }

/* orbe avec anneaux qui tournent */
.orb { position: relative; width: 130px; height: 130px; }
.ring { position: absolute; inset: 0; border-radius: 50%; border: 2px solid transparent; }
.r1 { border-top-color: var(--cyan); border-bottom-color: var(--cyan); animation: spin 1.6s linear infinite; box-shadow: 0 0 18px rgba(0,240,255,0.4); }
.r2 { inset: 14px; border-left-color: var(--violet); border-right-color: var(--violet); animation: spin 2.4s linear infinite reverse; }
.r3 { inset: 28px; border-top-color: var(--rose); animation: spin 1.1s linear infinite; }
.core {
  position: absolute; inset: 46px; border-radius: 50%;
  background: radial-gradient(circle, #fff, var(--cyan) 40%, transparent 70%);
  animation: pulse 1.4s ease-in-out infinite;
}
@keyframes spin { to { transform: rotate(360deg); } }
@keyframes pulse { 0%,100% { transform: scale(0.8); opacity: 0.7; } 50% { transform: scale(1.15); opacity: 1; } }

/* onde audio */
.wave { display: flex; align-items: center; gap: 5px; height: 60px; }
.wave span {
  width: 5px; height: 100%; border-radius: 3px;
  background: linear-gradient(180deg, var(--cyan), var(--violet));
  box-shadow: 0 0 8px rgba(0, 240, 255, 0.5);
  animation: bounce 1.1s ease-in-out infinite;
  transform-origin: center;
}
@keyframes bounce { 0%,100% { transform: scaleY(0.15); } 50% { transform: scaleY(1); } }

.loader-title {
  font-family: 'Orbitron', sans-serif; font-weight: 700; letter-spacing: 0.3em;
  color: #fff; text-shadow: 0 0 12px var(--cyan); animation: flicker 3s infinite;
}
@keyframes flicker { 0%,19%,22%,62%,64%,100% { opacity: 1; } 20%,63% { opacity: 0.4; } }

/* messages qui défilent */
.messages { position: relative; height: 1.6rem; width: 100%; text-align: center; }
.messages div {
  position: absolute; inset: 0; opacity: 0; color: rgba(219, 231, 255, 0.75);
  letter-spacing: 0.12em; animation: cycle 9s infinite;
}
.messages div:nth-child(2) { animation-delay: 3s; }
.messages div:nth-child(3) { animation-delay: 6s; }
@keyframes cycle { 0%,30% { opacity: 1; } 5% { opacity: 1; } 33%,100% { opacity: 0; } }

.loader-step { color: var(--cyan); letter-spacing: 0.1em; font-size: 1.05rem; }

/* barre de progression */
.bar { width: min(420px, 85%); height: 6px; border-radius: 6px; background: rgba(255,255,255,0.08); overflow: hidden; }
.fill {
  height: 100%; border-radius: 6px;
  background: linear-gradient(90deg, var(--cyan), var(--violet), var(--rose));
  box-shadow: 0 0 12px var(--cyan); transition: width 0.5s ease;
}
.fill.indeterminate { width: 35%; animation: slide 1.5s ease-in-out infinite; }
@keyframes slide { from { transform: translateX(-100%); } to { transform: translateX(300%); } }
</style>
"""


def show_html(target, code: str):
    """Affiche du HTML via st.markdown : on retire l'indentation et les lignes vides,
    sinon Markdown le prendrait pour un bloc de code."""
    clean = "\n".join(line.strip() for line in code.splitlines() if line.strip())
    target.markdown(clean, unsafe_allow_html=True)


def inject_css():
    show_html(st, CSS)


def hero():
    show_html(st, """
        <div class="hero">
          <div class="hero-title">WHISPER // TRANSCRIPT</div>
          <div class="hero-sub">audio → texte · propulsé par l'IA</div>
          <div class="hero-line"></div>
        </div>
    """)


def section(title: str):
    st.markdown(f'<div class="section-title">{html.escape(title)}</div>', unsafe_allow_html=True)


def chips(items: dict[str, str]):
    inner = "".join(f'<span class="chip">{html.escape(k)} <b>{html.escape(v)}</b></span>'
                    for k, v in items.items())
    st.markdown(f'<div class="chips">{inner}</div>', unsafe_allow_html=True)


def loader_html(step: str, progress: float | None) -> str:
    bars = "".join(f'<span style="animation-delay:{(i % 10) * 0.09 + (i // 10) * 0.05:.2f}s"></span>'
                   for i in range(28))
    if progress is None:
        fill = '<div class="fill indeterminate"></div>'
    else:
        fill = f'<div class="fill" style="width:{max(4, int(progress * 100))}%"></div>'
    return f"""
    <div class="loader">
      <div class="orb"><div class="ring r1"></div><div class="ring r2"></div>
        <div class="ring r3"></div><div class="core"></div></div>
      <div class="wave">{bars}</div>
      <div class="loader-title">TRANSCRIPTION EN COURS</div>
      <div class="messages">
        <div>▸ Analyse du signal audio…</div>
        <div>▸ Reconnaissance vocale neuronale…</div>
        <div>▸ Reconstruction du texte…</div>
      </div>
      <div class="bar">{fill}</div>
      <div class="loader-step">{html.escape(step)}</div>
    </div>
    """


# ---------- Audio ----------
def get_ffmpeg() -> str | None:
    """ffmpeg du système, sinon celui fourni par le paquet imageio-ffmpeg."""
    path = shutil.which("ffmpeg")
    if path:
        return path
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def prepare_chunks(src: Path, workdir: Path) -> list[Path]:
    """
    Petit fichier -> envoyé tel quel.
    Gros fichier -> converti en MP3 mono léger puis découpé en morceaux de 10 min.
    """
    if src.stat().st_size <= API_LIMIT_BYTES:
        return [src]

    ffmpeg = get_ffmpeg()
    if not ffmpeg:
        raise RuntimeError("Fichier de plus de 25 Mo et ffmpeg introuvable pour le découper.")

    pattern = workdir / "morceau_%03d.mp3"
    cmd = [
        ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
        "-i", str(src),
        "-vn", "-ac", "1", "-ar", "16000", "-b:a", "48k",
        "-f", "segment", "-segment_time", str(CHUNK_SECONDS),
        str(pattern),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"Erreur ffmpeg : {result.stderr.strip()[:500]}")

    chunks = sorted(workdir.glob("morceau_*.mp3"))
    if not chunks:
        raise RuntimeError("Le découpage audio n'a produit aucun fichier.")
    return chunks


def transcribe_file(client: OpenAI, src: Path, model: str, language: str | None,
                    on_progress: Callable[[str, float | None], None]) -> str:
    with tempfile.TemporaryDirectory() as tmp:
        if src.stat().st_size > API_LIMIT_BYTES:
            on_progress("Fichier volumineux : compression et découpage…", None)
        chunks = prepare_chunks(src, Path(tmp))
        total = len(chunks)
        textes = []

        for i, chunk in enumerate(chunks, start=1):
            if total == 1:
                on_progress("Envoi au moteur de reconnaissance…", None)
            else:
                on_progress(f"Segment {i}/{total}", (i - 1) / total)
            params = {"model": model, "response_format": "text"}
            if language:
                params["language"] = language
            with open(chunk, "rb") as af:
                texte = client.audio.transcriptions.create(file=af, **params)
            textes.append(str(texte).strip())

        return "\n\n".join(t for t in textes if t)


# ---------- Exports ----------
def normalize_paragraphs(text: str):
    t = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    sep = "\n\n" if "\n\n" in t else "\n"
    return [p.strip() for p in t.split(sep) if p.strip()]


def export_docx(content: str) -> bytes:
    doc = Document()
    doc.add_heading("Transcription", level=1)
    for p in normalize_paragraphs(content):
        doc.add_paragraph(p)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def export_pdf(content: str) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4,
                            rightMargin=2*cm, leftMargin=2*cm,
                            topMargin=2*cm, bottomMargin=2*cm)
    styles = getSampleStyleSheet()
    style_p = ParagraphStyle("Body", parent=styles["Normal"], fontName="Helvetica",
                             fontSize=12, leading=18, spaceAfter=10)

    story = [Paragraph("Transcription", styles["Heading1"]), Spacer(1, 12)]
    for p in normalize_paragraphs(content):
        safe = p.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        story.append(Paragraph(safe, style_p))
        story.append(Spacer(1, 6))
    doc.build(story)
    return buf.getvalue()


def copy_button(text: str):
    """Bouton de copie cliqué DANS la page (les navigateurs exigent un vrai clic)."""
    components.html(
        f"""
        <style>
          body {{ margin: 0; background: transparent; }}
          #cp {{
            width: 100%; height: 40px; border-radius: 12px; cursor: pointer;
            font: 500 15px 'Rajdhani', 'Segoe UI', sans-serif; letter-spacing: 0.05em;
            color: #dbe7ff; border: 1px solid rgba(0,240,255,0.25);
            background: linear-gradient(135deg, rgba(0,240,255,0.12), rgba(168,85,247,0.12));
            transition: all 0.25s ease;
          }}
          #cp:hover {{ border-color: #00f0ff; color: #fff; box-shadow: 0 0 20px rgba(0,240,255,0.4); }}
        </style>
        <button id="cp">📋 Copier</button>
        <script>
        const txt = {json.dumps(text)};
        const btn = document.getElementById("cp");
        btn.onclick = async () => {{
            try {{
                await navigator.clipboard.writeText(txt);
            }} catch (e) {{
                const ta = document.createElement("textarea");
                ta.value = txt; document.body.appendChild(ta);
                ta.select(); document.execCommand("copy"); ta.remove();
            }}
            btn.innerText = "✅ Copié !";
            setTimeout(() => btn.innerText = "📋 Copier", 1500);
        }};
        </script>
        """,
        height=44,
    )


def base_name(filename: str) -> str:
    return Path(filename or "transcription").stem or "transcription"


def check_password() -> bool:
    """
    Écran de connexion. Le mot de passe est lu dans la variable d'environnement
    APP_PASSWORD (jamais écrit dans le code). Si elle n'est pas définie, le site
    reste verrouillé.
    """
    if st.session_state.get("auth_ok"):
        return True

    hero()
    expected = os.getenv("APP_PASSWORD")
    _, centre, _ = st.columns([1, 1.4, 1])
    with centre:
        show_html(st, """
            <div class="lock">🔒</div>
            <div class="login-title">ACCÈS SÉCURISÉ</div>
            <div class="login-sub">Entre le code d'accès pour continuer</div>
        """)
        if not expected:
            st.error("Site verrouillé : la variable APP_PASSWORD n'est pas configurée sur le serveur.")
            return False
        with st.form("login"):
            pwd = st.text_input("Code d'accès", type="password")
            ok = st.form_submit_button("ACCÉDER", use_container_width=True)
        if ok:
            if hmac.compare_digest(pwd.encode("utf-8"), expected.encode("utf-8")):
                st.session_state.auth_ok = True
                st.rerun()
            else:
                time.sleep(1)  # ralentit les essais en série
                st.error("Code d'accès incorrect.")
    return False


# ---------- Interface ----------
inject_css()

if not check_password():
    st.stop()

api_key = os.getenv("OPENAI_API_KEY")
if not api_key:
    hero()
    st.error("Clé OPENAI_API_KEY manquante dans les variables d'environnement.")
    st.stop()
client = OpenAI(api_key=api_key)

# Historique propre à chaque visiteur (rien n'est partagé entre utilisateurs)
st.session_state.setdefault("history", [])
st.session_state.setdefault("model_label", list(MODELES)[0])
st.session_state.setdefault("langue_label", "Français")

st.sidebar.markdown('<div class="side-logo">◢ WHISPER</div>', unsafe_allow_html=True)
page = st.sidebar.radio(" ", ["🎙️ Transcrire", "📚 Historique", "⚙️ Paramètres"],
                        label_visibility="collapsed")

hero()

if page == "🎙️ Transcrire":
    model = MODELES[st.session_state.model_label]
    langue = LANGUES[st.session_state.langue_label]

    section("Importer un fichier audio ou vidéo")
    chips({"Modèle": model, "Langue": st.session_state.langue_label, "Max": "200 Mo"})

    file = st.file_uploader("Formats acceptés : " + ", ".join(f.upper() for f in FORMATS),
                            type=FORMATS)

    # Nouveau fichier -> nouvelle transcription
    if file is not None:
        signature = f"{file.name}-{file.size}-{getattr(file, 'file_id', '')}"
        if st.session_state.get("signature") != signature:
            suffix = Path(file.name).suffix or ".mp3"
            zone = st.empty()

            def on_progress(step: str, progress: float | None):
                show_html(zone, loader_html(step, progress))

            on_progress("Initialisation…", None)
            with tempfile.TemporaryDirectory() as tmp:
                src = Path(tmp) / f"audio{suffix}"
                src.write_bytes(file.getbuffer())
                try:
                    texte = transcribe_file(client, src, model, langue, on_progress)
                except Exception as e:
                    zone.empty()
                    st.session_state.signature = signature  # évite de relancer (et repayer) en boucle
                    st.error(f"❌ Erreur pendant la transcription : {e}")
                    st.stop()
            zone.empty()

            st.session_state.signature = signature
            st.session_state.transcript = texte
            st.session_state.filename = file.name
            st.session_state.history.append({
                "name": file.name,
                "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
                "text": texte,
            })
            st.markdown('<div class="done">✓ TRANSCRIPTION TERMINÉE</div>', unsafe_allow_html=True)

    if "transcript" in st.session_state:
        section("Transcription")
        edited = st.text_area("Modifiable avant export", st.session_state.transcript, height=420)
        st.session_state.transcript = edited
        nom = base_name(st.session_state.get("filename"))

        mots = len(edited.split())
        chips({"Fichier": st.session_state.get("filename", ""), "Mots": str(mots),
               "Caractères": str(len(edited)), "Lecture": f"~{max(1, round(mots / 230))} min"})

        col1, col2, col3, col4 = st.columns(4)
        with col1:
            copy_button(edited)
        with col2:
            st.download_button("📄 Word (.docx)", export_docx(edited),
                               file_name=f"{nom}.docx", use_container_width=True)
        with col3:
            st.download_button("🧾 PDF", export_pdf(edited),
                               file_name=f"{nom}.pdf", use_container_width=True)
        with col4:
            st.download_button("🗒️ Texte (.txt)", edited.encode("utf-8"),
                               file_name=f"{nom}.txt", use_container_width=True)

elif page == "📚 Historique":
    section("Historique de cette session")
    st.caption("Visible uniquement par toi, et effacé quand tu fermes l'onglet.")
    histo = st.session_state.history
    if not histo:
        st.info("Aucune transcription pour le moment.")
    else:
        for i, item in enumerate(reversed(histo)):
            with st.expander(f"📝 {item['name']} — {item['date']}"):
                st.write(item["text"])
                st.download_button("⬇️ Télécharger (.txt)", item["text"].encode("utf-8"),
                                   file_name=f"{base_name(item['name'])}.txt", key=f"h{i}")

elif page == "⚙️ Paramètres":
    section("Paramètres")
    # On recopie le choix dans une clé à part : Streamlit oublie l'état d'un
    # widget quand on change de page, ce qui réinitialiserait le réglage.
    st.session_state.model_label = st.selectbox(
        "Modèle", list(MODELES), index=list(MODELES).index(st.session_state.model_label))
    st.session_state.langue_label = st.selectbox(
        "Langue de l'audio", list(LANGUES), index=list(LANGUES).index(st.session_state.langue_label))
    st.caption("Préciser la langue améliore la précision. Les fichiers de plus de 25 Mo "
               "sont automatiquement découpés en morceaux de 10 minutes.")
