// Home "gli angoli". I testi fissi e i link per Google stanno in index.html.
import { renderChrome } from "./common.js?v=202610181710";
import { leggi, oggiItalia } from "./giochi-comuni.js?v=202610181710";
import { carica, righe, conto, adatta, data, esc, sicuro, ritratto } from "./home-dati.js?v=202610181710";
import { storico, aggiornaRecord, monta } from "./come-finisce.js?v=202610181710";
renderChrome("database");
const $=(s,r=document)=>r.querySelector(s);
const D=await carica(),{ev,card,divisioni}=D,M=card[0];
for(const x of [M.a,M.b])aggiornaRecord(x,await storico(x));let tutti=false;
const f=leggi(`sfida-${oggiItalia()}`,null),fatta=f&&Array.isArray(f.e);
$("#ring").classList.add("pronto");$("#ring").innerHTML=`
<div class="ang r">${ritratto(M.a,"eroe",true)}<p class="ev"><strong>${esc(ev.evento.split(":")[0])}, ${esc(ev.citta)}</strong>${data(ev.primo,{weekday:"long",day:"numeric",month:"long"})}<br>dalle ${data(ev.primo,{hour:"2-digit",minute:"2-digit"})}</p><p class="cog">${esc(M.a.cognome)}</p><p class="chi"><span>${esc(M.a.nome)}</span><span>${esc(M.a.record)}</span></p></div>
<div class="ang b">${ritratto(M.b,"eroe",true)}<div class="cog">${esc(M.b.cognome)}</div><p class="chi"><span>${esc(M.b.nome)}</span><span>${esc(M.b.record)}</span></p></div>
<div class="conto" role="timer" aria-label="Tempo all'inizio"><span><b></b>giorni</span><span><b></b>ore</span><span><b></b>min</span><span><b></b>sec</span></div>`;
$("#corpo").innerHTML=`<section><h2>Tutta la card</h2><div id="card"></div><button class="piu" id="tut">Mostra tutti i ${card.length} incontri</button></section>
<section><h2>Chi comanda</h2><div class="cat" role="group" aria-label="Categoria di peso">${divisioni.map((d,i)=>`<button data-i="${i}">${d.nome}</button>`).join("")}</div><div id="cl"></div><a class="piu" href="ranking.html">Apri il ranking completo</a></section>
<a class="sf" href="sfida.html"><span class="d">${fatta?`Hai fatto ${esc(f.p)} su 5`:"Quante ne indovini su 5?"}</span>${fatta?"Domani c'è una nuova sfida. Intanto sfida un amico.":"La sfida del giorno: un minuto, poi la mandi a un amico."}<u>${fatta?"Vedi il risultato":"Gioca la sfida"}</u></a>
<div class="due"><section class="pr"><h2>Le serate</h2>${D.ultimo?`<a class="ult" href="${D.ultimo.href}"><small>Ultimi risultati</small><strong>${esc(D.ultimo.nome)}</strong>${esc(D.ultimo.esito)}</a>`:""}${D.futuri.slice(1,5).map(e=>`<a href="${e.href}"><b>${data(e.primo,{day:"numeric"})}</b><span><strong>${esc(e.evento)}</strong><small>${data(e.primo,{month:"long"})}, ${esc(e.citta)}</small></span></a>`).join("")}<a class="piu" href="eventi.html">Tutti gli eventi, anche i passati</a></section>
<section class="nw"><h2>Ultime notizie</h2>${D.news.map(n=>`<a href="${sicuro(n.url)}" target="_blank" rel="noopener">${esc(n.titolo)}<small>${esc(n.fonte)}</small></a>`).join("")}<a class="piu" href="news.html">Tutte le notizie</a></section></div>`;$("#quanti").textContent=D.quanti;
$("#vai").href=ev.href;$("#vai").textContent="Apri la serata";
// Stessa grandezza per i due cognomi: decide il piu' lungo
const cog=[...document.querySelectorAll(".cog")],pari=()=>{cog.forEach(e=>adatta(e,innerWidth<860?150:170));const m=Math.min(...cog.map(e=>parseFloat(e.style.fontSize)));cog.forEach(e=>e.style.fontSize=m+"px")};pari();addEventListener("resize",pari);document.fonts.ready.then(()=>dispatchEvent(new Event("resize")));
const incl=()=>{if(innerWidth<860)$(".conto").style.setProperty("--g",-Math.atan(44/innerWidth)*180/Math.PI+"deg")};incl();addEventListener("resize",incl);
conto($(".conto"),ev.primo);
const piu=(x,d)=>d>0?`<small>+${d}${x.u==="anni"?(d===1?" anno":" anni"):x.u?` ${x.u}`:""}</small>`:"";
const scheda=(m)=>{const r=righe(m);return `<div class="cf">${r.map(x=>`<div class="rg"><p><b>${x.a}${piu(x,x.a-x.b)}</b><span>${x.nome}</span><b>${piu(x,x.b-x.a)}${x.b}</b></p><div class="br"><i style="--v:${x.a/x.max}"></i><i style="--v:${x.b/x.max}"></i></div></div>`).join("")||"<p>Le misure di questi due atleti non sono ancora disponibili.</p>"}<div class="cf2"></div>${m.a.slug&&m.b.slug?`<div class="lk"><a href="lottatore/${m.a.slug}.html">Scheda di ${esc(m.a.cognome)}</a><a href="lottatore/${m.b.slug}.html">Scheda di ${esc(m.b.cognome)}</a></div>`:""}</div>`};
let ap=0;const disegna=()=>{$("#card").innerHTML=card.slice(0,tutti?99:6).map((m,i)=>`<div class="inc${i===ap?" on":""}"><button data-i="${i}" aria-expanded="${i===ap}"><span class="fc">${ritratto(m.a)}</span><span class="fc">${ritratto(m.b)}</span><span class="d">${esc(m.a.cognome)}</span><span class="d">${esc(m.b.cognome)}</span><small><span>${esc(m.peso)}</span><span>${i===ap?"Chiudi":"Confronta"}</span></small></button>${i===ap?scheda(m):""}</div>`).join("");const m=card[ap],box=$("#card .cf2");if(m)Promise.all([storico(m.a),storico(m.b)]).then(([a,b])=>{if(box.isConnected)monta(box,m,a,b)})};disegna();
$("#card").onclick=async(e)=>{const b=e.target.closest(".inc>button");if(!b)return;const q=card[+b.dataset.i];for(const x of [q.a,q.b])aggiornaRecord(x,await storico(x));ap=ap===+b.dataset.i?-1:+b.dataset.i;const y=b.getBoundingClientRect().top,i=b.dataset.i;disegna();const n=$(`#card button[data-i="${i}"]`);scrollBy(0,n.getBoundingClientRect().top-y);n.focus({preventScroll:true})};
$("#tut").onclick=(e)=>{tutti=true;disegna();e.target.remove()};
const cl=(i)=>{const d=divisioni[i];document.querySelectorAll(".cat button").forEach((b,k)=>b.setAttribute("aria-pressed",k===i));$("#cl").innerHTML=`<div class="cambia"><a class="cp" href="lottatore/${d.campione.slug}.html">${ritratto(d.campione)}Campione in carica<span class="d camp">${esc(d.campione.nome)}</span>${esc(d.campione.record)}</a><ol class="top">${d.top.map((t,k)=>`<li><a href="${t.slug?`lottatore/${t.slug}.html`:"ranking.html"}"><b>${k+1}</b><i>${ritratto(t)}</i>${esc(t.nome)}<span>${esc(t.record)}</span></a></li>`).join("")}</ol></div>`};
$(".cat").onclick=(e)=>{const b=e.target.closest("button");if(b)cl(+b.dataset.i)};cl(Math.max(0,divisioni.findIndex(d=>d.nome===M.peso)));
$('.cat [aria-pressed=true]').parentElement.scrollLeft=$('.cat [aria-pressed=true]').offsetLeft-20;
