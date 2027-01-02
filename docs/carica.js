// "Carica partite nuove": legge Lichess dalla pagina, analizza con lo Stockfish del telefono e spiega
// con le stesse regole Python e la stessa profondita' del server (Pyodide). Il risultato resta sul
// telefono finche' il server non pubblica la stessa partita.
const PROF_TEL=16,QUANTE=20;
let lavoro=null,esito='';   // lavoro: {testo, frazione, fermo, motore}

// ---- archivio sul telefono ----
const archivio=new Promise((ok,no)=>{const r=indexedDB.open('scacchi',1);r.onupgradeneeded=()=>r.result.createObjectStore('partite',{keyPath:'id'});r.onsuccess=()=>ok(r.result);r.onerror=()=>no(r.error)});
archivio.catch(()=>{});
const db=async(modo,f)=>{const d=await archivio;return new Promise((ok,no)=>{const r=f(d.transaction('partite',modo).objectStore('partite'));r.onsuccess=()=>ok(r.result);r.onerror=()=>no(r.error)})};
const locali=()=>db('readonly',s=>s.getAll()).catch(()=>[]);

// elenco del server piu' le partite che esistono solo qui
async function indice(){const d=await json('data/index.json'),note=new Set(d.partite.map(p=>p.id)),t=new Map(d.tag);
 for(const q of await locali()){if(note.has(q.id)){db('readwrite',s=>s.delete(q.id)).catch(()=>{});continue}
  const{mosse,fen,...testa}=q;testa.errori??=[];d.partite.push({...testa,locale:true});
  for(const m of mosse)if(m.motivi&&m.lato===q.mio)t.set(m.motivi[0].tag,(t.get(m.motivi[0].tag)||0)+1)}
 d.partite.sort((a,b)=>(b.data||0)-(a.data||0));d.tag=[...t].sort((a,b)=>b[1]-a[1]);return d}
async function partita(id){try{return await json(`data/${id}.json`)}catch(e){const q=await db('readonly',s=>s.get(id)).catch(()=>null);if(q)return q;throw e}}

// ---- Python nel browser ----
let python=null;
async function avviaPython(){
 const{loadPyodide}=await import('./python/pyodide.mjs'),py=await loadPyodide({indexURL:new URL('python/',location.href.split('#')[0]).href});
 const b=async(u,o)=>{const r=await fetch('python/'+u,o);if(!r.ok)throw Error(u+' '+r.status);return new Uint8Array(await r.arrayBuffer())};
 py.FS.mkdirTree('/app');py.unpackArchive(await b('chess.zip'),'zip',{extractDir:'/app'});
 for(const f of['analizza.py','spiega.py','config.json'])py.FS.writeFile('/app/'+f,await b(f,{cache:'no-cache'}));
 py.runPython(`
import sys, json
sys.path.insert(0, "/app")
import chess, analizza
def leggi(testo): return json.dumps(list(analizza.da_lichess(testo.splitlines())))
def posizioni(testo):
    p = json.loads(testo); b = chess.Board(p["fen"]); out = [b.is_game_over()]
    for u in p["mosse"]: b.push_uci(u); out.append(b.is_game_over())
    return json.dumps(out)
def spiegata(testo): return json.dumps(analizza.pagina(json.loads(testo))[1])
`);
 return py}

// ---- Stockfish, una posizione alla volta ----
function apriMotore(){const w=new Worker('motore/stockfish-17.1-lite-single-03e3232.js');let attesa=null;
 const rompi=()=>{attesa?.no(Error('motore'));attesa=null};w.onerror=rompi;
 w.onmessage=e=>{for(const r of String(e.data).split('\n')){if(!attesa)return;attesa.riga(r)}};
 const aspetta=(cmd,fine,riga)=>new Promise((ok,no)=>{attesa={no,riga:r=>{if(r.startsWith(fine)){attesa=null;ok()}else riga?.(r)}};w.postMessage(cmd)});
 return{chiudi(){rompi();w.terminate()},
  async pronto(){await aspetta('uci','uciok');w.postMessage('setoption name MultiPV value 3');w.postMessage('setoption name Hash value 32');await aspetta('isready','readyok')},
  async valuta(fen,mosse){const l=[];w.postMessage(`position fen ${fen}${mosse.length?' moves '+mosse.join(' '):''}`);
   await aspetta('go depth '+PROF_TEL,'bestmove',r=>{const s=/ score (cp|mate) (-?\d+)/.exec(r),v=/ pv (.+)/.exec(r),p=/ multipv (\d+)/.exec(r);
    if(r.startsWith('info ')&&s&&v&&!/bound/.test(r))l[p?p[1]-1:0]={cp:s[1]==='cp'?+s[2]:null,mate:s[1]==='mate'?+s[2]:null,pv:v[1].trim().split(' ').slice(0,12)}});
   return l.filter(Boolean)}}}

// ---- il bottone ----
function pannelloCarica(){return lavoro?`<p>${esc(lavoro.testo)}</p><progress max="1" value="${lavoro.frazione}"></progress><button data-ferma>Ferma</button>`
 :`<button data-carica>Carica partite nuove</button>${esito?`<p class="tenue" style="margin-top:8px">${esc(esito)}</p>`:''}`}
function stato(testo,frazione){if(!lavoro)return;lavoro.testo=testo;lavoro.frazione=frazione;const p=$('nuove')?.querySelector('p'),b=$('nuove')?.querySelector('progress');
 if(p&&b){p.textContent=testo;b.value=frazione}else if($('nuove'))$('nuove').innerHTML=pannelloCarica()}
const aggiornaElenco=async()=>{if(!G)await elenco()};
function fermaCarica(){if(lavoro){lavoro.fermo=true;lavoro.motore?.chiudi()}}
async function carica(){if(lavoro)return;lavoro={testo:'Cerco su Lichess…',frazione:0};esito='';if($('nuove'))$('nuove').innerHTML=pannelloCarica();
 const io=lavoro;let fatte=0,veglia=null;
 try{
  const[d,cfg]=await Promise.all([indice(),json('python/config.json')]),note=new Set(d.partite.map(p=>p.id));
  const r=await fetch(`https://lichess.org/api/games/user/${encodeURIComponent(cfg.username)}?max=${QUANTE}&perfType=${encodeURIComponent(cfg.tipi)}&opening=true`,{headers:{Accept:'application/x-ndjson'}}).catch(()=>{throw Error('rete')});
  if(r.status===429)throw Error('troppe');if(!r.ok)throw Error('lichess');
  const righe=(await r.text()).split('\n').filter(x=>x.trim()&&!note.has(JSON.parse(x).id));
  if(!righe.length){esito='Nessuna partita nuova.';return}
  stato('Preparo l’analisi: la prima volta scarico circa 20 MB…',0);
  const py=await(python??=avviaPython().catch(e=>{python=null;throw e})),partite=JSON.parse(py.globals.get('leggi')(righe.join('\n')));
  if(!partite.length){esito='Nessuna partita nuova.';return}
  if(io.fermo)return;
  veglia=await navigator.wakeLock?.request('screen').catch(()=>null);
  io.motore=apriMotore();await io.motore.pronto();
  for(const p of partite){const finite=JSON.parse(py.globals.get('posizioni')(JSON.stringify(p))),n=finite.length;p.posizioni=[];
   for(let i=0;i<n;i++){stato(`Partita ${fatte+1} di ${partite.length}: mossa ${Math.ceil(i/2)} di ${Math.ceil((n-1)/2)}`,(fatte+i/n)/partite.length);
    p.posizioni.push(finite[i]?[]:await io.motore.valuta(p.fen,p.mosse.slice(0,i)))}
   const q=JSON.parse(py.globals.get('spiegata')(JSON.stringify(p)));await db('readwrite',s=>s.put(q));fatte++;await aggiornaElenco()}
 }catch(e){if(!io.fermo){console.error(e);esito={rete:'Non riesco a raggiungere Lichess. Controlla la connessione.',troppe:'Lichess chiede di aspettare un minuto, poi riprova.',lichess:'Lichess non risponde. Riprova tra poco.'}[e.message]||'L’analisi si è interrotta. Riprova.'}}
 finally{io.motore?.chiudi();veglia?.release().catch(()=>{});lavoro=null;
  if(fatte)esito=(fatte===1?'1 partita aggiunta.':fatte+' partite aggiunte.')+(esito?' '+esito:'');aggiornaElenco().catch(()=>{})}}
