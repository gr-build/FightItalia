"""
Genera i file JSON statici per il frontend (docs/data/) a partire dai dati
scaricati da scraper_ufc.py. Va rilanciato ogni volta che si vogliono dati
aggiornati (rilancia anche lo scraping se la cache CSV non c'e' o e' vecchia).

Il dettaglio di ogni lottatore (infobox + storico incontri) viene
pre-scaricato qui per tutti i lottatori con una pagina Wikipedia, cosi' il
sito finale e' completamente statico (nessun server Python da tenere
acceso) — ogni lottatore diventa un file JSON separato in
docs/data/lottatori/<slug>.json, scaricato dal browser solo quando serve.
"""

import allinea_record
import json
import re
import time
from datetime import date, datetime, timedelta
from pathlib import Path

GIORNI_IT = ["Lun", "Mar", "Mer", "Gio", "Ven", "Sab", "Dom"]  # datetime.weekday(): 0=lunedi

import pandas as pd

from scraper_ufc import (
    scarica_card_evento,
    scarica_classifiche,
    scarica_dettaglio_lottatore,
    scarica_eventi,
    scarica_eventi_organizzazione_anno,
    scarica_orari_evento,
    scarica_roster,
    scarica_roster_organizzazione,
    fuso_da_luogo,
)

WEB_DATA = Path(__file__).parent / "docs" / "data"
WEB_DATA_LOTTATORI = WEB_DATA / "lottatori"
WEB_DATA_EVENTI = WEB_DATA / "eventi"
WEB_DATA_EUROPA = WEB_DATA / "europa"
WEB_DATA_LOTTATORI.mkdir(parents=True, exist_ok=True)
WEB_DATA_EVENTI.mkdir(parents=True, exist_ok=True)
WEB_DATA_EUROPA.mkdir(parents=True, exist_ok=True)

# Le uniche due organizzazioni europee con una pagina Wikipedia "List of
# current X fighters" strutturata come quella UFC (Cage Warriors e ARES FC
# non ce l'hanno — restano solo con i campioni curati a mano in
# europa-data.js). Anni coperti per gli eventi: 2025 e 2026 (passato
# recente + programma dell'anno corrente).
ORGANIZZAZIONI_EUROPA = {
    "ksw": {
        "roster_url": "https://en.wikipedia.org/wiki/List_of_current_Konfrontacja_Sztuk_Walki_fighters",
        "anni_eventi": [
            "https://en.wikipedia.org/wiki/2025_in_Konfrontacja_Sztuk_Walki",
            "https://en.wikipedia.org/wiki/2026_in_Konfrontacja_Sztuk_Walki",
        ],
    },
    "oktagon": {
        "roster_url": "https://en.wikipedia.org/wiki/List_of_current_Oktagon_MMA_fighters",
        "anni_eventi": [
            "https://en.wikipedia.org/wiki/2025_in_Oktagon_MMA",
            "https://en.wikipedia.org/wiki/2026_in_Oktagon_MMA",
        ],
    },
    # Cage Warriors non ha una pagina "List of current ... fighters" su
    # Wikipedia: solo eventi (i campioni sono a mano in europa-data.js).
    "cagewarriors": {
        "roster_url": None,
        "anni_eventi": [
            "https://en.wikipedia.org/wiki/2025_in_Cage_Warriors",
            "https://en.wikipedia.org/wiki/2026_in_Cage_Warriors",
        ],
    },
}


def _slug_da_link(link):
    return re.sub(r"[^a-z0-9]+", "-", link.rstrip("/").split("/")[-1].lower()).strip("-")


def _pulisci_per_json(df):
    """NaN non e' JSON valido: lo convertiamo in None."""
    return json.loads(df.where(pd.notna(df), None).to_json(orient="records", force_ascii=False))


def _tipo_evento(nome):
    """Gli eventi UFC hanno due numerazioni separate e indipendenti che si
    accavallano se mostrate senza distinzione (es. 'UFC 293' del 2023 e
    'UFC Fight Night 293' del 2026 sembrano lo stesso evento a chi legge
    solo il numero) — la tag esplicita evita l'equivoco."""
    if re.match(r"^UFC \d+", nome):
        return "Numerato"
    if "Fight Night" in nome:
        return "Fight Night"
    return "Altro"


# Roster attuale (scarica_roster) elenca solo chi e' sotto contratto oggi —
# leggende ritirate come Khabib o Jon Jones (al momento del ritiro) non ci
# sono. Le aggiungiamo a mano: e' una lista curata, non uno scraping
# automatico, quindi va estesa manualmente se manca qualcuno di importante.
LEGGENDE = [
    ("Khabib Nurmagomedov", "https://en.wikipedia.org/wiki/Khabib_Nurmagomedov"),
    ("Jon Jones", "https://en.wikipedia.org/wiki/Jon_Jones"),
    ("Georges St-Pierre", "https://en.wikipedia.org/wiki/Georges_St-Pierre"),
    ("Anderson Silva", "https://en.wikipedia.org/wiki/Anderson_Silva"),
    ("BJ Penn", "https://en.wikipedia.org/wiki/BJ_Penn"),
    ("Chuck Liddell", "https://en.wikipedia.org/wiki/Chuck_Liddell"),
    ("Randy Couture", "https://en.wikipedia.org/wiki/Randy_Couture"),
    ("Demetrious Johnson", "https://en.wikipedia.org/wiki/Demetrious_Johnson_(fighter)"),
    ("Daniel Cormier", "https://en.wikipedia.org/wiki/Daniel_Cormier"),
    ("Cain Velasquez", "https://en.wikipedia.org/wiki/Cain_Velasquez"),
    ("Ronda Rousey", "https://en.wikipedia.org/wiki/Ronda_Rousey"),
    ("Brock Lesnar", "https://en.wikipedia.org/wiki/Brock_Lesnar"),
    ("Michael Bisping", "https://en.wikipedia.org/wiki/Michael_Bisping"),
    ("Vitor Belfort", "https://en.wikipedia.org/wiki/Vitor_Belfort"),
    ("Tito Ortiz", "https://en.wikipedia.org/wiki/Tito_Ortiz"),
    ("Matt Hughes", "https://en.wikipedia.org/wiki/Matt_Hughes_(fighter)"),
    ("Frankie Edgar", "https://en.wikipedia.org/wiki/Frankie_Edgar"),
    ("Junior dos Santos", "https://en.wikipedia.org/wiki/Junior_dos_Santos"),
    ("José Aldo", "https://en.wikipedia.org/wiki/Jos%C3%A9_Aldo"),
    ("Forrest Griffin", "https://en.wikipedia.org/wiki/Forrest_Griffin"),
]

CATEGORIA_LEGGENDE = "Leggende (ex campioni)"


def _righe_leggende():
    return pd.DataFrame(
        [{"categoria": CATEGORIA_LEGGENDE, "nome": nome, "link": link, "slug": _slug_da_link(link)} for nome, link in LEGGENDE]
    )


def _record_da_storico_json(path):
    if not path.exists():
        return None
    storico = json.loads(path.read_text(encoding="utf-8")).get("storico") or []
    if not storico:
        return None
    vinte = sum(1 for f in storico if str(f.get("res.", "")).strip().lower() == "win")
    perse = sum(1 for f in storico if str(f.get("res.", "")).strip().lower() == "loss")
    return f"{vinte}–{perse}"


def _foto_da_json(path):
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8")).get("infobox", {}).get("_immagine")


def _cm_da_stringa(testo):
    """Le stringhe Height/Reach nell'infobox mostrano il metrico per primo
    (vedi migrazione dati Wikipedia), es. '191 cm (6 ft 3 in)' — ma
    Wikipedia esprime l'altezza in metri per alcuni lottatori invece che in
    cm, es. '1.88 m (6 ft 2 in)': gestiamo entrambe le unita'."""
    if not isinstance(testo, str):
        return None
    m = re.match(r"([\d.]+)\s*(cm|m)\b", testo.strip())
    if not m:
        return None
    valore = float(m.group(1))
    return valore * 100 if m.group(2) == "m" else valore


def _fisico_da_json(path):
    if not path.exists():
        return None, None
    inf = json.loads(path.read_text(encoding="utf-8")).get("infobox", {})
    return _cm_da_stringa(inf.get("Height")), _cm_da_stringa(inf.get("Reach"))


# Orari tipici UFC, usati solo quando quelli ufficiali di ufc.com non sono
# disponibili (il JSON li marca "indicativo" e la pagina lo dice). In Nord
# America la UFC ragiona in orario della costa Est qualunque sia la sede
# (Las Vegas compresa); altrove l'orario e' quello locale di prima serata.
# Formato 2026 (Paramount+), visto sugli orari ESPN: gli eventi numerati hanno
# early prelims, preliminari e main card alle 16/18/20 di New York; le Fight
# Night solo preliminari e main card alle 17/20. Servono solo per gli eventi
# oltre i 30 giorni: quelli piu' vicini prendono gli orari veri da ESPN.
ORARI_TIPICI_NORD_AMERICA = {"fuso_orari": "America/New_York", "early_prelims": "16:00", "prelims": "18:00", "main_card": "20:00"}
ORARI_TIPICI_FIGHT_NIGHT_NORD_AMERICA = {"fuso_orari": "America/New_York", "prelims": "17:00", "main_card": "20:00"}
ORARI_TIPICI_RESTO_DEL_MONDO = {"early_prelims": "16:00", "prelims": "18:00", "main_card": "21:00"}


def _orari_tipici(luogo, nome_evento=""):
    fuso = fuso_da_luogo(luogo)
    if not fuso:
        return None
    if fuso.startswith("America/"):
        base = ORARI_TIPICI_FIGHT_NIGHT_NORD_AMERICA if "Fight Night" in (nome_evento or "") else ORARI_TIPICI_NORD_AMERICA
        return {**base, "fuso_sede": fuso}
    return {**ORARI_TIPICI_RESTO_DEL_MONDO, "fuso_orari": fuso, "fuso_sede": fuso}


def _orari_evento_italia(nome_evento, luogo, data_evento):
    """Orari locali sede + conversione Italia (Europe/Rome, DST automatica
    via zoneinfo) per un singolo evento futuro. Ritorna None se manca uno
    fuso sede o data leggibile. Senza orario ufficiale da ufc.com usa gli
    orari tipici (_orari_tipici) e marca il risultato "indicativo"."""
    from datetime import datetime
    from zoneinfo import ZoneInfo

    try:
        orari = scarica_orari_evento(nome_evento, luogo)
    except Exception as errore:
        print(f"  [orari] {nome_evento}: scraping fallito ({errore})")
        orari = None
    try:
        giorno = datetime.strptime(data_evento, "%b %d, %Y").date()
    except (ValueError, TypeError):
        return None

    indicativo = False
    if not orari:
        # ufc.com non leggibile (Playwright non riesce a raggiungerlo,
        # o pagina evento non ancora pubblicata): meglio un orario tipico
        # dichiarato come tale che nessun orario — vedi ORARI_TIPICI.
        orari = _orari_tipici(luogo, nome_evento)
        if not orari:
            return None
        indicativo = True

    fuso_sede = ZoneInfo(orari["fuso_sede"])
    fuso_italia = ZoneInfo("Europe/Rome")
    risultato = {"fuso_sede": orari["fuso_sede"], "indicativo": indicativo}
    for chiave in ("early_prelims", "prelims", "main_card"):
        ora_testo = orari.get(chiave)
        if not ora_testo:
            risultato[chiave] = None
            continue
        ore, minuti = (int(x) for x in ora_testo.split(":"))
        fuso_orario = ZoneInfo(orari.get("fuso_orari", orari["fuso_sede"]))
        istante_sede = datetime(giorno.year, giorno.month, giorno.day, ore, minuti, tzinfo=fuso_orario).astimezone(fuso_sede)
        istante_italia = istante_sede.astimezone(fuso_italia)
        risultato[chiave] = {
            "locale": istante_sede.strftime("%H:%M"),
            "italia": istante_italia.strftime("%H:%M"),
            "giorno_dopo": istante_italia.date() != istante_sede.date(),
            "giorno_it": GIORNI_IT[istante_italia.weekday()],
        }
    return risultato if any(risultato[k] for k in ("early_prelims", "prelims", "main_card")) else None


def genera_roster_e_eventi():
    roster = scarica_roster()
    eventi = scarica_eventi()

    roster = roster.assign(slug=roster["link"].apply(lambda l: _slug_da_link(l) if isinstance(l, str) else None))
    # Wikipedia marca i campioni in carica con "(c)" appeso al nome nella
    # tabella roster — lo isoliamo in un campo dedicato (per il filtro
    # "Campioni") e puliamo il nome per la visualizzazione.
    roster["campione_attuale"] = roster["nome"].str.contains(r"\(c\)", regex=True, na=False)
    roster["nome"] = roster["nome"].str.replace(r"\s*\(c\)\s*", "", regex=True)
    roster["ex_campione"] = False

    leggende = _righe_leggende()
    leggende["ex_campione"] = True
    leggende["campione_attuale"] = False
    roster = pd.concat([roster, leggende], ignore_index=True)
    eventi = eventi.assign(tipo=eventi["evento"].apply(_tipo_evento))

    # Orario di inizio (sede + Italia): solo per eventi futuri con card
    # gia' annunciata su ufc.com — vedi _orari_evento_italia. Playwright apre
    # un browser per ogni evento, quindi lo facciamo solo per il sottoinsieme
    # "programmato" (poche decine al piu', mai per gli 800 eventi passati).
    programmati = eventi["stato"] == "programmato"
    print(f"Orari evento: calcolo per {programmati.sum()} eventi futuri...")
    eventi["orari"] = None
    eventi.loc[programmati, "orari"] = eventi.loc[programmati].apply(
        lambda r: _orari_evento_italia(r["evento"], r["luogo"], r["data"]), axis=1
    )

    (WEB_DATA / "eventi.json").write_text(
        json.dumps(_pulisci_per_json(eventi), ensure_ascii=False, indent=None), encoding="utf-8"
    )
    print(f"eventi.json: {len(eventi)} eventi")
    return roster


def scrivi_roster_json(roster):
    """Va chiamata DOPO genera_dettagli_lottatori: solo allora lo storico
    delle leggende e' in cache e possiamo calcolarne il record vinte-perse
    (le leggende non hanno un record_mma dalla pagina roster, a differenza
    degli attuali)."""
    mask = roster["categoria"] == CATEGORIA_LEGGENDE
    roster.loc[mask, "record_mma"] = roster.loc[mask, "slug"].apply(
        lambda s: _record_da_storico_json(WEB_DATA_LOTTATORI / f"{s}.json")
    )
    # La foto vive nel JSON per-lottatore (scaricato da genera_dettagli_lottatori),
    # non nella pagina roster — la copiamo qui cosi' anche le card della
    # lista lottatori (non solo Confronto/scheda singola) possono mostrarla.
    roster["foto"] = roster["slug"].apply(
        lambda s: _foto_da_json(WEB_DATA_LOTTATORI / f"{s}.json") if isinstance(s, str) else None
    )

    # Percentile di altezza/reach nella propria categoria di peso (es. "piu'
    # alto dell'80% dei massimi"): calcolato qui, non nel browser, perche'
    # richiederebbe scaricare il JSON di ogni lottatore della categoria solo
    # per confrontarne due. "Leggende" non e' una vera categoria di peso
    # (mischia pesi diversi), quindi resta esclusa dal calcolo.
    fisico = roster["slug"].apply(
        lambda s: pd.Series(_fisico_da_json(WEB_DATA_LOTTATORI / f"{s}.json") if isinstance(s, str) else (None, None))
    )
    roster[["altezza_cm", "reach_cm"]] = fisico
    con_percentile = roster["categoria"] != CATEGORIA_LEGGENDE
    for campo, percentile in (("altezza_cm", "percentile_altezza"), ("reach_cm", "percentile_reach")):
        roster[percentile] = None
        roster.loc[con_percentile, percentile] = (
            roster.loc[con_percentile].groupby("categoria")[campo].rank(pct=True) * 100
        ).round()

    (WEB_DATA / "roster.json").write_text(
        json.dumps(_pulisci_per_json(roster), ensure_ascii=False, indent=None), encoding="utf-8"
    )
    print(f"roster.json: {len(roster)} lottatori ({mask.sum()} leggende)")


# Una scheda scaricata restava uguale per sempre: storico incontri fermo
# e foto mai aggiunte (es. Joshua Van, campione dei mosca, rimasto senza
# foto anche dopo che Wikipedia l'aveva pubblicata). Ora si riscarica
# quando e' vecchia: ~1/30 del roster al giorno, i campioni ogni settimana.
GIORNI_AGGIORNAMENTO_SCHEDA = 30
GIORNI_AGGIORNAMENTO_CAMPIONE = 7
# Tetto per run: la prima volta sono scadute tutte le ~2.000 schede insieme,
# e riscaricarle in un colpo sforerebbe il timeout del workflow (30 min).
MAX_AGGIORNAMENTI_PER_RUN = 100


CORREZIONI_FISICO = Path(__file__).parent / "correzioni_fisico.json"


def applica_correzioni_fisico():
    """Sovrascrive Height/Reach dell'infobox dove Wikipedia sbaglia (verificato
    su altre fonti, vedi correzioni_fisico.json). Idempotente: gira a ogni
    build, cosi' la correzione sopravvive al riscaricamento da Wikipedia."""
    if not CORREZIONI_FISICO.exists():
        return
    correzioni = json.loads(CORREZIONI_FISICO.read_text(encoding="utf-8"))
    for slug, campi in correzioni.items():
        path = WEB_DATA_LOTTATORI / f"{slug}.json"
        if not path.exists():
            continue
        dati = json.loads(path.read_text(encoding="utf-8"))
        infobox = dati.setdefault("infobox", {})
        modificato = False
        for campo in ("Height", "Reach"):
            if campo in campi and infobox.get(campo) != campi[campo]:
                infobox[campo] = campi[campo]
                modificato = True
        if modificato:
            path.write_text(json.dumps(dati, ensure_ascii=False), encoding="utf-8")


def _scheda_da_aggiornare(path, campione):
    try:
        ultimo = date.fromisoformat(json.loads(path.read_text(encoding="utf-8")).get("ultimo_aggiornamento", ""))
    except (ValueError, OSError, json.JSONDecodeError):
        return True
    giorni = GIORNI_AGGIORNAMENTO_CAMPIONE if campione else GIORNI_AGGIORNAMENTO_SCHEDA
    return (date.today() - ultimo).days >= giorni


GIORNI_RIFRESCO_DOPO_EVENTO = 3


def _eventi_recenti_per_link(giorni=14):
    """{link Wikipedia del lottatore: data dell'ultimo evento passato negli ultimi `giorni`}, dalle card gia' scaricate.
    Serve a ricaricare subito le schede di chi ha appena combattuto (altrimenti restano ferme fino a 30 giorni)."""
    out = {}
    try:
        eventi = json.loads((WEB_DATA / "eventi.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return out
    oggi = date.today()
    for ev in eventi:
        if ev.get("stato") != "passato":
            continue
        quando = None
        for fmt in ("%b %d, %Y", "%B %d, %Y", "%d %B %Y", "%d %b %Y"):
            try:
                quando = datetime.strptime(str(ev.get("data")).strip(), fmt).date()
                break
            except ValueError:
                continue
        if not quando or (oggi - quando).days > giorni:
            continue
        try:
            card = json.loads((WEB_DATA_EVENTI / f"{_slug_da_link(ev['link'])}.json").read_text(encoding="utf-8"))
        except (OSError, ValueError, KeyError):
            continue
        for inc in card:
            for k in ("fighter1_link", "fighter2_link"):
                l = inc.get(k)
                if l and (l not in out or quando > out[l]):
                    out[l] = quando
    return out


def _scheda_dopo_evento(path, link, eventi):
    """True se il lottatore ha combattuto e la scheda non e' stata ricaricata almeno GIORNI_RIFRESCO_DOPO_EVENTO giorni dopo l'evento
    (Wikipedia aggiorna lo storico con 1-2 giorni di ritardo, quindi si riprova fino a quel momento)."""
    quando = eventi.get(link)
    if not quando:
        return False
    try:
        ultimo = date.fromisoformat(json.loads(path.read_text(encoding="utf-8")).get("ultimo_aggiornamento", ""))
    except (ValueError, OSError, json.JSONDecodeError):
        return True
    return ultimo < quando + timedelta(days=GIORNI_RIFRESCO_DOPO_EVENTO)


def genera_dettagli_lottatori(roster, limite=None, pausa=0.3):
    con_link = roster.dropna(subset=["link"]).reset_index(drop=True)
    if limite:
        con_link = con_link.head(limite)

    # Prima chi ha appena combattuto, poi i campioni: cosi' rientrano sempre nel tetto di aggiornamenti.
    recenti = _eventi_recenti_per_link()
    con_link["_appena_combattuto"] = con_link["link"].map(lambda l: l in recenti)
    if "campione_attuale" in con_link:
        con_link = con_link.sort_values(["_appena_combattuto", "campione_attuale"], ascending=False, kind="stable").reset_index(drop=True)
    else:
        con_link = con_link.sort_values("_appena_combattuto", ascending=False, kind="stable").reset_index(drop=True)

    fatti, saltati, aggiornati = 0, 0, 0
    for i, riga in con_link.iterrows():
        slug = riga["slug"]
        out_file = WEB_DATA_LOTTATORI / f"{slug}.json"
        if out_file.exists():
            dopo_evento = _scheda_dopo_evento(out_file, riga["link"], recenti)
            if aggiornati >= MAX_AGGIORNAMENTI_PER_RUN or not (dopo_evento or _scheda_da_aggiornare(out_file, bool(riga.get("campione_attuale")))):
                saltati += 1
                continue
            aggiornati += 1

        try:
            dettaglio = scarica_dettaglio_lottatore(riga["link"], usa_cache=not out_file.exists())
        except Exception as e:
            print(f"  [{i+1}/{len(con_link)}] ERRORE {riga['nome']}: {e}")
            continue

        storico = dettaglio["storico"]
        out = {
            "nome": dettaglio["nome"],
            "link": riga["link"],
            "infobox": dettaglio["infobox"],
            "storico": _pulisci_per_json(storico) if not storico.empty else [],
            "ultimo_aggiornamento": date.today().isoformat(),
        }
        out_file.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
        fatti += 1
        if fatti % 20 == 0:
            print(f"  [{i+1}/{len(con_link)}] fatti {fatti}, ultimo: {riga['nome']}")
        time.sleep(pausa)

    print(f"Dettagli lottatori: {fatti} scaricati/aggiornati ora, {saltati} ancora recenti. Totale file: {len(list(WEB_DATA_LOTTATORI.glob('*.json')))}")


FINESTRA_RIPROVA_RISULTATI = timedelta(days=45)


def _data_evento(s):
    try:
        return datetime.strptime(s, "%b %d, %Y").date()
    except (ValueError, TypeError):
        return None


def genera_card_eventi(eventi, limite=None, pausa=0.3):
    """Card completa (main + preliminary + early preliminary) per ogni
    evento con una pagina Wikipedia propria — un JSON per evento in
    docs/data/eventi/<slug>.json, scaricato dal browser solo quando si
    apre quella scheda specifica."""
    con_link = eventi.dropna(subset=["link"]).reset_index(drop=True)
    con_link = con_link.assign(slug=con_link["link"].apply(_slug_da_link))
    if limite:
        con_link = con_link.head(limite)

    fatti, saltati, aggiornati, vuoti = 0, 0, 0, 0
    for i, riga in con_link.iterrows():
        out_file = WEB_DATA_EVENTI / f"{riga['slug']}.json"
        ricarica = False
        if out_file.exists():
            # Un evento "passato" la cui card salvata e' ancora senza
            # risultati (scaricata mentre l'evento era "programmato", prima
            # di disputarsi) va ripresa da capo: altrimenti il file esiste
            # gia', viene solo saltato, e i risultati non arrivano mai —
            # anche rilanciando lo script ogni giorno. Limitato agli eventi
            # disputati di recente: oltre la finestra assumiamo che i
            # risultati mancanti siano definitivi (es. evento cancellato,
            # come UFC 151), altrimenti li riproveremmo in eterno ogni giorno.
            data_ev = _data_evento(riga.get("data"))
            entro_finestra = riga["stato"] == "passato" and data_ev and (date.today() - data_ev) <= FINESTRA_RIPROVA_RISULTATI
            card_esistente = []
            if riga["stato"] == "programmato":
                # La card di un evento futuro cambia fino all'ultimo su
                # Wikipedia: incontri aggiunti/cancellati, divisione in
                # main/preliminary/early che arriva solo a card completa,
                # ordine dei bout che si assesta. Scaricata una volta sola
                # restava congelata alla prima versione (es. UFC 332 con
                # tutto sotto "Main card" e senza il main event) — quindi
                # si riprende sempre. Sono ~10-15 eventi, costa poco.
                try:
                    card_esistente = json.loads(out_file.read_text(encoding="utf-8"))
                except (json.JSONDecodeError, OSError):
                    card_esistente = []
                ricarica = True
            elif entro_finestra:
                try:
                    card_esistente = json.loads(out_file.read_text(encoding="utf-8"))
                except (json.JSONDecodeError, OSError):
                    card_esistente = []
                # "not card_esistente" copre anche il caso di una card
                # salvata vuota (pagina Wikipedia non ancora pronta al
                # momento dello scraping): senza, "[] and ..." e' sempre
                # falsy e quell'evento non verrebbe MAI piu' riprovato,
                # a differenza di uno con risultati solo parziali.
                if not card_esistente or any(not (b.get("metodo") or "").strip() for b in card_esistente):
                    ricarica = True
            if not ricarica:
                saltati += 1
                continue

        try:
            card = scarica_card_evento(riga["link"], usa_cache=not ricarica)
        except Exception as e:
            print(f"  [{i+1}/{len(con_link)}] ERRORE {riga['evento']}: {e}")
            continue

        if ricarica and not card and card_esistente:
            # Il tentativo di riscaricare non ha trovato nulla (probabile
            # intoppo temporaneo di rete/parsing, non un vero azzeramento
            # della card su Wikipedia): meglio tenere i risultati buoni
            # gia' salvati che sovrascriverli con un risultato vuoto.
            saltati += 1
            continue

        out_file.write_text(json.dumps(card, ensure_ascii=False), encoding="utf-8")
        if ricarica:
            aggiornati += 1
        else:
            fatti += 1
        if not card:
            vuoti += 1
        if (fatti + aggiornati) % 20 == 0:
            print(f"  [{i+1}/{len(con_link)}] fatti {fatti}, ultimo: {riga['evento']}")
        time.sleep(pausa)

    print(f"Card eventi: {fatti} scaricate ora, {aggiornati} riscaricate (eventi futuri o senza risultati) ({vuoti} vuote/non trovate), {saltati} gia' in cache.")


def genera_lottatori_extra(pausa=0.3):
    """Lottatori che compaiono in almeno una card evento ma non nel roster
    UFC attuale ne' tra le leggende (undercard di eventi passati, o un nome
    uscito dal roster su Wikipedia pur avendo appena combattuto — succede,
    verificato con Gilbert Burns) — senza una scheda propria non hanno ne'
    un link "Confronta" ne' una pagina di dettaglio (vedi commento in
    evento.js). Scrive comunque un JSON in docs/data/lottatori/<slug>.json
    (stesso formato/posizione dei lottatori del roster, cosi' lottatore.html
    e confronto.js non richiedono modifiche per leggerlo) piu' un indice
    leggero in docs/data/extra-lottatori.json (nome/slug/record/foto) che
    confronto.js ed evento.js caricano IN AGGIUNTA a roster.json. Restano
    fuori apposta dalla pagina "Database Lottatori": quella resta solo
    roster attuale + leggende, come descritto nel README."""
    roster_slugs = {r["slug"] for r in json.loads((WEB_DATA / "roster.json").read_text(encoding="utf-8"))}

    trovati = {}  # slug -> (nome, link, categoria)
    for path in sorted(WEB_DATA_EVENTI.glob("*.json")):
        card = json.loads(path.read_text(encoding="utf-8"))
        for b in card:
            for lato in ("fighter1", "fighter2"):
                link = b.get(f"{lato}_link")
                slug = _slug_da_link(link) if link else None
                if slug and slug not in roster_slugs and slug not in trovati:
                    trovati[slug] = (b.get(lato), link, b.get("categoria"))

    fatti, saltati = 0, 0
    for slug, (nome, link, categoria) in trovati.items():
        out_file = WEB_DATA_LOTTATORI / f"{slug}.json"
        if out_file.exists():
            saltati += 1
            continue
        try:
            dettaglio = scarica_dettaglio_lottatore(link)
        except Exception as e:
            print(f"  ERRORE {nome}: {e}")
            continue

        storico = dettaglio["storico"]
        out = {
            "nome": dettaglio["nome"] or nome,
            "link": link,
            "infobox": dettaglio["infobox"],
            "storico": _pulisci_per_json(storico) if not storico.empty else [],
            "ultimo_aggiornamento": date.today().isoformat(),
        }
        out_file.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
        fatti += 1
        if fatti % 50 == 0:
            print(f"  [{fatti}/{len(trovati)}] fatti, ultimo: {nome}")
        time.sleep(pausa)

    print(f"Lottatori extra: {fatti} scaricati ora, {saltati} gia' in cache. Candidati totali: {len(trovati)}")

    indice = []
    for slug, (nome, link, categoria) in trovati.items():
        path = WEB_DATA_LOTTATORI / f"{slug}.json"
        if not path.exists():
            continue
        indice.append({
            "slug": slug,
            "nome": nome,
            "link": link,
            "categoria": categoria,
            "record_mma": _record_da_storico_json(path),
            "foto": _foto_da_json(path),
            "eta": None,
            "campione_attuale": False,
            "ex_campione": False,
            "percentile_altezza": None,
            "percentile_reach": None,
        })
    (WEB_DATA / "extra-lottatori.json").write_text(json.dumps(indice, ensure_ascii=False), encoding="utf-8")
    print(f"extra-lottatori.json: {len(indice)} lottatori")


def genera_europa():
    for org, cfg in ORGANIZZAZIONI_EUROPA.items():
        roster = scarica_roster_organizzazione(cfg["roster_url"], f"{org}_roster") if cfg["roster_url"] else pd.DataFrame()
        if not roster.empty:
            roster = roster.assign(slug=roster["link"].apply(lambda l: _slug_da_link(l) if isinstance(l, str) else None))
            (WEB_DATA_EUROPA / f"{org}-roster.json").write_text(
                json.dumps(_pulisci_per_json(roster), ensure_ascii=False), encoding="utf-8"
            )
        print(f"{org}: {len(roster)} lottatori nel roster")

        eventi_anni = []
        for url_anno in cfg["anni_eventi"]:
            df_anno = scarica_eventi_organizzazione_anno(url_anno)
            if not df_anno.empty:
                eventi_anni.append(df_anno)
        eventi = pd.concat(eventi_anni, ignore_index=True) if eventi_anni else pd.DataFrame()
        if not eventi.empty:
            (WEB_DATA_EUROPA / f"{org}-eventi.json").write_text(
                json.dumps(_pulisci_per_json(eventi), ensure_ascii=False), encoding="utf-8"
            )
        print(f"{org}: {len(eventi)} eventi")

    aggiorna_risultati_europa()


def genera_classifiche(roster):
    """docs/data/classifiche.json: classifiche ufficiali UFC (uomini, donne,
    pound-for-pound) da ufc.com. Il sito UFC usa i suoi slug (es.
    "raul-rosas-jr"), non i nostri (derivati dal link Wikipedia): colleghiamo
    ogni nome del roster per confronto testuale, non per slug."""
    divisioni = scarica_classifiche()
    if not divisioni:
        print("[classifiche] ufc.com non raggiungibile (o Playwright/Chromium non disponibile): classifiche non aggiornate")
        return
    # r.get("slug") su un DataFrame pandas ritorna NaN (non None) quando la
    # cella e' vuota: senza il filtro isinstance, quel NaN finiva scritto
    # cosi' com'e' nel JSON ("slug": NaN) — non valido per JSON.parse nel
    # browser (Python lo accetta lo stesso, e' un'estensione non standard),
    # quindi fetchJSON falliva in silenzio su ranking.html e ovunque altro
    # leggesse questo file. Bug vero, trovato da Giovanni.
    per_nome = {
        _norm_nome(r.get("nome")): (r.get("slug") if isinstance(r.get("slug"), str) else None)
        for r in roster.to_dict("records") if r.get("nome")
    }

    def _con_slug(x):
        return {**x, "slug": per_nome.get(_norm_nome(x["nome"]))}

    out = []
    for d in divisioni:
        out.append({
            "tipo": d["tipo"], "categoria": d["categoria"],
            "campione": _con_slug(d["campione"]) if d["campione"] else None,
            "classifica": [_con_slug(x) for x in d["classifica"]],
        })
    (WEB_DATA / "classifiche.json").write_text(
        # allow_nan=False: se un NaN rispuntasse (bug diverso), meglio un
        # errore rumoroso qui che un JSON non valido pubblicato in silenzio.
        json.dumps({"generato_il": datetime.now().isoformat(), "divisioni": out}, ensure_ascii=False, allow_nan=False),
        encoding="utf-8",
    )
    con_slug = sum(x["slug"] is not None for d in out for x in d["classifica"]) + sum(1 for d in out if d["campione"] and d["campione"]["slug"])
    totale = sum(len(d["classifica"]) for d in out) + sum(1 for d in out if d["campione"])
    print(f"Classifiche UFC: {len(out)} divisioni, {con_slug}/{totale} lottatori collegati a una scheda del sito")


# Solo Cage Warriors e' coperta per davvero dall'API pubblica di ESPN.
# "ksw" esiste come voce in sports.core.api.espn.com/v2/sports/mma/leagues,
# ma con un solo evento indicizzato in tutto (dicembre 2024): comparire
# nell'elenco delle leghe non vuol dire avere i dati degli eventi, ed e'
# stato un errore di verifica scambiare l'una per l'altra. Oktagon non
# compare nemmeno nell'elenco. Stessa API dello scoreboard UFC (vedi
# ESPN_SCOREBOARD/evento_espn), solo con la lega nell'URL al posto di "ufc".
ESPN_LEGA_EUROPA = {"cagewarriors": "cage-warriors"}


def _risultati_espn_europa(lega, giorno):
    """Risultati (vincitore, round, tempo) dei bout di un evento europeo in
    quella data, dallo scoreboard ESPN — niente metodo (KO/Sub/Decisione)
    esplicito: l'API non lo espone a questo livello, solo round e clock."""
    import requests

    url = f"https://site.api.espn.com/apis/site/v2/sports/mma/{lega}/scoreboard"
    try:
        r = requests.get(url, params={"dates": giorno.strftime("%Y%m%d")}, timeout=20)
        r.raise_for_status()
        eventi = r.json().get("events") or []
    except Exception as errore:
        print(f"  [espn-europa] {lega} {giorno}: non raggiungibile ({errore})")
        return None
    if not eventi:
        return None
    risultati = []
    for c in eventi[0].get("competitions") or []:
        atleti = sorted(c.get("competitors") or [], key=lambda x: x.get("order", 9))
        if len(atleti) != 2:
            continue
        stato = (c.get("status") or {}).get("type") or {}
        if not stato.get("completed"):
            continue
        vincitore = next((i + 1 for i, a in enumerate(atleti) if a.get("winner")), None)
        risultati.append({
            "fighter1": (atleti[0].get("athlete") or {}).get("displayName"),
            "fighter2": (atleti[1].get("athlete") or {}).get("displayName"),
            "vincitore": vincitore,
            "categoria": (c.get("type") or {}).get("abbreviation") or "",
            "round": (c.get("status") or {}).get("period"),
            "tempo": (c.get("status") or {}).get("displayClock"),
        })
    return risultati or None


def aggiorna_risultati_europa():
    """Aggiunge ev['risultati'] agli eventi passati di Cage Warriors e KSW,
    presi dall'API ESPN — non tocca gli eventi che ce l'hanno gia' (evita di
    richiamare ESPN ogni run per gli stessi ~60 eventi storici)."""
    oggi = date.today()
    for org, lega in ESPN_LEGA_EUROPA.items():
        file = WEB_DATA_EUROPA / f"{org}-eventi.json"
        try:
            eventi = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        aggiornati = 0
        for ev in eventi:
            if ev.get("risultati"):
                continue
            # KSW usa il mese per esteso ("January 25, 2025"), Cage Warriors
            # abbreviato ("Mar 8, 2025"): a differenza di eventi.json (UFC,
            # sempre abbreviato) qui il formato non e' uniforme tra org.
            giorno = None
            for formato in ("%b %d, %Y", "%B %d, %Y"):
                try:
                    giorno = datetime.strptime(ev["data"], formato).date()
                    break
                except (KeyError, ValueError):
                    continue
            if not giorno or giorno >= oggi:
                continue
            risultati = _risultati_espn_europa(lega, giorno)
            if risultati:
                ev["risultati"] = risultati
                aggiornati += 1
        if aggiornati:
            file.write_text(json.dumps(eventi, ensure_ascii=False), encoding="utf-8")
        print(f"{org}: {aggiornati} eventi con risultati aggiunti da ESPN")



# ---------- Dati per i giochi (Chi e'?, Piu' o meno) ----------
# Un file unico e leggero con solo i campi che servono ai giochi, invece di
# far scaricare al browser centinaia di schede. Il paese e' quello di
# nascita (il campo Nationality di Wikipedia manca in 3 schede su 4).

_PAESI_IT = {
    "U.S.": ("Stati Uniti", "🇺🇸"), "United States": ("Stati Uniti", "🇺🇸"), "United States of America": ("Stati Uniti", "🇺🇸"),
    "Brazil": ("Brasile", "🇧🇷"), "Russia": ("Russia", "🇷🇺"), "Soviet Union": ("Russia/URSS", "🇷🇺"),
    "China": ("Cina", "🇨🇳"), "Poland": ("Polonia", "🇵🇱"), "Mexico": ("Messico", "🇲🇽"), "México": ("Messico", "🇲🇽"),
    "England": ("Regno Unito", "🇬🇧"), "Scotland": ("Regno Unito", "🇬🇧"), "Wales": ("Regno Unito", "🇬🇧"),
    "Australia": ("Australia", "🇦🇺"), "South Australia": ("Australia", "🇦🇺"), "Canada": ("Canada", "🇨🇦"),
    "France": ("Francia", "🇫🇷"), "New Zealand": ("Nuova Zelanda", "🇳🇿"), "Japan": ("Giappone", "🇯🇵"),
    "Nigeria": ("Nigeria", "🇳🇬"), "Argentina": ("Argentina", "🇦🇷"), "Uzbekistan": ("Uzbekistan", "🇺🇿"),
    "South Korea": ("Corea del Sud", "🇰🇷"), "FR Yugoslavia": ("Jugoslavia", "🏳️"), "SFR Yugoslavia": ("Jugoslavia", "🏳️"),
    "Germany": ("Germania", "🇩🇪"), "West Germany": ("Germania", "🇩🇪"), "Iran": ("Iran", "🇮🇷"), "Slovakia": ("Slovacchia", "🇸🇰"),
    "Kyrgyzstan": ("Kirghizistan", "🇰🇬"), "Switzerland": ("Svizzera", "🇨🇭"), "Moldova": ("Moldavia", "🇲🇩"),
    "Ukraine": ("Ucraina", "🇺🇦"), "Netherlands": ("Paesi Bassi", "🇳🇱"), "South Africa": ("Sudafrica", "🇿🇦"),
    "Ireland": ("Irlanda", "🇮🇪"), "Jamaica": ("Giamaica", "🇯🇲"), "Ecuador": ("Ecuador", "🇪🇨"), "Kazakhstan": ("Kazakistan", "🇰🇿"),
    "India": ("India", "🇮🇳"), "Tajikistan": ("Tagikistan", "🇹🇯"), "Bosnia and Herzegovina": ("Bosnia", "🇧🇦"),
    "Austria": ("Austria", "🇦🇹"), "Dominican Republic": ("Rep. Dominicana", "🇩🇴"), "Cuba": ("Cuba", "🇨🇺"),
    "Portugal": ("Portogallo", "🇵🇹"), "Croatia": ("Croazia", "🇭🇷"), "Czechoslovakia": ("Cechia/Slovacchia", "🇨🇿"),
    "Lithuania": ("Lituania", "🇱🇹"), "Turkey": ("Turchia", "🇹🇷"), "Italy": ("Italia", "🇮🇹"), "Cameroon": ("Camerun", "🇨🇲"),
    "Iceland": ("Islanda", "🇮🇸"), "Denmark": ("Danimarca", "🇩🇰"), "Sweden": ("Svezia", "🇸🇪"), "Spain": ("Spagna", "🇪🇸"),
    "Chile": ("Cile", "🇨🇱"), "Peru": ("Perù", "🇵🇪"), "Georgia": ("Georgia", "🇬🇪"), "Morocco": ("Marocco", "🇲🇦"),
    "Armenia": ("Armenia", "🇦🇲"), "Uganda": ("Uganda", "🇺🇬"), "Philippines": ("Filippine", "🇵🇭"), "Guinea": ("Guinea", "🇬🇳"),
    "Afghanistan": ("Afghanistan", "🇦🇫"), "Iraq": ("Iraq", "🇮🇶"), "Angola": ("Angola", "🇦🇴"), "Myanmar": ("Myanmar", "🇲🇲"),
    "Panama": ("Panama", "🇵🇦"), "Venezuela": ("Venezuela", "🇻🇪"), "Thailand": ("Thailandia", "🇹🇭"), "Cyprus": ("Cipro", "🇨🇾"),
}


def _paese_nascita(infobox):
    nato = re.sub(r"\[.*?\]|\(.*?\)", "", infobox.get("Born") or "").strip()
    if "," not in nato:
        return None, None
    return _PAESI_IT.get(nato.split(",")[-1].strip(), (None, None))


def _paese_giochi(ib):
    """Nazionalita' prima del luogo di nascita: Topuria e' nato in Germania ma e'
    georgiano (e spagnolo). Il luogo di nascita resta per chi non ha il campo."""
    from build_griglia import NAZIONALITA, BANDIERE

    naz = (ib.get("Nationality") or "").strip()
    if naz in BANDIERE:  # schede ESPN: nazionalita' gia' in italiano ("Stati Uniti")
        return naz, BANDIERE[naz]
    for parola in re.findall(r"[A-Z][a-z]+", naz):
        if parola in NAZIONALITA:
            nome = NAZIONALITA[parola]
            return nome, BANDIERE.get(nome, "🏳️")
    return _paese_nascita(ib)


def _intero(v):
    try:
        return int(str(v).strip().split()[0])
    except (ValueError, IndexError, TypeError):
        return None


def _categoria_giochi(cat):
    """'Women's flyweights (125 lb, 56 kg)' -> ('Mosca', 'F')."""
    nomi = {
        "heavyweights": "Massimi", "light heavyweights": "Mediomassimi", "middleweights": "Medi",
        "welterweights": "Welter", "lightweights": "Leggeri", "featherweights": "Piuma",
        "bantamweights": "Gallo", "flyweights": "Mosca", "strawweights": "Paglia",
    }
    base = re.sub(r"\s*\(.*", "", cat or "").lower()
    genere = "F" if base.startswith("women's") else "M"
    base = base.replace("women's ", "")
    return nomi.get(base), genere


def genera_dati_giochi():
    roster = json.loads((WEB_DATA / "roster.json").read_text(encoding="utf-8"))
    out = []
    for r in roster:
        cat, genere = _categoria_giochi(r.get("categoria"))
        if not r.get("slug") or not cat:
            continue  # leggende e liste speciali (recent signings...) senza categoria di peso
        path = WEB_DATA_LOTTATORI / f"{r['slug']}.json"
        if not path.exists():
            continue
        scheda = json.loads(path.read_text(encoding="utf-8"))
        ib = scheda.get("infobox", {})
        # Ultimi 5 incontri come indizi per "Chi e'?": esito, avversario, metodo.
        esiti = {"win": "V", "loss": "S", "draw": "P", "nc": "NC"}
        ultimi = [
            [esiti.get(str(f.get("res.", "")).strip().lower(), "?"), f.get("opponent") or "", (f.get("method") or "").split("(")[0].strip(), f.get("event") or ""]
            for f in (scheda.get("storico") or [])[:5]
        ]
        paese, bandiera = _paese_giochi(ib)
        # Il record viene dal roster (record_mma, "28–14 (1 NC)"): nell'infobox
        # Wins/Losses a volte mescolano pugilato e MMA (Derrick Lewis: 1-14).
        m = re.match(r"\s*(\d+)\D+(\d+)", r.get("record_mma") or "")
        if not m:
            continue
        vinte, perse = int(m.group(1)), int(m.group(2))
        # Vittorie per KO/sottomissione contate dallo storico incontri: i
        # campi "By knockout"/"By submission" dell'infobox sono spesso
        # indietro rispetto al record (Makhachev: 1+13+11 su 29 vittorie).
        vittorie = [str(f.get("method") or "").lower() for f in (scheda.get("storico") or []) if str(f.get("res.", "")).strip().lower() == "win"]
        if vittorie and abs(len(vittorie) - vinte) <= 1:
            ko = sum(1 for m in vittorie if m.startswith(("ko", "tko")))
            sub = sum(1 for m in vittorie if m.startswith(("submission", "technical submission")))
        else:
            ko = sub = None
        out.append({
            "n": r["nome"], "s": r["slug"], "c": cat, "g": genere,
            "p": paese, "b": bandiera,
            "e": _intero(r.get("eta")),
            "h": r.get("altezza_cm"), "r": r.get("reach_cm"),
            "v": vinte, "l": perse, "ko": ko, "sub": sub,
            "f": r.get("foto"), "ch": bool(r.get("campione_attuale")), "u": ultimi,
        })
    (WEB_DATA / "giochi.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Dati giochi: {len(out)} lottatori ({sum(1 for x in out if x['p'])} con paese)")

# ---------------------------------------------------------------------------
# ESPN: card e orari ufficiali degli eventi in arrivo.
# Wikipedia resta indietro sulle sostituzioni e non ha gli orari (Rosas Jr.
# vs Barcelos: due incontri cambiati, main card e preliminari invertiti,
# orari sbagliati di due ore). L'API pubblica di ESPN ha la card aggiornata
# e l'orario d'inizio di ogni incontro: i gruppi con lo stesso orario sono
# le sezioni (early prelims, preliminari, main card).
ESPN_SCOREBOARD = "https://site.api.espn.com/apis/site/v2/sports/mma/ufc/scoreboard"
ESPN_GIORNI_AVANTI = 30


def _norm_nome(t):
    import unicodedata
    t = unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]", "", t)


def evento_espn(giorno):
    """Card ESPN dell'evento UFC di quel giorno: {"sezioni": [(nome, inizio_utc, [incontri])]} o None."""
    import requests
    from datetime import datetime, timezone

    try:
        r = requests.get(ESPN_SCOREBOARD, params={"dates": giorno.strftime("%Y%m%d")}, timeout=20)
        r.raise_for_status()
        eventi = r.json().get("events") or []
    except Exception as errore:
        print(f"  [espn] {giorno}: non raggiungibile ({errore})")
        return None
    if not eventi:
        return None
    incontri = []
    for c in eventi[0].get("competitions") or []:
        try:
            inizio = datetime.strptime(c["date"], "%Y-%m-%dT%H:%MZ").replace(tzinfo=timezone.utc)
        except (KeyError, ValueError):
            continue
        atleti = sorted(c.get("competitors") or [], key=lambda x: x.get("order", 9))
        if len(atleti) != 2:
            continue
        cat = (c.get("type") or {}).get("abbreviation") or ""
        cat = re.sub(r"^W\s+", "Women's ", cat)
        incontri.append({"inizio": inizio, "categoria": cat, "nomi": [a["athlete"]["displayName"] for a in atleti]})
    if not incontri:
        return None
    orari = sorted({x["inizio"] for x in incontri})
    nomi_sezioni = {1: ["Main card"], 2: ["Preliminary card", "Main card"], 3: ["Early preliminary card", "Preliminary card", "Main card"]}
    nomi = nomi_sezioni.get(len(orari)) or (["Early preliminary card"] * (len(orari) - 2) + ["Preliminary card", "Main card"])
    sezioni = []
    for nome, ora in zip(nomi, orari):
        # ESPN elenca dal primo incontro all'ultimo: il sito vuole il main event in cima
        gruppo = [x for x in incontri if x["inizio"] == ora][::-1]
        sezioni.append((nome, ora, gruppo))
    return {"sezioni": sezioni}


def aggiorna_da_espn():
    """Per gli eventi programmati dei prossimi ESPN_GIORNI_AVANTI giorni sostituisce
    card e orari con quelli di ESPN. I link Wikipedia dei lottatori si
    recuperano dalla card vecchia e dal roster."""
    from datetime import date as _date
    from zoneinfo import ZoneInfo

    eventi = json.loads((WEB_DATA / "eventi.json").read_text(encoding="utf-8"))
    roster = json.loads((WEB_DATA / "roster.json").read_text(encoding="utf-8"))
    link_noti = {_norm_nome(r.get("nome")): r.get("link") for r in roster if r.get("nome")}
    oggi = _date.today()
    aggiornati = 0
    for ev in eventi:
        if ev.get("stato") != "programmato" or not ev.get("link"):
            continue
        giorno = _data_evento(ev.get("data"))
        if not giorno or not (oggi <= giorno <= oggi + timedelta(days=ESPN_GIORNI_AVANTI)):
            continue
        dati = evento_espn(giorno)
        if not dati:
            continue
        file = WEB_DATA_EVENTI / f"{_slug_da_link(ev['link'])}.json"
        try:
            vecchia = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            vecchia = []
        for b in vecchia:
            for k in ("fighter1", "fighter2"):
                if b.get(k) and b.get(k + "_link"):
                    link_noti.setdefault(_norm_nome(b[k]), b[k + "_link"])
        n_espn = sum(len(g) for _, _, g in dati["sezioni"])
        # a settimane dall'evento ESPN puo' avere solo 2-3 incontri: la card
        # di Wikipedia, piu' completa, resta finche' ESPN non la raggiunge
        usa_card = n_espn >= len(vecchia) or (giorno - oggi).days <= 8
        usa_orari = usa_card or len(dati["sezioni"]) >= 2
        if not usa_card and not usa_orari:
            continue
        card = []
        for sezione, _, gruppo in reversed(dati["sezioni"]):  # main card in cima, come su Wikipedia
            for x in gruppo:
                n1, n2 = x["nomi"]
                card.append({
                    "sezione": sezione, "categoria": x["categoria"],
                    "fighter1": n1, "fighter1_link": link_noti.get(_norm_nome(n1)),
                    "fighter2": n2, "fighter2_link": link_noti.get(_norm_nome(n2)),
                    "metodo": "", "round": "", "tempo": "", "note": "", "fonte": "ESPN",
                })
        if usa_card:
            file.write_text(json.dumps(card, ensure_ascii=False), encoding="utf-8")
        fuso_sede = ZoneInfo((ev.get("orari") or {}).get("fuso_sede") or fuso_da_luogo(ev.get("luogo")) or "America/New_York")
        italia = ZoneInfo("Europe/Rome")
        orari = {"fuso_sede": str(fuso_sede), "indicativo": False, "fonte": "ESPN", "early_prelims": None, "prelims": None, "main_card": None}
        chiavi = {"Early preliminary card": "early_prelims", "Preliminary card": "prelims", "Main card": "main_card"}
        for sezione, ora, _ in dati["sezioni"]:
            locale, ita = ora.astimezone(fuso_sede), ora.astimezone(italia)
            orari[chiavi[sezione]] = {"locale": locale.strftime("%H:%M"), "italia": ita.strftime("%H:%M"), "giorno_dopo": ita.date() != locale.date(), "giorno_it": GIORNI_IT[ita.weekday()]}
        ev["orari"] = orari
        aggiornati += 1
        print(f"  [espn] {ev['evento']}: " + (f"card ESPN ({n_espn} incontri)" if usa_card else f"card Wikipedia ({len(vecchia)}), solo orari ESPN") + ", " + ", ".join(f"{k} {v['italia']}" for k, v in orari.items() if isinstance(v, dict)))
    (WEB_DATA / "eventi.json").write_text(json.dumps(eventi, ensure_ascii=False), encoding="utf-8")
    print(f"ESPN: {aggiornati} eventi aggiornati con card e orari ufficiali")


if __name__ == "__main__":
    roster = genera_roster_e_eventi()
    genera_dettagli_lottatori(roster)
    applica_correzioni_fisico()
    scrivi_roster_json(roster)
    genera_classifiche(roster)

    eventi = pd.read_json(WEB_DATA / "eventi.json")
    genera_card_eventi(eventi)
    aggiorna_da_espn()  # dopo Wikipedia: per gli eventi in arrivo vince ESPN
    genera_lottatori_extra()
    allinea_record.allinea()  # prima dei giochi, che usano il record del roster
    genera_dati_giochi()
    try:
        import build_europa_incontri
        build_europa_incontri.main()  # card degli eventi europei (KSW, Oktagon, Cage Warriors)
    except Exception as errore:  # non deve fermare l'aggiornamento di tutto il resto
        print(f"  [europa-incontri] saltato: {errore}")
