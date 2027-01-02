// Dati della home: prossimo evento, card, classifiche, notizie. Legge i file gia' presenti in data/.
import { fetchJSON as j, slugDaLink } from "./common.js?v=202701020209";
export const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
export const PESI = {
  Flyweight: ["Pesi mosca", 57], Bantamweight: ["Pesi gallo", 61], Featherweight: ["Pesi piuma", 66], Lightweight: ["Pesi leggeri", 70],
  Welterweight: ["Pesi welter", 77], Middleweight: ["Pesi medi", 84], "Light Heavyweight": ["Mediomassimi", 93], Heavyweight: ["Pesi massimi", 120],
  "Women's Strawweight": ["Paglia donne", 52], "Women's Flyweight": ["Mosca donne", 57], "Women's Bantamweight": ["Gallo donne", 61],
};
export const peso = (c) => { const k = Object.keys(PESI).find((x) => x.toLowerCase() === String(c || "").toLowerCase()); return k ? PESI[k][0] : c || ""; };

const fmt = new Intl.DateTimeFormat("en-US", { timeZone: "Europe/Rome", hourCycle: "h23", year: "numeric", month: "numeric", day: "numeric", hour: "numeric", minute: "numeric" });
const offset = (t) => { const p = Object.fromEntries(fmt.formatToParts(new Date(t)).map((x) => [x.type, x.value])); return Date.UTC(+p.year, +p.month - 1, +p.day, +p.hour, +p.minute) - t; };
export function inizio(ev, chiave) {
  const o = ev.orari?.[chiave], b = new Date(ev.data);
  if (!o?.italia || isNaN(b)) return null;
  const [h, m] = o.italia.split(":").map(Number);
  const v = Date.UTC(b.getFullYear(), b.getMonth(), b.getDate() + (o.giorno_dopo ? 1 : 0), h, m);
  return v - offset(v - offset(v));
}
export const data = (t, o) => new Date(t).toLocaleString("it-IT", { timeZone: "Europe/Rome", ...o });
export const pulito = (n) => String(n || "").replace(/\s*\((c|ic)\)\s*/gi, "").trim();
const cognome = (n) => pulito(n).split(" ").slice(1).join(" ") || pulito(n);
const vittorie = (r) => { const m = /^(\d+)/.exec(r || ""); return m ? +m[1] : null; };

// Dal nome (e dal link, se c'e') alla scheda. Molti atleti dei preliminari nella card
// non hanno il link: si cercano per nome. Chi compare due volte: vale la riga con il record.
export const chiaveNome = (n) => pulito(n).normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^a-z]/g, "");
export function cercaAtleta(roster) {
  const perLink = new Map(), perNome = new Map();
  for (const r of roster) for (const [m, k] of [[perLink, r.link && slugDaLink(r.link)], [perNome, chiaveNome(r.nome)]]) if (k && (!m.has(k) || (!m.get(k).record_mma && r.record_mma))) m.set(k, r);
  return (nome, link) => {
    const r = (link && perLink.get(slugDaLink(link))) || perNome.get(chiaveNome(nome));
    return { nome: pulito(nome), cognome: cognome(nome), slug: r?.slug, foto: r?.foto_espn || null, record: r?.record_mma || null, vinte: vittorie(r?.record_mma), altezza: r?.altezza_cm || null, allungo: r?.reach_cm || null, eta: r?.eta ? +r.eta : null };
  };
}

export async function carica() {
  const [eventi, roster, classifiche, news] = await Promise.all([
    j("data/eventi.json"), j("data/roster.json"), j("data/classifiche.json"), j("data/news.json")]);
  const perSlug = new Map(roster.map((r) => [r.slug, r]));
  const atleta = cercaAtleta(roster);
  const ora = Date.now();
  const futuri = eventi.filter((e) => e.stato === "programmato" && e.link)
    .map((e) => { const s = ["early_prelims", "prelims", "main_card"].map((k) => inizio(e, k)).filter(Boolean); return { ...e, primo: s[0], main: s[s.length - 1], href: `evento.html?slug=${slugDaLink(e.link)}`, citta: String(e.luogo || "").split(",")[0].trim() }; })
    .filter((e) => e.primo && e.main + 3.5 * 36e5 > ora).sort((a, b) => a.primo - b.primo);
  const ev = futuri[0];
  const card = (await j(`data/eventi/${slugDaLink(ev.link)}.json`)).map((m) => ({ prelim: /prelim/i.test(m.sezione), peso: peso(m.categoria), a: atleta(m.fighter1, m.fighter1_link), b: atleta(m.fighter2, m.fighter2_link) }));
  const divisioni = classifiche.divisioni.filter((d) => d.categoria).map((d) => {
    const k = (d.tipo === "donne" ? "Women's " : "") + d.categoria, [nome, kg] = PESI[k] || [k, 0];
    const conRecord = (x) => ({ nome: x.nome, slug: x.slug, record: perSlug.get(x.slug)?.record_mma || "", foto: perSlug.get(x.slug)?.foto_espn || null });
    return { nome, kg, donne: d.tipo === "donne", campione: d.campione && conRecord(d.campione), top: d.classifica.filter((x) => x.slug !== d.campione?.slug).slice(0, 5).map(conRecord) };
  });
  const passato = eventi.filter((e) => e.stato === "passato" && e.link).sort((a, b) => new Date(b.data) - new Date(a.data))[0];
  let ultimo = null;
  if (passato) {
    const m = (await j(`data/eventi/${slugDaLink(passato.link)}.json`).catch(() => []))[0], metodo = String(m?.metodo || "").trim();
    const esito = metodo && !/draw|no contest/i.test(metodo) ? `${pulito(m.fighter1)} batte ${pulito(m.fighter2)}, ${metodo.replace(/\s*\(.*$/, "")}${m.round ? ` al round ${m.round}` : ""}` : "Guarda tutti i risultati";
    ultimo = { nome: passato.evento, esito, href: `evento.html?slug=${slugDaLink(passato.link)}` };
  }
  return { ultimo, quanti: roster.length, ev, futuri, card, divisioni, news: news.articoli.slice(0, 4) };
}

// Righe del confronto: solo quelle con entrambi i valori.
export const righe = (m) => [["Altezza", "altezza", "cm"], ["Allungo", "allungo", "cm"], ["Vittorie", "vinte", ""], ["Età", "eta", "anni"]]
  .filter(([, k]) => m.a[k] != null && m.b[k] != null).map(([nome, k, u]) => ({ nome, u, a: m.a[k], b: m.b[k], max: Math.max(m.a[k], m.b[k]) }));

export function conto(el, t) {
  const p = (n) => String(n).padStart(2, "0");
  const giro = () => { const d = Math.max(0, t - Date.now()); const v = [Math.floor(d / 864e5), Math.floor(d / 36e5) % 24, Math.floor(d / 6e4) % 60, Math.floor(d / 1e3) % 60];
    el.querySelectorAll("b").forEach((b, i) => { const x = i ? p(v[i]) : String(v[i]); if (b.textContent !== x) b.textContent = x; }); };
  giro(); setInterval(giro, 1000);
}
// Porta una parola alla larghezza piena del suo contenitore.
export function adatta(el, max = 400) {
  const f = () => { el.style.fontSize = "100px"; const w = el.scrollWidth, s = getComputedStyle(el.parentElement), W = el.parentElement.clientWidth - parseFloat(s.paddingLeft) - parseFloat(s.paddingRight); el.style.fontSize = Math.min(max, (100 * W) / w) + "px"; };
  f();
}
// Ritratto scontornato ESPN: se manca o non si carica, resta solo il nome.
export const ritratto = (x, classe = "", subito = false) => /^https:\/\//.test(x?.foto || "") ? `<img class="${classe}" src="${esc(x.foto)}" alt="" width="600" height="436"${subito ? "" : ' loading="lazy"'} onerror="this.remove()">` : "";
export const sicuro = (u) => /^https?:\/\//i.test(u || "") ? esc(u) : "#";
const piu = (x, d) => d > 0 ? `<small>+${d}${x.u === "anni" ? (d === 1 ? " anno" : " anni") : x.u ? ` ${x.u}` : ""}</small>` : "";
// Il confronto che si apre sotto un incontro; il riquadro .cf2 lo riempie come-finisce.js
export const confronto = (m, pagina = (x) => `lottatore/${x.slug}.html`) => `<div class="cf">${righe(m).map((x) => `<div class="rg"><p><b>${x.a}${piu(x, x.a - x.b)}</b><span>${x.nome}</span><b>${piu(x, x.b - x.a)}${x.b}</b></p><div class="br"><i style="--v:${x.a / x.max}"></i><i style="--v:${x.b / x.max}"></i></div></div>`).join("") || "<p>Le misure di questi due atleti non sono ancora disponibili.</p>"}<div class="cf2"></div>${m.a.slug && m.b.slug ? `<div class="lk"><a href="${pagina(m.a)}">Scheda di ${esc(m.a.cognome)}</a><a href="${pagina(m.b)}">Scheda di ${esc(m.b.cognome)}</a></div>` : ""}</div>`;
