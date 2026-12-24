// "Come puo' finire": come vincono e come perdono i due atleti, contati dallo storico
// in data/lottatori/. Solo incontri gia' disputati: nessun pronostico.
import { fetchJSON } from "./common.js?v=202610181710";
import { esc } from "./home-dati.js?v=202610181710";

const MODI = [["ko", "KO"], ["sub", "Sottomissione"], ["dec", "Decisione"]];
const totale = (r) => (/^\s*\d/.test(r || "") ? r.match(/\d+/g).reduce((a, n) => a + +n, 0) : null);
function modo(m) {
  const t = String(m || "").trim().toLowerCase();
  if (/^t?ko/.test(t)) return "ko"; // anche "TKO (submission to punches)"
  if (/submission/.test(t)) return "sub";
  if (/decision|^(ud|sd|md|td|pts)\b/.test(t)) return "dec";
  return "altro";
}
const anno = (d) => (/\b(19|20)\d{2}\b/.exec(d || "") || [""])[0];

// Lo storico va dal piu' recente al primo incontro (1-0, 0-1...). Dopo il primo possono
// seguire le esibizioni (es. The Ultimate Fighter), che non contano nel record.
export function leggiStorico(righe) {
  const v = [], p = []; let record = null, n = 0;
  for (const r of righe || []) {
    const t = totale(r.record);
    if (t == null) continue;
    record ??= r.record; n++;
    const x = { modo: modo(r.method), round: +r.round || null, contro: r.opponent, anno: anno(r.date) }, e = String(r["res."] || r.result || "").toLowerCase();
    if (/^w/.test(e)) v.push(x); else if (/loss/.test(e)) p.push(x);
    if (t <= 1) break;
  }
  return n ? { vinte: v, perse: p, record: record.replace(/\s*\((\d+)\)\s*$/, " ($1 NC)"), n, tot: totale(record) } : null;
}

const gia = new Map();
export function storico(x) {
  if (!x.slug) return Promise.resolve(null);
  if (!gia.has(x.slug)) gia.set(x.slug, fetchJSON(`data/lottatori/${x.slug}.json`).then((d) => leggiStorico(d.storico)).catch(() => null));
  return gia.get(x.slug);
}
// Il record dell'elenco a volte e' piu' vecchio dello storico: vale quello con piu' incontri.
export function aggiornaRecord(x, s) {
  if (s && s.tot > (totale(x.record) ?? -1)) { x.record = s.record; x.vinte = +/^\d+/.exec(s.record)[0]; }
}

// Se lo storico non elenca tutti gli incontri del record, lo si dice
const manca = (x, s) => { const r = /^\s*(\d+)\D+(\d+)/.exec(x.record || ""), n = s.vinte.length + s.perse.length, t = r ? +r[1] + +r[2] : n; return n < t ? ` Per ${esc(x.cognome)} abbiamo i dettagli di ${n} incontri su ${t}.` : ""; };

const elenco = (nome, verbo, l) => `<div><h4>${esc(nome)} ${verbo} così</h4>${l.length ? `<ul>${l.map((f) => `<li>${esc(f.contro)}<span>${[f.modo !== "dec" && f.round ? `round ${f.round}` : "", f.anno].filter(Boolean).join(", ")}</span></li>`).join("")}</ul>` : "<p>Mai.</p>"}</div>`;

export function monta(box, m, sa, sb) {
  if (!sa || !sb) { const chi = [!sa && m.a.cognome, !sb && m.b.cognome].filter(Boolean).join(" e "); box.innerHTML = `<h3>Come può finire</h3><p class="cn">Manca lo storico di ${esc(chi)}: appena c'è, lo trovi qui.</p>`; return; }
  let lato = "a", aperto = null;
  const disegna = () => {
    const V = lato === "a" ? [m.a, sa] : [m.b, sb], P = lato === "a" ? [m.b, sb] : [m.a, sa], vin = V[1].vinte, per = P[1].perse;
    const q = (l, k) => l.filter((f) => f.modo === k), altri = q(vin, "altro").length + q(per, "altro").length;
    box.innerHTML = `<h3>Come può finire</h3>
<div class="cs" role="group" aria-label="Chi vince"><button data-l="a" aria-pressed="${lato === "a"}">Se vince ${esc(m.a.cognome)}</button><button data-l="b" aria-pressed="${lato === "b"}">Se vince ${esc(m.b.cognome)}</button></div>
<div class="ci"><span>${esc(V[0].cognome)}, come ha vinto</span><span>${esc(P[0].cognome)}, come ha perso</span></div>
${MODI.map(([k, nome]) => { const a = q(vin, k), b = q(per, k), on = aperto === k; return `<div class="cm${on ? " on" : ""}"><button data-k="${k}" aria-expanded="${on}"><span class="cr"><b>${a.length}<small> su ${vin.length}</small></b><strong>${nome}</strong><b>${b.length}<small> su ${per.length}</small></b></span><span class="cb ${lato}"><i style="--v:${vin.length ? a.length / vin.length : 0}"></i><i style="--v:${per.length ? b.length / per.length : 0}"></i></span></button>${on ? `<div class="cl">${elenco(V[0].cognome, "ha vinto", a)}${elenco(P[0].cognome, "ha perso", b)}</div>` : ""}</div>`; }).join("")}
<p class="cn">Tocca un finale per vedere contro chi e a che round. Sono incontri già disputati, non un pronostico.${altri ? ` Fuori dal conto ${altri === 1 ? "un incontro finito" : `${altri} incontri finiti`} in altro modo, per esempio per squalifica.` : ""}${manca(m.a, sa)}${manca(m.b, sb)} Fonte: Wikipedia.</p>`;
  };
  box.onclick = (e) => {
    const b = e.target.closest("button"); if (!b) return;
    if (b.dataset.l) { lato = b.dataset.l; aperto = null; } else aperto = aperto === b.dataset.k ? null : b.dataset.k;
    disegna(); box.querySelector(b.dataset.l ? `[data-l="${lato}"]` : `[data-k="${b.dataset.k}"]`).focus({ preventScroll: true });
  };
  disegna();
}
