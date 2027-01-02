// Pagina di un evento: orari in Italia, card con confronto, risultati.
// Stile in css/home.css (comune alla home) e css/evento.css.
import { fetchJSON, renderChrome, slugDaLink, impostaMetaPagina, traccia } from "./common.js?v=202701020211";
import { esc, peso, data, inizio, pulito, chiaveNome, cercaAtleta, confronto, conto, ritratto } from "./home-dati.js?v=202701020211";
import { storico, aggiornaRecord, monta } from "./come-finisce.js?v=202701020211";

renderChrome("eventi");
const $ = (s, r = document) => r.querySelector(s);
const ORA = 36e5;

async function riassuntoWikipedia(link) {
  // Non abbiamo scaricato il testo di tutti gli 806 eventi in fase di
  // build (troppo pesante) — qui, solo quando l'utente apre la scheda di
  // QUESTO singolo evento, chiediamo un riassunto alla API pubblica REST
  // di Wikipedia (supporta CORS, pensata apposta per essere richiamata da
  // pagine come questa) cosi' il contenuto resta dentro la nostra pagina
  // invece di mandare l'utente via.
  const titolo = link.split("/wiki/")[1];
  if (!titolo) return null;
  try {
    const res = await fetch(`https://en.wikipedia.org/api/rest_v1/page/summary/${titolo}`);
    if (!res.ok) return null;
    return res.json();
  } catch {
    return null;
  }
}

async function traduciInItaliano(testo) {
  // Stesso endpoint gratuito di Google Traduttore gia' usato in
  // build_news.py come rete di sicurezza quando Gemini non traduce: qui
  // e' l'unica opzione, il riassunto arriva al volo nel browser, non in
  // fase di build. Se fallisce (rete, limite), resta l'inglese originale.
  try {
    const res = await fetch(
      `https://translate.googleapis.com/translate_a/single?client=gtx&sl=en&tl=it&dt=t&q=${encodeURIComponent(testo)}`
    );
    if (!res.ok) return null;
    const frasi = (await res.json())[0];
    return frasi.map((f) => f[0]).join("");
  } catch {
    return null;
  }
}

// Chiave tipo|categoria|nome per l'indice delle classifiche: "Women's X" /
// "Women's X" (apostrofo tipografico incluso) e' "donne", il resto "uomini" —
// stesse categorie (senza il prefisso) usate in classifiche.json.
function chiaveClassifica(categoriaBout, nome) {
  const c = (categoriaBout || "").trim();
  const donne = /^women[''’]?s\s+/i.test(c);
  const cat = c.replace(/^women[''’]?s\s+/i, "").toLowerCase();
  return `${donne ? "donne" : "uomini"}|${cat}|${chiaveNome(nome)}`;
}

function indiceClassifiche(classifiche) {
  const idx = new Map();
  for (const div of classifiche?.divisioni || []) {
    if (!div.categoria) continue; // pound-for-pound: non e' una categoria di peso
    const cat = div.categoria.toLowerCase();
    if (div.campione) idx.set(`${div.tipo}|${cat}|${chiaveNome(div.campione.nome)}`, "C");
    for (const x of div.classifica || []) idx.set(`${div.tipo}|${cat}|${chiaveNome(x.nome)}`, x.pos);
  }
  return idx;
}

// Schede degli incontri gia' disputati (docs/incontro/): data/incontri.json
// elenca gli indirizzi che esistono. Lo slug si costruisce come in
// slug_testo() di build_static.py.
let SCHEDE_INCONTRI = new Set();
let SLUG_EVENTO = "";

function slugTesto(t) {
  return String(t || "").normalize("NFKD").replace(/[^\x00-\x7f]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "");
}

function nomePulito(n) {
  return String(n || "").replace(/\s*\((?:c|ic)\)\s*$/, "").trim();
}

function schedaIncontro(b) {
  const s = `${SLUG_EVENTO}-${slugTesto(nomePulito(b.fighter1))}-vs-${slugTesto(nomePulito(b.fighter2))}`;
  return SCHEDE_INCONTRI.has(s) ? `incontro/${s}.html` : null;
}

// ---- esiti in italiano. Un dettaglio che non so tradurre non si mostra.
const METODI = [["technical submission", "Sottomissione tecnica"], ["verbal submission", "Resa verbale"], ["submission", "Sottomissione"], ["technical decision", "Decisione tecnica"], ["decision", "Decisione"], ["disqualification", "Squalifica"], ["dq", "Squalifica"], ["tko", "TKO"], ["ko", "KO"], ["draw", "Pareggio"], ["no contest", "No contest"], ["finish", "Prima del limite"], ["pareggio", "Nessun vincitore"]];
const DETTAGLI = { unanimous: "unanime", split: "non unanime", majority: "a maggioranza", punches: "pugni", punch: "pugno", elbows: "gomitate", elbow: "gomitata", knee: "ginocchiata", knees: "ginocchiate", "flying knee": "ginocchiata volante", kick: "calcio", "head kick": "calcio alla testa", "body kick": "calcio al corpo", "leg kicks": "calci alle gambe", "spinning back kick": "calcio girato", "spinning wheel kick": "calcio girato", "spinning back elbow": "gomitata girata", "knee to the body": "ginocchiata al corpo", strikes: "colpi", slam: "proiezione", cut: "taglio", retirement: "ritiro", "doctor stoppage": "stop del medico", "corner stoppage": "stop dell'angolo", "knee injury": "infortunio al ginocchio", "leg injury": "infortunio alla gamba", "submission to punches": "resa ai pugni", "submission to strikes": "resa ai colpi", "rear-naked choke": "strangolamento da dietro", "guillotine choke": "ghigliottina", "triangle choke": "triangolo", "arm-triangle choke": "triangolo di braccia", "anaconda choke": "anaconda", "d'arce choke": "D'Arce", "brabo choke": "D'Arce", "ninja choke": "ninja choke", armbar: "leva al braccio", "triangle armbar": "leva al braccio dal triangolo", armlock: "leva al braccio", kimura: "kimura", americana: "americana", kneebar: "leva al ginocchio", "heel hook": "heel hook", overturned: "verdetto annullato", "accidental eye poke": "dito nell'occhio involontario" };
const CARTELLINI = /\s*\((\d+[–-]\d+(?:,\s*\d+[–-]\d+)*)\)\s*$/;
const senzaVincitore = (m) => /draw|no contest|pareggio/i.test(m);
function esito(b) {
  const grezzo = String(b.metodo || "").trim(), m = grezzo.replace(CARTELLINI, ""), basso = m.toLowerCase();
  const nome = METODI.find(([en]) => basso.startsWith(en))?.[1] || m.replace(/\s*\(.*$/, "");
  const parti = (/\(([^)]*)\)/.exec(basso)?.[1] || "").replace(/’/g, "'").split(" and ").map((x) => DETTAGLI[x.trim()]);
  const come = parti.every(Boolean) ? (/^Decisione|^Pareggio/.test(nome) ? ` ${parti[0]}` : ` (${parti.join(" e ")})`) : "";
  const aiPunti = /^(Decisione|Pareggio)/.test(nome);
  const quando = aiPunti || !b.round ? "" : `, round ${b.round}${b.tempo ? `, ${b.tempo}` : ""}`;
  return { testo: nome + come + quando, cartellini: CARTELLINI.exec(grezzo)?.[1].replace(/,\s*/g, ", ") || "" };
}

// Se i dati del sito non hanno ancora il risultato (l'aggiornamento
// programmato puo' ritardare di ore), li prende da ESPN nel browser: chi ha
// vinto, round e tempo. Il metodo preciso (KO, sottomissione...) arriva piu'
// tardi con l'aggiornamento dei dati; qui si distingue solo ai punti / prima
// del limite. Se ESPN non risponde la pagina resta com'e'.
const ESPN_SCOREBOARD_EVENTO = "https://site.api.espn.com/apis/site/v2/sports/mma/ufc/scoreboard";

async function conRisultatiEspn(card, ev) {
  if (!card.some((b) => !(b.metodo || "").trim())) return card;
  const giorno = new Date(`${ev.data} 12:00 UTC`);
  if (Number.isNaN(giorno.getTime()) || giorno.getTime() > Date.now() + 86400000 || Date.now() - giorno.getTime() > 5 * 86400000) return card;
  try {
    const d = `${giorno.getUTCFullYear()}${String(giorno.getUTCMonth() + 1).padStart(2, "0")}${String(giorno.getUTCDate()).padStart(2, "0")}`;
    const r = await fetch(`${ESPN_SCOREBOARD_EVENTO}?dates=${d}`, { signal: AbortSignal.timeout(6000) });
    if (!r.ok) return card;
    const evEspn = ((await r.json()).events || [])[0];
    if (!evEspn) return card;
    const finiti = new Map();
    const inCorso = new Set(); // incontri che ESPN dice in corso adesso (o in ingresso)
    for (const c of evEspn.competitions || []) {
      const atleti = c.competitors || [];
      if (atleti.length !== 2) continue;
      const chiave = atleti.map((a) => chiaveNome(a.athlete?.displayName)).sort().join("|");
      const stato = c.status?.type?.state;
      if (stato === "in") { inCorso.add(chiave); continue; }
      if (stato !== "post") continue;
      const vincitore = atleti.find((a) => a.winner);
      // finito senza vincitore: pareggio o no contest (ESPN non dice quale dei due)
      if (!vincitore) { finiti.set(chiave, { senzaVincitore: true, round: String(c.status.period), tempo: c.status.displayClock }); continue; }
      const periodi = c.format?.regulation?.periods || 3;
      const alLimite = c.status.period === periodi && ["5:00", "0:00"].includes(c.status.displayClock);
      // "5:00" prima dell'ultimo round e' un ritiro a fine round (es. angolo o medico): resta com'e'
      finiti.set(chiave, { vincitore: chiaveNome(vincitore.athlete.displayName), metodo: alLimite ? "Decision" : "Finish", round: String(c.status.period), tempo: c.status.displayClock });
    }
    return card.map((b) => {
      if ((b.metodo || "").trim()) return b;
      const k = [chiaveNome(b.fighter1), chiaveNome(b.fighter2)].sort().join("|");
      if (inCorso.has(k)) return { ...b, inCorso: true };
      const x = finiti.get(k);
      if (!x) return b;
      if (x.senzaVincitore) return { ...b, metodo: "Pareggio o no contest (nessun vincitore indicato da ESPN)", round: x.round, tempo: x.tempo };
      const scambia = chiaveNome(b.fighter1) !== x.vincitore;
      return {
        ...b,
        ...(scambia ? { fighter1: b.fighter2, fighter2: b.fighter1, fighter1_link: b.fighter2_link, fighter2_link: b.fighter1_link } : {}),
        metodo: x.metodo, round: x.round, tempo: x.tempo,
      };
    });
  } catch {
    return card;
  }
}


const minuscolo = (s) => String(s || "").toLowerCase();
const FASI = [["main", "main_card", "Main card"], ["prelims", "prelims", "Preliminari"], ["early", "early_prelims", "Early prelims"]];
// "Main" vale per ogni etichetta che non sia preliminary/early: dal 2026 Wikipedia
// scrive anche "Fight card (Paramount+)".
const faseDi = (b) => { const s = minuscolo(b.sezione); return s.startsWith("early") ? "early" : s.startsWith("preliminary") ? "prelims" : "main"; };

function titolo(nome) {
  const [, prima, dopo] = /^([^:]+):\s*(.+)$/.exec(nome) || [];
  return dopo ? `<h1 class="notranslate" translate="no"><span>${esc(prima)}<i>: </i></span>${esc(dopo)}</h1>` : `<h1 class="notranslate" translate="no">${esc(nome)}</h1>`;
}

async function init() {
  const slug = new URLSearchParams(location.search).get("slug") || document.body.dataset.slug;
  const out = $("#scheda-evento");
  const avviso = (t) => { out.innerHTML = `<div class="eh"><h1>${t}</h1></div><a class="piu" href="eventi.html">Torna al calendario</a>`; };
  if (!slug) return avviso("Quale evento cerchi?");
  const eventi = await fetchJSON("data/eventi.json");
  const ev = eventi.find((e) => slugDaLink(e.link) === slug);
  if (!ev) return avviso("Evento non trovato");

  traccia("Scheda evento", { evento: slug });
  const luogo = [ev.sede, ev.luogo].filter(Boolean).join(", ").replace(/\s+,/g, ",").replace(/U\.S\.$/, "USA");
  const citta = (ev.luogo || "").split(",")[0].trim();
  const giorno = new Date(ev.data), conGiorno = !isNaN(giorno) && /,/.test(ev.data);
  impostaMetaPagina({
    titolo: `${ev.evento} — MMA Oggi`,
    canonical: `https://mmaoggi.it/evento/${slug}.html`,
    descrizione: `${ev.evento}${luogo ? ` — ${luogo}` : ""}. Data, card completa e risultati su MMA Oggi.`,
    jsonLd: {
      "@context": "https://schema.org", "@type": "SportsEvent", name: ev.evento,
      startDate: conGiorno ? `${giorno.getFullYear()}-${String(giorno.getMonth() + 1).padStart(2, "0")}-${String(giorno.getDate()).padStart(2, "0")}` : undefined,
      location: luogo ? { "@type": "Place", name: luogo } : undefined,
      url: `https://mmaoggi.it/evento/${slug}.html`, sport: "Mixed Martial Arts",
    },
  });

  const [base, roster, extra, classifiche, schede] = await Promise.all([
    fetchJSON(`data/eventi/${slug}.json`).catch(() => []), fetchJSON("data/roster.json").catch(() => []),
    fetchJSON("data/extra-lottatori.json").catch(() => []), fetchJSON("data/classifiche.json").catch(() => null),
    fetchJSON("data/incontri.json").catch(() => []),
  ]);
  SLUG_EVENTO = slug; SCHEDE_INCONTRI = new Set(schede);
  const idx = indiceClassifiche(classifiche), atleta = cercaAtleta([...roster, ...extra]), nelRoster = new Set(roster.map((r) => r.slug));
  const pagina = (x) => nelRoster.has(x.slug) ? `lottatore/${x.slug}.html` : `lottatore.html?slug=${x.slug}`;
  const passato = ev.stato === "passato";
  const orari = FASI.map(([fase, chiave]) => [fase, inizio(ev, chiave), ev.orari?.[chiave]]).filter((x) => x[1]);
  const primo = orari.length ? Math.min(...orari.map((x) => x[1])) : null, ultimo = orari.length ? Math.max(...orari.map((x) => x[1])) : null;
  const inDiretta = () => !passato && primo && Date.now() > primo - ORA / 6 && Date.now() < ultimo + 5 * ORA;

  // un incontro = riga dei dati + i due atleti; gli oggetti restano gli stessi tra un aggiornamento e l'altro
  const noti = new Map();
  const prendi = (nome, link) => { const k = chiaveNome(nome); if (!noti.has(k)) noti.set(k, atleta(nome, link)); return noti.get(k); };
  const prepara = (card) => card.map((b) => ({ b, chiave: [chiaveNome(b.fighter1), chiaveNome(b.fighter2)].sort().join("|"), fase: faseDi(b), peso: peso(b.categoria).replace("Catchweight", "Peso concordato"), a: prendi(b.fighter1, b.fighter1_link), z: prendi(b.fighter2, b.fighter2_link) }));
  let card = prepara(await conRisultatiEspn(base, ev)), aperto = null;
  const main = () => card[0];
  const finito = (m) => Boolean((m.b.metodo || "").trim());

  const testa = () => {
    const quando = passato || !primo
      ? (conGiorno ? giorno.toLocaleDateString("it-IT", { weekday: "long", day: "numeric", month: "long", year: "numeric" }) : ev.data || "")
      : `${data(primo, { weekday: "long", day: "numeric", month: "long" })}, dalle ${data(primo, { hour: "2-digit", minute: "2-digit" })}`;
    const pubblico = /^\d/.test(ev.spettatori || "") ? `<br>${esc(ev.spettatori.replace(/,/g, "."))} spettatori` : "";
    return `<header class="eh">${titolo(ev.evento)}<p><strong>${esc(quando)}</strong>${luogo ? `<br>${esc(luogo)}` : ""}${pubblico}</p></header>`;
  };
  const apertura = () => {
    const m = main(); if (!m) return "";
    const fa = ritratto(m.a, "", true), fb = ritratto(m.z, "", true), volti = fa || fb ? `<div class="vl${finito(m) && !senzaVincitore(m.b.metodo) ? " vinto" : ""}"><span>${fa}</span><span>${fb}</span></div>` : "";
    if (finito(m)) {
      const e = esito(m.b), pari = senzaVincitore(m.b.metodo);
      return `${volti}<div class="es"><p class="d">${esc(m.a.nome)} <em>${pari ? "e" : "batte"}</em> ${esc(m.z.nome)}</p><p>${esc(e.testo)}</p></div>`;
    }
    if (passato) return volti;
    const corre = inDiretta();
    return `${volti}${corre ? `<div class="cd dir">In diretta adesso</div>` : primo && primo > Date.now() ? `<div class="conto cd" role="timer" aria-label="Tempo all'inizio"><span><b></b>giorni</span><span><b></b>ore</span><span><b></b>min</span><span><b></b>sec</span></div>` : ""}`;
  };
  const tempi = () => {
    const quante = (f) => card.filter((m) => m.fase === f).length, n = (k) => `${k} ${k === 1 ? "incontro" : "incontri"}`;
    const voci = FASI.filter(([f]) => quante(f)).map(([f, , nome]) => ({ f, nome, o: passato ? null : orari.find((x) => x[0] === f) })).sort((x, y) => (x.o?.[1] || 0) - (y.o?.[1] || 0));
    if (!voci.length || (voci.length < 2 && !voci[0].o)) return "";
    return `<div class="tp${voci[0].o ? "" : " corto"}">${voci.map((v) => `<button data-vai="${v.f}">${v.o ? `<b>${data(v.o[1], { hour: "2-digit", minute: "2-digit" })}</b>` : ""}<span><strong>${v.nome}</strong><small>${v.o ? `${data(v.o[1], { weekday: "long" })}, ` : ""}${n(quante(v.f))}</small></span></button>`).join("")}</div>${!passato && orari.length ? `<p class="cn">Orari italiani${ev.orari.indicativo ? ", ancora indicativi" : ""}. ${citta && orari[0][2].locale ? `A ${esc(citta)} la main card parte alle ${esc((orari.find((x) => x[0] === "main") || orari[0])[2].locale)}.` : ""}</p>` : ""}`;
  };
  const bilancio = () => {
    if (card.length < 4 || !card.every(finito)) return "";
    const c = (re) => card.filter((m) => re.test(m.b.metodo.trim())).length, ko = c(/^t?ko/i), sub = c(/^(technical |verbal )?submission/i), dec = c(/^(technical )?decision/i);
    const voci = [[ko, "KO o TKO"], [sub, sub === 1 ? "sottomissione" : "sottomissioni"], [dec, dec === 1 ? "decisione" : "decisioni"], [card.length - ko - sub - dec, "altro"]].filter((x) => x[0]);
    return `<section><h2>Com'è andata</h2><div class="bl">${voci.map(([n, t]) => `<p><b>${n}</b>${t}</p>`).join("")}</div></section>`;
  };

  const classifica = (m, x) => { if (!classifiche || passato) return ""; const p = idx.get(chiaveClassifica(m.b.categoria, x.nome)); return p === "C" ? "Campione" : p ? `N. ${p}` : "Non in classifica"; };
  const sotto = (m, x) => `<span>${esc(x.record || "Record non disponibile")}${classifica(m, x) ? `<br>${classifica(m, x)}` : ""}</span>`;
  const titoloInPalio = (b) => /for the .*(title|championship)/i.test(b.note || "") ? ", titolo in palio" : "";
  const riga = (m) => {
    const i = card.indexOf(m), posto = m.fase === "main" ? ["Main event", "Co-main event"][card.filter((x) => x.fase === "main").indexOf(m)] : "", cat = `${esc(posto ? [posto, minuscolo(m.peso)].filter(Boolean).join(", ") : m.peso)}${titoloInPalio(m.b)}`;
    const volti = `<span class="fc">${ritratto(m.a)}</span><span class="fc">${ritratto(m.z)}</span>`;
    if (finito(m)) {
      const e = esito(m.b), pari = senzaVincitore(m.b.metodo), s = schedaIncontro(m.b), nome = (x) => x.slug ? `<a href="${pagina(x)}">${esc(x.nome)}</a>` : esc(x.nome);
      return `<div class="inc ris${pari ? " pari" : ""}"><div class="ri">${volti}<span class="d">${nome(m.a)}</span><span class="d">${nome(m.z)}</span><small><span>${cat}</span></small></div><p class="re"><strong>${esc(e.testo)}</strong>${e.cartellini ? `<br>Cartellini: ${esc(e.cartellini)}` : ""}</p>${s ? `<a class="piu" href="${s}">Scheda dell'incontro</a>` : ""}</div>`;
    }
    const on = !passato && aperto === m.chiave, corpo = `${volti}<span class="d">${esc(m.a.cognome)}</span><span class="d">${esc(m.z.cognome)}</span><small class="mt">${sotto(m, m.a)}${sotto(m, m.z)}</small><small><span>${m.b.inCorso ? `<em class="adesso">In corso</em> ` : ""}${cat}</span>${passato ? "" : `<span class="ap">${on ? "Chiudi" : "Confronta"}</span>`}</small>`;
    return passato ? `<div class="inc"><div class="ri">${corpo}</div></div>` : `<div class="inc${on ? " on" : ""}"><button data-i="${i}" aria-expanded="${on}">${corpo}</button>${on ? confronto({ a: m.a, b: m.z }, pagina) : ""}</div>`;
  };
  const sezioni = () => {
    if (!card.length) return `<section><h2>La card</h2><p>${passato ? "La card di questa serata non è disponibile." : "Gli incontri non sono ancora stati annunciati."}</p></section>`;
    return FASI.map(([f, , nome]) => { const l = card.filter((m) => m.fase === f); return l.length ? `<section id="fase-${f}"><h2>${nome}</h2>${l.map(riga).join("")}</section>` : ""; }).join("");
  };

  out.innerHTML = `${testa()}<div id="ap"></div><div id="tp"></div><div id="cardd"></div><div id="bil"></div><div id="riassunto"></div><section><a class="piu" href="eventi.html">Tutti gli eventi</a></section>`;
  const disegnaCard = () => {
    $("#cardd").innerHTML = sezioni();
    const m = card.find((x) => x.chiave === aperto), box = $("#cardd .cf2");
    if (m && box) Promise.all([storico(m.a), storico(m.z)]).then(([a, b]) => { if (box.isConnected) monta(box, { a: m.a, b: m.z }, a, b); });
  };
  const disegnaTutto = () => { $("#ap").innerHTML = apertura(); $("#tp").innerHTML = tempi(); $("#bil").innerHTML = bilancio(); disegnaCard(); const c = $("#ap .conto"); if (c) conto(c, primo); };
  disegnaTutto();

  out.addEventListener("click", async (e) => {
    const v = e.target.closest("[data-vai]");
    if (v) return $(`#fase-${v.dataset.vai}`).scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion:reduce)").matches ? "auto" : "smooth" });
    const b = e.target.closest(".inc>button"); if (!b) return;
    const m = card[+b.dataset.i];
    for (const x of [m.a, m.z]) aggiornaRecord(x, await storico(x));
    const y = b.getBoundingClientRect().top;
    aperto = aperto === m.chiave ? null : m.chiave;
    disegnaCard();
    const n = $(`#cardd button[data-i="${card.indexOf(m)}"]`);
    if (n) { scrollBy(0, n.getBoundingClientRect().top - y); n.focus({ preventScroll: true }); }
  });

  // Durante la serata i risultati si aggiornano da soli, senza ricaricare la pagina
  if (inDiretta()) {
    let impronta = JSON.stringify(card.map((m) => m.b));
    const giro = setInterval(async () => {
      if (document.hidden) return;
      if (!inDiretta()) return clearInterval(giro);
      const nuova = prepara(await conRisultatiEspn(base, ev)), i = JSON.stringify(nuova.map((m) => m.b));
      if (i !== impronta) { impronta = i; card = nuova; disegnaTutto(); }
    }, 60000);
  }

  const dati = ev.link ? await riassuntoWikipedia(ev.link) : null;
  if (dati?.extract) {
    const tradotto = await traduciInItaliano(dati.extract);
    $("#riassunto").innerHTML = `<section><h2>In breve</h2><p class="rs">${esc(tradotto || dati.extract)}</p><p class="cn">${tradotto ? "Da Wikipedia, tradotto in automatico dall'inglese." : "Da Wikipedia, in inglese: la traduzione non è riuscita."}</p></section>`;
  }
}

init();
