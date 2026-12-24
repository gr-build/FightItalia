// Dati comuni alle due anteprime della home. Legge gli stessi file del sito.
const j = (u) => fetch(u).then((r) => { if (!r.ok) throw new Error(u); return r.json(); });
export const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
export const PESI = {
  Flyweight: ["Pesi mosca", 57], Bantamweight: ["Pesi gallo", 61], Featherweight: ["Pesi piuma", 66], Lightweight: ["Pesi leggeri", 70],
  Welterweight: ["Pesi welter", 77], Middleweight: ["Pesi medi", 84], "Light Heavyweight": ["Mediomassimi", 93], Heavyweight: ["Pesi massimi", 120],
  "Women's Strawweight": ["Paglia donne", 52], "Women's Flyweight": ["Mosca donne", 57], "Women's Bantamweight": ["Gallo donne", 61],
};
export const peso = (c) => { const k = Object.keys(PESI).find((x) => x.toLowerCase() === String(c || "").toLowerCase()); return k ? PESI[k][0] : c || ""; };

const fmt = new Intl.DateTimeFormat("en-US", { timeZone: "Europe/Rome", hourCycle: "h23", year: "numeric", month: "numeric", day: "numeric", hour: "numeric", minute: "numeric" });
const offset = (t) => { const p = Object.fromEntries(fmt.formatToParts(new Date(t)).map((x) => [x.type, x.value])); return Date.UTC(+p.year, +p.month - 1, +p.day, +p.hour, +p.minute) - t; };
function inizio(ev, chiave) {
  const o = ev.orari?.[chiave], b = new Date(ev.data);
  if (!o?.italia || isNaN(b)) return null;
  const [h, m] = o.italia.split(":").map(Number);
  const v = Date.UTC(b.getFullYear(), b.getMonth(), b.getDate() + (o.giorno_dopo ? 1 : 0), h, m);
  return v - offset(v - offset(v));
}
export const data = (t, o) => new Date(t).toLocaleString("it-IT", { timeZone: "Europe/Rome", ...o });
export const slugLink = (l) => l ? l.replace(/\/$/, "").split("/").pop().toLowerCase() : null;
const pulito = (n) => String(n || "").replace(/\s*\((c|ic)\)\s*/gi, "").trim();
const cognome = (n) => pulito(n).split(" ").slice(1).join(" ") || pulito(n);
const vittorie = (r) => { const m = /^(\d+)/.exec(r || ""); return m ? +m[1] : null; };

export async function carica() {
  const [{ slugDaLink }, eventi, roster, classifiche, news] = await Promise.all([
    import("/js/common.js"), j("/data/eventi.json"), j("/data/roster.json"), j("/data/classifiche.json"), j("/data/news.json")]);
  const perLink = new Map(roster.filter((r) => r.link).map((r) => [r.link, r]));
  const perSlug = new Map(roster.map((r) => [r.slug, r]));
  const atleta = (nome, link) => {
    const r = link ? perLink.get(link) : null;
    return { nome: pulito(nome), cognome: cognome(nome), slug: r?.slug, record: r?.record_mma || null, vinte: vittorie(r?.record_mma), altezza: r?.altezza_cm || null, allungo: r?.reach_cm || null, eta: r?.eta ? +r.eta : null };
  };
  const ora = Date.now();
  const futuri = eventi.filter((e) => e.stato === "programmato" && e.link)
    .map((e) => { const s = ["early_prelims", "prelims", "main_card"].map((k) => inizio(e, k)).filter(Boolean); return { ...e, primo: s[0], main: s[s.length - 1], href: `evento.html?slug=${slugDaLink(e.link)}`, citta: String(e.luogo || "").split(",")[0].trim() }; })
    .filter((e) => e.primo && e.main + 3.5 * 36e5 > ora).sort((a, b) => a.primo - b.primo);
  const ev = futuri[0];
  const card = (await j(`/data/eventi/${slugDaLink(ev.link)}.json`)).map((m) => ({ prelim: /prelim/i.test(m.sezione), peso: peso(m.categoria), a: atleta(m.fighter1, m.fighter1_link), b: atleta(m.fighter2, m.fighter2_link) }));
  const divisioni = classifiche.divisioni.filter((d) => d.categoria).map((d) => {
    const k = (d.tipo === "donne" ? "Women's " : "") + d.categoria, [nome, kg] = PESI[k] || [k, 0];
    const conRecord = (x) => ({ nome: x.nome, slug: x.slug, record: perSlug.get(x.slug)?.record_mma || "" });
    return { nome, kg, donne: d.tipo === "donne", campione: d.campione && conRecord(d.campione), top: d.classifica.filter((x) => x.slug !== d.campione?.slug).slice(0, 5).map(conRecord) };
  });
  return { ev, futuri, card, divisioni, news: news.articoli.slice(0, 4) };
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
  f(); addEventListener("resize", f);
}
export function tema(btn) {
  const h = document.documentElement, c = () => h.dataset.theme || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
  const metti = (t) => { h.dataset.theme = t; btn.textContent = t === "dark" ? "Tema chiaro" : "Tema scuro"; };
  metti(c()); btn.onclick = () => { metti(c() === "dark" ? "light" : "dark"); try { localStorage.setItem("tema", h.dataset.theme); } catch {} };
}
export const sicuro = (u) => /^https?:\/\//i.test(u || "") ? esc(u) : "#";
