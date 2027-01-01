#!/usr/bin/env python3
"""Allinea i record del sito allo storico incontri dei singoli lottatori.

La tabella del roster su Wikipedia resta spesso indietro rispetto alla pagina
del lottatore (Yair Rodriguez: 16-5 nella tabella, 20-5 nella sua pagina). Lo
storico stampa il record dopo ogni incontro: vale quello della riga piu'
recente, ma solo se copre almeno tanti incontri quanti il record dell'elenco.
Uno storico incompleto quindi non abbassa mai un record.

Aggiorna record_mma in roster.json ed extra-lottatori.json, e vinte/perse in
giochi.json. Lo lancia build_espn.py, dopo che le schede sono aggiornate.
"""
import json
import re
from pathlib import Path

DATI = Path(__file__).parent / "docs" / "data"


def leggi_record(testo):
    """'20–5–1 (1 NC)' o '20–5–1 (1)' -> (20, 5, 1, 1); None se non e' un record."""
    m = re.match(r"\s*(\d+)\s*[–-]\s*(\d+)(?:\s*[–-]\s*(\d+))?\s*(?:\((\d+)[^)]*\))?\s*$", str(testo or ""))
    return tuple(int(x or 0) for x in m.groups()) if m else None


def scrivi_record(r):
    v, p, pari, nc = r
    return f"{v}–{p}" + (f"–{pari}" if pari else "") + (f" ({nc} NC)" if nc else "")


def record_da_storico(storico):
    """Record stampato nell'incontro piu' recente (la prima riga), o None."""
    # senza la colonna "res." e' una tabella di pugilato o kickboxing, non di MMA
    if not storico or "res." not in storico[0]:
        return None
    r = leggi_record(storico[0].get("record"))
    if not r:
        return None
    # ESPN non stampa i no contest nel record: si contano dalle righe
    nc = sum(1 for f in storico if str(f.get("res.") or "").strip().lower() in ("nc", "no contest"))
    return r if r[3] else (*r[:3], nc)


def scegli(elenco, storico):
    """Il record da mostrare, dati quello dell'elenco (testo) e lo storico."""
    a, b = leggi_record(elenco), record_da_storico(storico)
    if not b:
        return elenco if a and sum(a) else None  # mai "0–0" per uno storico non di MMA
    if a and (a[:2] == b[:2] or sum(b) < sum(a)):
        return elenco
    return scrivi_record(b)


def _storico(slug):
    try:
        return json.loads((DATI / "lottatori" / f"{slug}.json").read_text(encoding="utf-8")).get("storico") or []
    except (OSError, ValueError):
        return []


def allinea():
    cambiati, nuovi = [], {}
    for nome in ("roster.json", "extra-lottatori.json"):
        file = DATI / nome
        righe = json.loads(file.read_text(encoding="utf-8"))
        for r in righe:
            if not r.get("slug"):
                continue
            vecchio = r.get("record_mma")
            r["record_mma"] = scegli(vecchio, _storico(r["slug"]))
            if nome == "roster.json" and r["record_mma"]:
                nuovi[r["slug"]] = r["record_mma"]
            if r["record_mma"] != vecchio:
                cambiati.append((nome, r["slug"], vecchio, r["record_mma"]))
        file.write_text(json.dumps(righe, ensure_ascii=False), encoding="utf-8")
    file = DATI / "giochi.json"
    if file.exists():
        giochi = json.loads(file.read_text(encoding="utf-8"))
        for g in giochi:
            r = leggi_record(nuovi.get(g.get("s")))
            if r:
                g["v"], g["l"] = r[0], r[1]
        file.write_text(json.dumps(giochi, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Record allineati allo storico: {len(cambiati)}")
    return cambiati


if __name__ == "__main__":
    for c in allinea():
        print("  ", *c)
