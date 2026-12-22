"""Nome da mostrare: quello della cartella senza i prefissi messi per ordinarla in Windows.

I percorsi restano sempre quelli veri: qui cambia solo ciò che si legge.
"""

from __future__ import annotations

import re

# Ogni regola toglie un prefisso all'inizio; si ripetono finché qualcosa cambia.
PREFIXES = [
    re.compile(r"^[\[{(][^\]})]{1,15}[\]})]\s*"),  # {AB-12]  [B2]  (03)
    re.compile(r"^\d{4}-\d{2}(-\d{2})?[\s_.-]+"),  # 2026-05-01 nome
    re.compile(r"^(?=[^\s.]*\d)[\w-]{1,10}(\.\d+)*\.\s+"),  # 2026. 3. F1.1. Cs_Pr2.
    re.compile(r"^\d+\s*[-_)]\s*"),  # 01 - nome, 001_nome, 3) nome
    re.compile(r"^id[\s_-]?\d+\s*[-_.:]\s*", re.IGNORECASE),  # ID12 - nome
    re.compile(r"^\.[A-Za-z0-9]{1,3}\s+"),  # .A nome
    re.compile(r"^[zZ]{2,}[_\-. ]+"),  # zzz_nome: messo in fondo all'elenco
    re.compile(r"^[._!~#]+(?=\w)"),  # _nome, .nome, !nome
]
YEAR = re.compile(r"^((?:19|20)\d{2})(?:-\d{2}(?:-\d{2})?)?[\s_.-]")


def clean(part: str) -> str:
    text = part.strip()
    while True:
        before = text
        for rule in PREFIXES:
            text = rule.sub("", text, count=1).strip()
        if text == before:
            break
    return text or part.strip()


def display_name(name: str) -> str:
    """Pulisce ogni pezzo: "2026. tracker / client" diventa "tracker / client"."""
    return " / ".join(clean(part) for part in name.split(" / "))


def name_year(name: str) -> int:
    """Anno messo davanti dall'utente, come in "2024. notesApp"; 0 se manca."""
    found = YEAR.match(name.strip())
    return int(found.group(1)) if found else 0
