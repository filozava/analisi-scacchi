// Modalita' "prova": muovi i pezzi da qualsiasi posizione, con Stockfish che gira nel telefono.
// an = {base, mosse:[{uci,san,fen,n,lato}], i}: una sola linea; se torni indietro e cambi mossa, il seguito si sostituisce.
let Chess=null,an=null,scelta=null,trascina=null,promo=null;
const caricaChess=import('./motore/chess.js').then(m=>{Chess=m.Chess}).catch(()=>{});
const IT={K:'R',Q:'D',R:'T',B:'A',N:'C'},ita=s=>s.replace(/[KQRBN]/g,c=>IT[c]);

// ---- motore ----
const PROF=20,TEMPO=10000,BASE=12;   // profondita' e tempo massimi; profondita' minima per dare un giudizio
const motore={w:null,stato:'spento',ora:null,note:new Map(),timer:0,
 accendi(){if(this.w)return;this.stato='carico';
  const w=this.w=new Worker('motore/stockfish-17.1-lite-single-03e3232.js');
  w.onerror=()=>{if(this.w===w)this.spegni('errore')};
  w.onmessage=e=>{for(const r of String(e.data).split('\n'))this.riga(r)};w.postMessage('uci')},
 spegni(s){this.w?.terminate();this.w=null;this.ora=null;this.stato=s;rinfresca()},
 riga(r){
  if(r==='uciok'){this.w.postMessage('setoption name MultiPV value 3');this.w.postMessage('setoption name Hash value 32');this.w.postMessage('isready')}
  else if(r==='readyok'){this.stato='pronto';this.avanti();rinfresca()}
  else if(r.startsWith('bestmove')){const o=this.ora;this.ora=null;
   if(o&&!o.ferma){const x=this.note.get(o.fen);if(x)x.fatta=Math.max(x.fatta,o.prof)}
   this.avanti();rinfresca()}
  else if(r.startsWith('info ')&&this.ora&&!/bound|currmove/.test(r)){
   const d=/ depth (\d+)/.exec(r),p=/ multipv (\d+)/.exec(r),s=/ score (cp|mate) (-?\d+)/.exec(r),v=/ pv (.+)/.exec(r);if(!d||!s||!v)return;
   const x=this.nota(this.ora.fen),i=p?p[1]-1:0;
   if(i===0&&+d[1]<x.prof)return;            // una ricerca ripartita non cancella un risultato piu' profondo
   if(+d[1]<x.prof)return;
   x.linee[i]={cp:s[1]==='cp'?+s[2]:null,mate:s[1]==='mate'?+s[2]:null,pv:v[1].trim().split(' ')};if(i===0)x.prof=+d[1];
   if(!this.timer)this.timer=setTimeout(()=>{this.timer=0;rinfresca()},180)}},
 nota(fen){let x=this.note.get(fen);if(!x)this.note.set(fen,x={prof:0,fatta:0,linee:[]});return x},
 // prima un'occhiata alla posizione attuale, poi a quelle che servono per i giudizi, poi si approfondisce
 prossimo(){if(!an||document.hidden)return null;
  const qui=posFen(an.i),serve=(f,n)=>!fine(f)&&this.nota(f).fatta<n;
  if(serve(qui,BASE))return{fen:qui,prof:BASE};
  if(an.i&&serve(posFen(an.i-1),BASE))return{fen:posFen(an.i-1),prof:BASE};
  for(let j=an.i;j>=0;j--)if(serve(posFen(j),BASE))return{fen:posFen(j),prof:BASE};
  return serve(qui,PROF)?{fen:qui,prof:PROF}:null},
 avanti(){if(this.stato!=='pronto'||this.ora)return;const j=this.prossimo();if(!j)return;this.ora=j;
  this.w.postMessage('position fen '+j.fen);this.w.postMessage(`go depth ${j.prof} movetime ${TEMPO}`)},
 cambia(){if(this.stato==='spento'||this.stato==='errore')return;if(!this.ora)return this.avanti();
  const j=this.prossimo();if(!j||j.fen!==this.ora.fen){if(!this.ora.ferma){this.ora.ferma=true;this.w.postMessage('stop')}}}};
document.addEventListener('visibilitychange',()=>motore.cambia());

// ---- posizioni ----
const posFen=i=>i?an.mosse[i-1].fen:an.base;
const finali=new Map();
// null se si gioca ancora, altrimenti 'matto' o 'patta'
function fine(fen){if(!finali.has(fen)){const c=new Chess(fen);finali.set(fen,c.isCheckmate()?'matto':c.isStalemate()||c.isInsufficientMaterial()||c.isDrawByFiftyMoves()?'patta':null)}return finali.get(fen)}
const turno=fen=>fen.split(' ')[1]==='w'?'b':'n';
function fenMostrata(){if(an)return posFen(an.i);
 if(vr){const c=new Chess(vr.fen);for(const u of vr.pv.slice(0,vr.i))c.move(mossaDa(u));return c.fen()}
 return k?G.mosse[k-1].fen:G.fen}
const mossaDa=u=>({from:u.slice(0,2),to:u.slice(2,4),promotion:u[4]});
function aggiungi(u){const f=posFen(an.i),c=new Chess(f);let m;try{m=c.move(mossaDa(u))}catch{return false}
 const gia=an.mosse[an.i];if(gia&&gia.uci===u){an.i++;return true}
 an.mosse.length=an.i;an.mosse.push({uci:u,san:ita(m.san),fen:c.fen(),n:+f.split(' ')[5],lato:turno(f)});an.i++;return true}
function entra(){if(an)return true;if(!Chess)return false;an={base:fenMostrata(),mosse:[],i:0};vr=null;scelta=null;motore.accendi();return true}
function esci(){an=null;scelta=null;trascina=null;chiudiPromo();motore.cambia();striscia();mostra()}
function dopoMossa(){scelta=null;motore.cambia();mostra();}

// ---- giudizi ----
function chance(l){if(l.mate!=null)return l.mate>0?1:-1;return 2/(1+Math.exp(-.00368208*Math.max(-1000,Math.min(1000,l.cp))))-1}
function voto(fen){const f=fine(fen);if(f)return{cp:0,mate:f==='matto'?-1:null,fine:f};const x=motore.note.get(fen);return x&&x.prof>=1&&x.linee[0]?x.linee[0]:null}
function giudica(i){const m=an.mosse[i-1],a=motore.note.get(posFen(i-1)),b=motore.note.get(m.fen),f=fine(m.fen);
 if(!a||a.prof<BASE-2||!a.linee[0]||!f&&(!b||b.prof<BASE-2||!b.linee[0]))return null;
 if(m.uci===a.linee[0].pv[0]||f==='matto')return'migliore';
 const c=chance(a.linee[0])+chance(voto(m.fen));return c>=.3?'blunder':c>=.2?'errore':c>=.1?'imprecisione':'ok'}
function valBianco(fen){const v=voto(fen);if(!v)return null;const s=turno(fen)==='b'?1:-1;
 if(v.fine==='matto')return{w:-s,t:s>0?'0-1':'1-0'};
 return{w:s*chance(v),t:val({cp:v.cp==null?null:s*v.cp,mate:v.mate==null?null:s*v.mate})}}

// ---- disegno ----
function lineaBottoni(fen,pv,base,n){const c=new Chess(fen),out=[];
 pv.slice(0,n).every((u,i)=>{const f=c.fen().split(' ');let m;try{m=c.move(mossaDa(u))}catch{return false}
  out.push(`<button class="mv" data-base="${base}" data-linea="${pv.slice(0,i+1).join(' ')}">${f[1]==='w'?f[5]+'.':i?'':f[5]+'...'}${ita(m.san)}</button>`);return true});return out.join(' ')}
function segniScacchiera(){if(!scelta)return'';const[x,y]=xy(sq(scelta.da));
 return`<rect x="${x+1.5}" y="${y+1.5}" width="42" height="42" fill="none" stroke="var(--acc)" stroke-width="3"/>`+[...new Set(scelta.a.map(m=>m.to))].map(t=>{const[a,b]=xy(sq(t)),presa=scelta.a.some(m=>m.to===t&&m.captured);
  return`<circle cx="${a+22.5}" cy="${b+22.5}" r="${presa?19:7}" ${presa?'fill="none" stroke-width="4" stroke="#17302c"':'fill="#17302c"'} opacity=".45"/>`}).join('')}
function mostraProva(){const fen=posFen(an.i),m=an.i?an.mosse[an.i-1]:null,x=motore.note.get(fen),g=m&&giudica(an.i),f=fine(fen),v=valBianco(fen);
 if(!trascina?.via)disegna(leggi(fen),m&&m.uci,(x&&x.linee[0]&&x.prof>=6&&!scelta?freccia(x.linee[0].pv[0],'#0b6b62'):'')+(g?bollino({uci:m.uci,g}):'')+segniScacchiera());
 if(v)barra(v.w);
 $('mosse').innerHTML=an.mosse.length?an.mosse.map((q,j)=>{const h=giudica(j+1);return`<button data-a="${j+1}"${j+1===an.i?' aria-current="true"':''}>${q.lato==='b'||!j?`<span class="tenue num">${q.n}${q.lato==='b'?'.':'…'}</span>`:''}${q.san}${h?icona(h):''}</button>`}).join(''):'<p class="tenue" style="margin:0;line-height:44px">Muovi un pezzo sulla scacchiera</p>';
 const b=$('mosse').querySelector('[aria-current]');$('mosse').scrollLeft=b?b.offsetLeft-($('mosse').clientWidth-b.offsetWidth)/2:0;
 $('mossa').innerHTML=(m?`<span>${m.n}${m.lato==='b'?'.':'…'} ${m.san}</span>${g?`<small class="${g}">${icona(g)} ${NG[g]}</small>`:f?'':'<small class="tenue">Valuto…</small>'}`:`<span>Muove il ${turno(fen)==='b'?'Bianco':'Nero'}</span>`)+(v?`<span class="num">${v.t}</span>`:'');
 let h='';
 if(f)h+=`<p><strong>${f==='matto'?'Scacco matto.':'Patta.'}</strong></p>`;
 if(g&&BRUTTE.includes(g)){const p=motore.note.get(posFen(an.i-1));h+=`<p class="mot certo"><strong>Meglio:</strong> ${lineaBottoni(posFen(an.i-1),p.linee[0].pv,an.i-1,5)}</p>`}
 if(motore.stato==='errore')h+='<p>Il motore non si è caricato. Controlla la connessione. <button class="mv" data-riavvia>Riprova</button></p>';
 else if(motore.stato==='carico')h+='<p class="tenue">Carico Stockfish: la prima volta sono circa 7 MB.</p>';
 else if(!f&&x&&x.linee[0]){const s=turno(fen)==='b'?1:-1;
  h+=x.linee.filter(Boolean).map(l=>`<p class="lin"><b class="num">${val({cp:l.cp==null?null:s*l.cp,mate:l.mate==null?null:s*l.mate})}</b><span>${lineaBottoni(fen,l.pv,an.i,6)}</span></p>`).join('')+`<p class="tenue">Stockfish, profondità ${x.prof}${motore.ora&&motore.ora.fen===fen?', sta ancora calcolando':''}</p>`}
 else if(!f)h+='<p class="tenue">Stockfish sta calcolando…</p>';
 $('testo').innerHTML=h;
 $('mp').disabled=!an.i;$('ms').disabled=an.i>=an.mosse.length;$('ep').disabled=!an.i;$('es').disabled=!!f||!(x&&x.linee[0])}
let premuto=false;   // non ridisegnare sotto il dito mentre si tocca un bottone
addEventListener('pointerdown',()=>{premuto=true},true);for(const t of['pointerup','pointercancel'])addEventListener(t,()=>{setTimeout(()=>{premuto=false},60)},true);
function rinfresca(){if(!an)return;if(premuto||trascina){clearTimeout(rinfresca.t);rinfresca.t=setTimeout(rinfresca,120);return}mostra()}

// ---- mosse con il dito ----
function casaSotto(e){const r=$('sc').getBoundingClientRect(),c=Math.floor((e.clientX-r.left)/r.width*8),g=Math.floor((e.clientY-r.top)/r.height*8);
 if(c<0||c>7||g<0||g>7)return null;const n=G.mio==='n';return'abcdefgh'[n?7-c:c]+(n?g+1:8-g)}
function prendi(casa){const c=new Chess(fenMostrata()),a=c.moves({square:casa,verbose:true});scelta=a.length?{da:casa,a}:null;return!!scelta}
function tenta(a){const mm=scelta?.a.filter(m=>m.to===a)||[];if(!mm.length)return false;
 if(mm[0].promotion){chiediPromo(scelta.da+a);return true}
 if(!entra())return false;aggiungi(mm[0].from+a);dopoMossa();return true}
function chiediPromo(u){const b=turno(fenMostrata())==='b';promo=u;const d=$('promo');
 d.innerHTML=['q','r','b','n'].map(p=>`<button data-p="${p}" aria-label="${{q:'Donna',r:'Torre',b:'Alfiere',n:'Cavallo'}[p]}"><svg viewBox="0 0 45 45">${PEZZI[b?p.toUpperCase():p]}</svg></button>`).join('');d.hidden=false}
function chiudiPromo(){promo=null;$('promo').hidden=true}
$('promo').onclick=e=>{const p=e.target.closest('[data-p]')?.dataset.p;if(!p)return;const u=promo+p;chiudiPromo();if(entra()){aggiungi(u);dopoMossa()}};
const sc=$('sc');
sc.onpointerdown=e=>{if(!G||!Chess||!e.isPrimary||e.button)return;if(promo){chiudiPromo();scelta=null;mostra();return}
 const c=casaSotto(e);if(!c)return;
 if(scelta&&scelta.da!==c&&tenta(c))return;
 const era=scelta?.da===c;if(!prendi(c)){mostra();return}
 trascina={c,x:e.clientX,y:e.clientY,era,via:false};sc.setPointerCapture(e.pointerId);mostra()};
sc.onpointermove=e=>{const t=trascina;if(!t)return;
 if(!t.via){if(Math.hypot(e.clientX-t.x,e.clientY-t.y)<7)return;t.via=true;const p=leggi(fenMostrata()),q=p[sq(t.c)];p[sq(t.c)]=null;disegna(p,null,segniScacchiera()+`<g id="volo">${PEZZI[q]}</g>`)}
 const r=sc.getBoundingClientRect(),s=360/r.width;$('volo')?.setAttribute('transform',`translate(${(e.clientX-r.left)*s-33.75} ${(e.clientY-r.top)*s-(e.pointerType==='touch'?62:33.75)}) scale(1.5)`)};
sc.onpointerup=e=>{const t=trascina;trascina=null;if(!t)return;
 if(t.via){const c=casaSotto(e);if(!(c&&c!==t.c&&tenta(c)))scelta=null}else if(t.era)scelta=null;
 mostra()};
sc.onpointercancel=()=>{trascina=null;scelta=null;if(G)mostra()};

// ---- comandi ----
function passoProva(d){an.i=Math.max(0,Math.min(an.mosse.length,an.i+d));dopoMossa()}
function annulla(){if(!an.i)return;an.i--;an.mosse.length=an.i;dopoMossa()}
function migliore(){const l=motore.note.get(posFen(an.i))?.linee[0];if(l&&aggiungi(l.pv[0]))dopoMossa()}
$('prova').onclick=async()=>{if(an)return esci();await caricaChess;if(!G)return;if(!entra()){$('testo').innerHTML='<p>Non riesco a caricare la scacchiera interattiva. Ricarica la pagina.</p>';return}dopoMossa()};
function toccoProva(e){if(!an)return false;
 const l=e.target.closest('[data-linea]'),a=e.target.closest('[data-a]');
 if(l){an.i=+l.dataset.base;for(const u of l.dataset.linea.split(' '))aggiungi(u);dopoMossa()}
 else if(a){an.i=+a.dataset.a;dopoMossa()}
 else if(e.target.closest('[data-riavvia]')){motore.stato='spento';motore.accendi();mostra()}
 return true}
