// Roadmap: raggruppa gli errori di tutte le partite e li ordina per quanto costano davvero,
// cioe' per i punti di probabilita' di vittoria persi, non per quante volte capitano.
const TEMI=[
 {id:'presa',t:'Non lasciare pezzi in presa',tag:['pezzo in presa','minaccia ignorata','difesa tolta','linea aperta','scambio sbagliato','tattica'],
  fai:'Prima di muovere, guarda ogni tuo pezzo: chi lo attacca, chi lo difende, e cosa smette di difendere il pezzo che stai per spostare.',es:[['hangingPiece','Pezzi in presa'],['capturingDefender','Difensori eliminati']]},
 {id:'risposta',t:'Cerca la risposta dell’avversario',tag:['minaccia non vista','tempo perso','forchetta','attacco di scoperta','infilata','inchiodatura','pezzo intrappolato','scacco intermedio','difensore eliminato'],
  fai:'Scelta la mossa, fermati e chiediti: quali scacchi, catture e attacchi ha lui dopo? Controlla soprattutto i salti di cavallo e le spinte di pedone.',es:[['fork','Forchette'],['discoveredAttack','Attacchi di scoperta'],['defensiveMove','Mosse difensive']]},
 {id:'occasioni',t:'Approfitta dei suoi errori',tag:['occasione mancata','matto mancato'],
  fai:'Dopo ogni mossa dell’avversario chiediti cosa ha smesso di difendere. Controlla sempre scacchi e catture prima di continuare con il tuo piano.',es:[['advantage','Ottieni vantaggio'],['mateIn2','Matto in 2']]},
 {id:'donna',t:'Tieni a casa la donna',tag:['donna fuori presto'],
  fai:'Nelle prime mosse porta fuori cavalli e alfieri, poi arrocca. La donna esce quando non possono più attaccarla sviluppando un pezzo.',es:[['opening','Esercizi d’apertura']]},
 {id:'apertura',t:'Sistema l’apertura',tag:['sviluppo','centro','arrocco perso','cambio mancato'],
  fai:'Un pedone al centro, due cavalli, due alfieri, arrocco. Non muovere due volte lo stesso pezzo senza un motivo concreto.',es:[['opening','Esercizi d’apertura']]},
 {id:'re',t:'Proteggi il re',tag:['re esposto','scudo del re','matto subito'],
  fai:'Arrocca presto e non spingere i pedoni davanti al re senza motivo. Se ci sono ancora le donne, controlla ogni scacco possibile.',es:[['exposedKing','Re esposto'],['kingsideAttack','Attacchi al re']]},
 {id:'pedoni',t:'Cura i pedoni',tag:['pedone indebolito','pedoni isolati','pedoni doppiati','pedone passato','promozione','scambi in svantaggio'],
  fai:'I pedoni non tornano indietro: prima di spingerne uno, guarda quali case e quali pedoni smette di difendere.',es:[['pawnEndgame','Finali di pedoni'],['advancedPawn','Pedoni avanzati']]}];
const ULTIME=10,num=x=>x.toFixed(1).replace('.',','),volte=n=>n===1?'1 volta':n+' volte',inPartite=n=>n===1?'1 partita':n+' partite';
const esitoMio=p=>p.risultato==='½-½'?'patta':p.risultato==='*'?'':(p.risultato==='1-0')===(p.mio==='b')?'vinta':'persa';
const avversario=p=>(p.mio==='b'?p.nero:p.bianco).nome;
function roadmap(d){
 // dalla piu' recente; solo le partite in cui gioca l'utente
 const P=d.partite.filter(p=>p.errori&&[p.bianco.nome,p.nero.nome].some(n=>n.toLowerCase()===d.utente.toLowerCase()));
 if(!P.length)return'<p class="tenue">La roadmap compare dopo le prime partite analizzate.</p>';
 const E=P.flatMap((p,i)=>p.errori.map(([mossa,tag,calo,san,meglio,pos])=>({p,i,mossa,tag,calo,san,meglio,pos}))),tot=E.reduce((a,e)=>a+e.calo,0)||1;
 const temi=TEMI.map(t=>{const e=E.filter(x=>t.tag.includes(x.tag));return{...t,e,costo:e.reduce((a,x)=>a+x.calo,0),partite:new Set(e.map(x=>x.i)).size}}).filter(t=>t.e.length).sort((a,b)=>b.costo-a.costo);
 let h=`<p class="tenue" style="margin-top:12px">Su ${inPartite(P.length)}, dall’errore che ti costa di più a quello che costa meno.</p>`;
 h+=temi.slice(0,3).map((t,i)=>{
  const nuove=t.e.filter(x=>x.i<ULTIME).length/Math.min(ULTIME,P.length),vecchie=P.length>=ULTIME*2?t.e.filter(x=>x.i>=ULTIME).length/(P.length-ULTIME):null,media=t.e.length/P.length;
  // l'obiettivo parte dalle partite precedenti, cosi' non si sposta mentre migliori
  const meta=Math.max(.1,(vecchie||media)*.7),ok=vecchie!=null&&nuove<=meta;
  const casi=[...t.e].sort((a,b)=>b.calo-a.calo).filter((x,j,v)=>v.findIndex(y=>y.i===x.i)===j).slice(0,3);
  return`<section class="passo"><h3>${i+1}. ${t.t}</h3><div class="costo"><i style="width:${Math.round(t.costo/tot*100)}%"></i></div><p class="tenue">${Math.round(t.costo/tot*100)}% di quello che perdi per errori: ${volte(t.e.length)} in ${inPartite(t.partite)}</p><p>${t.fai}</p>`+
   `<p><strong>Obiettivo:</strong> al massimo ${num(meta)} a partita. ${vecchie==null?`Ora sei a ${num(media)}.`:`Nelle ultime ${ULTIME} sei a ${num(nuove)}, prima eri a ${num(vecchie)}${ok?'. <strong class="v">Raggiunto</strong>':''}.`.replace('..','.')}</p>`+
   `<div class="es">${t.es.map(([s,n])=>`<a href="https://lichess.org/training/${s}" target="_blank" rel="noopener">${n}</a>`).join('')}</div>`+
   `<p class="tenue" style="margin:14px 0 0">I tuoi casi più costosi</p><div class="es">${casi.map(x=>`<button data-vai="${esc(x.p.id)}/${x.mossa}">${esc(x.san)} contro ${esc(avversario(x.p))}</button>`).join('')}</div></section>`}).join('');
 // la stessa mossa sbagliata nella stessa posizione
 const R=new Map();for(const e of E)if(e.pos){const c=e.pos+e.san;R.set(c,[...(R.get(c)||[]),e])}
 const rip=[...R.values()].filter(v=>v.length>=3).sort((a,b)=>b.length*b[0].calo-a.length*a[0].calo).slice(0,3);
 if(rip.length)h+='<h2>Mosse sbagliate che ripeti</h2>'+rip.map(v=>{const n=e=>v.filter(x=>esitoMio(x.p)===e).length,c=v.reduce((a,x)=>a+x.calo,0)/v.length,best=Object.entries(v.reduce((a,x)=>(a[x.meglio]=(a[x.meglio]||0)+1,a),{})).sort((a,b)=>b[1]-a[1])[0][0];
  return`<section class="passo"><h3>${esc(v[0].san)}, meglio ${esc(best)}</h3><p>L’hai giocata ${volte(v.length)}: ${n('vinta')} ${n('vinta')===1?'vinta':'vinte'}, ${n('persa')} ${n('persa')===1?'persa':'perse'}${n('patta')?`, ${n('patta')} ${n('patta')===1?'patta':'patte'}`:''}. Ogni volta costa circa ${num(c)} punti di probabilità di vittoria${c<10?', quindi è un’abitudine da togliere ma non è lei a farti perdere':''}.</p><div class="es"><button data-vai="${esc(v[0].p.id)}/${v[0].mossa}">Guarda la più recente</button></div></section>`}).join('');
 if(temi.length>3)h+='<h2>Dopo</h2>'+temi.slice(3).map(t=>`<div class="altro"><span>${t.t}</span><span class="tenue num">${volte(t.e.length)}, ${Math.round(t.costo/tot*100)}%</span></div>`).join('');
 const senza=E.filter(e=>e.tag==='non chiaro');
 if(senza.length)h+=`<p class="tenue">Per ${senza.length} errori su ${E.length} (${Math.round(senza.reduce((a,x)=>a+x.calo,0)/tot*100)}% del costo) le regole non trovano un motivo, quindi non entrano nella roadmap.</p>`;
 return h}
