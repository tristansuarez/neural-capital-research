// ====== Neural Capital Research · app.js (compartido por todas las páginas internas) ======
const TELEGRAM = "https://t.me/neural_capital_research";
const MONO = {family:"Inter, system-ui, sans-serif"};
const C = {rejilla:'rgba(38,48,61,.4)', tenue:'#5c6775', gris:'#8a97a6', oro:'#e8b23a', verde:'#4ec98a', rojo:'#d2566a'};

// ---------- Utilidades ----------
/** Número a la española: N(1234.5,1) -> "1.234,5"; con signo=true añade + o −. */
function N(x, dec=1, signo=false){
  if(x===null || x===undefined || x==='' || isNaN(x)) return '—';
  const s = Math.abs(+x).toLocaleString('es-ES',{minimumFractionDigits:dec, maximumFractionDigits:dec});
  const cero = !/[1-9]/.test(s);
  return (+x<0 && !cero ? '−' : (signo && !cero ? '+' : '')) + s;
}
const MES = ['enero','febrero','marzo','abril','mayo','junio','julio','agosto','septiembre','octubre','noviembre','diciembre'];
const diaDe = f => `${+f.slice(8,10)} de ${MES[+f.slice(5,7)-1]}`;
const mesDe = f => `${MES[+f.slice(5,7)-1]} de ${f.slice(0,4)}`;
const may = t => t ? t[0].toUpperCase()+t.slice(1) : t;
const lista = a => a.length<2 ? a.join('') : a.slice(0,-1).join(', ')+' y '+a[a.length-1];
const tono = v => v>0 ? 'pos' : (v<0 ? 'neg' : '');
const fechaES = f => /^\d{4}-\d\d-\d\d/.test(f||'') ? `${f.slice(8,10)}/${f.slice(5,7)}/${f.slice(0,4)}` : f;
const IC = (lo,hi,dec=2) => (lo===null||lo===undefined) ? 'no evaluable' : `de ${N(lo,dec)} a ${N(hi,dec)}`;
const caja = (html,cls='') => `<div class="chartbox reveal ${cls}">${html}</div>`;
const tabla = (cab,filas,cls='') => `<div class="ops-scroll"><table class="ops ${cls}"><thead><tr>${cab.map(c=>`<th>${c}</th>`).join('')}</tr></thead><tbody>${filas}</tbody></table></div>`;
async function pideJSON(url){
  const r = await fetch(url, {cache:'no-cache'});      // revalida: si no ha cambiado, no se descarga otra vez
  if(!r.ok) throw new Error(url+' '+r.status);
  return r.json();
}
/** Palabras que los textos de Python escriben en mayúsculas para dar énfasis. */
const GRITOS = /(?<![\wÁÉÍÓÚÑáéíóúñ])(DESDE LA ÚLTIMA SESIÓN|A LA VEZ|IGUAL RIESGO|MEDIA|MISM[OA]|ANTES|DESPUÉS|ACTUALES|AVISO|EST[AE]|MAGNITUD|RÉGIMEN|DISTINTOS|ORDENA|CONJUNTO|HOY|ORO|SELECCIÓN|VALIDA|CORTO|CONTRA|MIEDO|EUFORIA|UNA|NO)(?![\wÁÉÍÓÚÑáéíóúñ])/g;
/** Cifras que llegan ya escritas desde Python (-4.1%) a la española (−4,1%). Los miles de N() no se tocan. */
function castellano(raiz){
  const w = document.createTreeWalker(raiz, NodeFilter.SHOW_TEXT, {acceptNode:n=>/^(CODE|SCRIPT|STYLE)$/.test(n.parentElement.tagName)?NodeFilter.FILTER_REJECT:NodeFilter.FILTER_ACCEPT});
  for(let n; n=w.nextNode();){
    const t = n.nodeValue;
    const u = t.replace(GRITOS,(m,_,i)=>/(^|[.:] ?)$/.test(t.slice(0,i)) ? m[0]+m.slice(1).toLowerCase() : m.toLowerCase()).replace(/ — /g,', ').replace(/ · /g,', ').replace(/ vs\.? /g,' frente a ').replace(/(^|[\s(\[;,])-(?=\d)/g,'$1−').replace(/(\d+)\.(\d+)(?![\d.])/g,(m,a,b)=>a==='0'||b.length!==3?a+','+b:m);
    if(u!==t) n.nodeValue = u;
  }
}
/** «Demostrado» es una sola cosa en toda la web: pasa la corrección de su lote y la de todas las pruebas a la vez. */
function exige(doc){
  ((doc&&doc.experimentos)||[]).forEach(e=>(e.figuras||[]).forEach(f=>{
    f.puntos.forEach(p=>{ p.lote = p.sig_fdr; p.sig_fdr = !!p.sig_fdr && (p.global||[]).length>0; });
    const c = f.comp; if(!c) return; const g = c.global||[];
    c.dsh_lote = c.dsh_fdr; c.dsh_fdr = !!c.dsh_fdr && g.includes('Sharpe'); c.ddd_lote = c.ddd_fdr; c.ddd_fdr = !!c.ddd_fdr && g.includes('caída máxima'); }));
  return doc;
}
/** Nombre sin el código interno del experimento ni el recuento: «14 · T15 — volatilidad…» -> «Volatilidad…». */
const limpia = n => may((n||'').replace(/ · media de/,' con media de').replace('GDX vs oro','GDX frente al oro').replace('S&P ↔ oro','bolsa y oro').replace(/ vs (solo )?EE\.UU\./,' frente a solo EE. UU.').replace(/ vs\.? /g,' frente a ').replace(/ · [\d.]+ (eventos|meses)$/,'').replace(/^[A-Z]?\d{0,2} · /,'').replace(/^[A-Zβ][A-Za-z0-9β-]{1,7} — /,'').replace(/ \(\d+ años\)$/,''));

function muestra(){ const a=document.getElementById('app'); if(a) castellano(a); acomoda(); requestAnimationFrame(()=>document.querySelectorAll('.reveal').forEach(e=>e.classList.add('in'))); }

// ---------- Menú ----------
const MENU = [
  ['Modelos', [
    ['', 'Carteras'],
    ['vol_objetivo','Volatilidad objetivo'],['vol_lote2','Volatilidad objetivo, variantes'],['cartera','Construcción de cartera'],['combinaciones','Combinaciones y estacionalidad'],['momentum_tsm','Momentum de serie temporal'],
    ['macro_rotacion','Rotación y filtros macro'],['primas_riesgo','Primas de riesgo'],['mineras_macro','Mineras de oro (macro)'],['hipotesis_nuevas','Momentum, baja volatilidad, tamaño'],['ml_forward','Machine learning'],
    ['', 'Señales'],
    ['figuras_tecnicas','Figuras técnicas, diario'],['figuras_intradia','Figuras técnicas, 1 hora'],['figuras_mensual','Figuras técnicas, mensual'],['pauta_techo','Método de techo'],['hipotesis_clasicas','Hipótesis clásicas'],['sentimiento_vix','Sentimiento extremo (VIX)'],
    ['par_oro_plata','Par oro-plata'],['par_platino_paladio','Par platino-paladio'],['pares_sectores','Pares sectoriales'],['oro_bh','Oro'],['plata_bh','Plata']]],
  ['Volatilidad', [['panel_metales','Panel de metales'],['garch_sp500','S&P 500'],['garch_oro','Oro'],['garch_plata','Plata'],['garch_platino','Platino'],['garch_paladio','Paladio'],['garch_cobre','Cobre'],['vol_implicita_sp500','Implícita, S&P 500'],['vol_implicita_oro','Implícita, oro']]],
  ['Operaciones', [['forward_carteras','Carteras'],['forward_mineras','Selección de mineras'],['koncorde','KONCORDE (S&P 500)']]],
];
const TITULO = Object.fromEntries(MENU.flatMap(g=>g[1]).filter(x=>x[0]));
Object.assign(TITULO, {garch_sp500:'Volatilidad del S&P 500', garch_oro:'Volatilidad del oro', garch_plata:'Volatilidad de la plata', garch_platino:'Volatilidad del platino', garch_paladio:'Volatilidad del paladio', garch_cobre:'Volatilidad del cobre', panel_metales:'Panel de volatilidad de los metales', vol_implicita_sp500:'Volatilidad implícita del S&P 500', vol_implicita_oro:'Volatilidad implícita del oro', forward_carteras:'Carteras en vivo', forward_mineras:'Selección de mineras', koncorde:'KONCORDE en el S&P 500', oro_bh:'Comprar oro y mantener', plata_bh:'Comprar plata y mantener'});
const url = id => `lab.html?id=${id}`;
function navHTML(activo){
  const grupo = ([t, items]) => `<div class="nav-item"><button class="nav-trigger ${items.some(([id])=>id===activo)?'activo':''}" type="button" aria-expanded="false">${t}</button>
      <div class="nav-drop${items.length>12?' doble':''}">${items.map(([id,n])=>id?`<a href="${url(id)}" class="${id===activo?'active':''}">${n}</a>`:`<span class="nav-sec">${n}</span>`).join('').replace(/(<span class="nav-sec">.*?)(?=<span class="nav-sec">|$)/gs,'<div>$1</div>')}</div></div>`;
  const enlace = (id,u,t) => `<a class="nav-link ${activo===id?'activo':''}" href="${u}">${t}</a>`;
  return `<div class="nav-inner">
    <a class="nav-logo" href="index.html">Neural <b>Capital</b> Research</a>
    <button class="nav-hamb" type="button" aria-label="Abrir el menú" aria-expanded="false"><i></i><i></i></button>
    <div class="nav-menu">${enlace('resumen','resumen.html','Resumen')}${MENU.map(grupo).join('')}${enlace('visor','visor.html','Visor')}${enlace('rentabilidades','rentabilidades.html','Rentabilidades')}${enlace('analista','analista.html','Analista')}${enlace('metodologia','metodologia.html','Metodología')}<a class="nav-link" href="${TELEGRAM}" target="_blank" rel="noopener">El canal</a></div></div>`;
}
function mountNav(activo){
  const el = document.getElementById('topnav'); if(!el) return;
  el.className = 'topnav'; el.innerHTML = navHTML(activo);
  const menu = el.querySelector('.nav-menu'), hamb = el.querySelector('.nav-hamb');
  hamb.addEventListener('click', ()=>{ const a = menu.classList.toggle('abierto'); hamb.setAttribute('aria-expanded', a); hamb.classList.toggle('abierto', a); document.body.classList.toggle('con-menu', a); });
  el.querySelectorAll('.nav-trigger').forEach(b=>b.addEventListener('click', ()=>{
    const it = b.parentElement, a = !it.classList.contains('abierto');
    el.querySelectorAll('.nav-item.abierto').forEach(x=>{ x.classList.remove('abierto'); x.firstElementChild.setAttribute('aria-expanded', false); });
    it.classList.toggle('abierto', a); b.setAttribute('aria-expanded', a);
  }));
  document.addEventListener('click', e=>{ if(!e.target.closest('.nav-item')) el.querySelectorAll('.nav-item.abierto').forEach(x=>x.classList.remove('abierto')); });
}

// ---------- Revelado al hacer scroll (metodología) ----------
const _io = ('IntersectionObserver' in window)
  ? new IntersectionObserver(es=>es.forEach(e=>{ if(e.isIntersecting){ e.target.classList.add('in'); _io.unobserve(e.target); } }), {threshold:0.05})
  : null;
function observeReveals(){ document.querySelectorAll('.sreveal:not(.in)').forEach(el=>{ if(_io) _io.observe(el); else el.classList.add('in'); }); }

// ---------- Acomodar a la pantalla ----------
const MOVIL = window.matchMedia('(max-width:700px)');
/** Tablas largas recortadas; en el móvil, las que no caben pasan a una ficha por fila. */
function acomoda(raiz=document){
  raiz.querySelectorAll('table.ops').forEach(t=>{
    const caja = t.parentElement, filas = [...t.tBodies].flatMap(b=>[...b.rows]);
    if(!t.dataset.ok){
      t.dataset.ok = 1;
      const cab = t.tHead ? [...t.tHead.rows[0].cells].map(c=>c.textContent.trim()) : [];
      filas.forEach(r=>{ if(r.cells.length<2) return;
        (r.querySelector('.titulo')||r.cells[0]).classList.add('tit');
        [...r.cells].forEach((c,i)=>{ const x = c.textContent.trim(); if(!c.dataset.l && cab[i]) c.dataset.l = cab[i];
          if(x==='—') c.classList.add('hueco'); if(x.length>26) c.classList.add('ancha'); }); });
      if(filas.length>20){
        t.classList.add('recortada');
        const b = document.createElement('button'); b.type = 'button'; b.className = 'mas'; b.textContent = `Ver las ${filas.length}`;
        b.addEventListener('click',()=>{ t.classList.remove('recortada'); b.remove(); }); caja.after(b);
      }
    }
    if(t.matches('.est,.lista')) return;
    t.classList.remove('fichas');
    if(MOVIL.matches && caja.clientWidth && (caja.scrollWidth>caja.clientWidth+1 || filas.slice(0,6).some(r=>r.offsetHeight>100))) t.classList.add('fichas');
  });
}
document.addEventListener('toggle', e=>{ if(e.target.open) acomoda(e.target); }, true);      // lo cerrado no se puede medir
MOVIL.addEventListener('change', ()=>acomoda());
// ---------- Gráficos ----------
/** Líneas con un eje de fechas común. series: [{nombre,color,datos:[{fecha,valor}],ancho,relleno}] */
function lineas(id, series, {unidad='', base=null, dec=2, leyenda=null}={}){
  const cv = document.getElementById(id); if(!cv || !window.Chart) return;
  const labels = [...new Set(series.flatMap(s=>s.datos.map(p=>p.fecha)))].sort();
  const datasets = series.map(s=>{
    const m = new Map(s.datos.map(p=>[p.fecha,p.valor]));
    return {label:s.nombre, data:labels.map(f=>m.has(f)?m.get(f):null), borderColor:s.color, borderWidth:s.ancho||2,
      pointRadius:0, tension:.1, spanGaps:true, fill:false};
  });
  if(base!==null) datasets.push({label:'base', data:labels.map(()=>base), borderColor:C.tenue, borderWidth:1, borderDash:[5,5], pointRadius:0});
  const pasos = new Set((cv.parentElement.clientWidth<520?[0,.5,1]:[0,.2,.4,.6,.8,1]).map(k=>Math.round(k*(labels.length-1))));
  return new Chart(cv,{type:'line', data:{labels, datasets}, options:{
    responsive:true, maintainAspectRatio:false, interaction:{mode:'index', intersect:false},
    plugins:{legend:{display:leyenda===null?series.length>1:leyenda, labels:{color:C.gris, boxHeight:2, font:MONO, filter:i=>i.text!=='base'}},
      tooltip:{filter:i=>i.dataset.label!=='base' && i.parsed.y!==null,
        callbacks:{title:i=>fechaES(i[0].label), label:c=>` ${c.dataset.label}: ${N(c.parsed.y,dec)}${unidad}`}}},
    scales:{x:{grid:{display:false}, ticks:{color:C.tenue, font:MONO, autoSkip:false, maxRotation:0,
        callback(v,i){ return pasos.has(i) ? (labels.length>400 ? labels[i].slice(0,4) : fechaES(labels[i]).slice(0,5)+(labels.length>200?'/'+labels[i].slice(2,4):'')) : ''; }}},
      y:{grid:{color:C.rejilla}, ticks:{color:C.tenue, font:MONO, callback:v=>N(v, Math.abs(v)<10?2:0)+unidad}}}}});
}
/** Valor por plazo con su banda de confianza. */
function banda(id, puntos, color, {unidad='%', claves=['valor','ic_lo','ic_hi'], ref=0, dec=2, signo=true}={}){
  const cv = document.getElementById(id); if(!cv || !window.Chart) return;
  const [v,lo,hi] = claves, L = puntos.map(p=>p.etiqueta);
  const invis = {borderColor:'transparent', pointRadius:0};
  return new Chart(cv,{type:'line', data:{labels:L, datasets:[
      {...invis, label:'_hi', data:puntos.map(p=>p[hi]), fill:'+1', backgroundColor:'rgba(150,160,175,.14)'},
      {...invis, label:'_lo', data:puntos.map(p=>p[lo]), fill:false},
      {label:'valor', data:puntos.map(p=>p[v]), borderColor:color, borderWidth:2.4, pointRadius:4, pointBackgroundColor:color, tension:.1},
      {label:'_ref', data:L.map(()=>ref), borderColor:C.tenue, borderWidth:1, borderDash:[5,5], pointRadius:0}]},
    options:{responsive:true, maintainAspectRatio:false, plugins:{legend:{display:false},
      tooltip:{filter:i=>i.dataset.label==='valor', callbacks:{label:c=>{ const p=puntos[c.dataIndex]; return ` ${N(p[v],dec,signo)}${unidad} ${IC(p[lo],p[hi],dec)}`; }}}},
      scales:{x:{grid:{color:C.rejilla}, ticks:{color:C.gris, font:MONO}}, y:{grid:{color:C.rejilla}, ticks:{color:C.tenue, font:MONO, callback:x=>N(x,Math.abs(x)<10?1:0)+unidad}}}}});
}
/** Diagrama de bosque en SVG: punto e intervalo de cada fila frente al cero. filas: [{t,v,lo,hi,firme}] */
function bosque(filas, {unidad='', dec=2}={}){
  const ok = filas.filter(f=>f.lo!==null && f.lo!==undefined);
  if(!ok.length) return '';
  let lo = Math.min(0,...ok.map(f=>f.lo)), hi = Math.max(0,...ok.map(f=>f.hi));
  const m = (hi-lo)*.06||1; lo-=m; hi+=m;
  const X = v => (v-lo)/(hi-lo)*100;
  return `<div class="bosque">${ok.map(f=>{
    const col = f.firme ? (f.v>0?C.verde:C.rojo) : C.gris;
    return `<div class="bq-fila" title="${f.t}: ${N(f.v,dec,true)}${unidad} ${IC(f.lo,f.hi,dec)}">
      <div class="bq-t">${f.t}</div>
      <div class="bq-e"><i class="bq-0" style="left:${X(0)}%"></i><i class="bq-ic" style="left:${X(f.lo)}%;width:${X(f.hi)-X(f.lo)}%;background:${col}"></i><i class="bq-p" style="left:${X(f.v)}%;background:${col}"></i></div>
      <div class="bq-v">${N(f.v,dec,true)}${unidad}</div></div>`; }).join('')}</div>`;
}

// ---------- Piezas de un experimento ----------
function veredictoHTML(exp){
  const h = exp.headline, s = exp.significancia || {};
  if(!h) return '';
  const medido = s.p_valor!==null && s.p_valor!==undefined && s.ic90 && s.ic90[0]!==null, quieto = exp.dias_activos===0;
  let cls='v-gris', txt='En curso';
  if(quieto) txt='No ha llegado a operar';
  else if(exp.alerta){ cls='v-bad'; txt='Inflado: faltan las que quebraron'; }
  else if(exp.referencia) txt='Referencia';
  else if(medido){
    if(s.p_valor<=0.10 && h.valor>0){ cls='v-good'; txt='A favor, y no es suerte'; }
    else if(s.p_valor<=0.10 && h.valor<0){ cls='v-rojo'; txt='En contra, y no es suerte'; }
    else { cls='v-bad'; txt='Puede ser suerte'; }
  }
  const cab = `<div class="verdict-top"><div>
      <div class="sharpe-big">${N(h.valor,h.decimales,h.sufijo!=='')}<small>${h.sufijo||''}</small></div>
      <div class="sharpe-lab">${h.etiqueta}</div></div>
      <div class="verdict-tag ${cls}">${txt}</div></div>`;
  if(quieto) return `<div class="verdict reveal">${cab}</div>`;
  if(!medido) return `<div class="verdict reveal">${cab}<div class="nl-cap">${s.etiqueta||''}</div></div>`;
  const [a,b] = s.ic90;
  // el intervalo puede ir en otra unidad que el titular (p. ej. % al mes): el punto solo se pinta si cae en escala
  const mismo = h.valor>=a-1e-9 && h.valor<=b+1e-9;
  return `<div class="verdict reveal">${cab}
    ${bosque([{t:'', v:mismo?h.valor:(a+b)/2, lo:a, hi:b, firme:s.p_valor<=0.10}]).replace('class="bosque"','class="bosque solo"')}
    <div class="nl-cap">Margen del 90%, ${IC(a,b)}. p = ${N(s.p_valor,3)}. Si la barra toca la línea del cero, la suerte basta para explicarlo.</div></div>`;
}
const cardsHTML = e => (e.cards&&e.cards.length) ? `<div class="grid reveal">${e.cards.map(c=>`<div class="card"><div class="k">${c.k}</div><div class="v ${c.tono||''}">${c.v}</div></div>`).join('')}</div>` : '';
function diagHTML(d){
  const lab = {cointegrated:'Cointegrado ahora', coint_pvalue:'p de cointegración', beta:'Ratio de cobertura β', half_life:'Vida media de la reversión'};
  const items = Object.entries(d||{}).filter(([,v])=>v!==null && v!==undefined).map(([k,v])=>
    `<div class="chip">${lab[k]||k}: <b>${k==='cointegrated'?(v?'sí':'no'):k==='half_life'?Math.round(v)+' días':typeof v==='number'?N(v,3):v}</b></div>`);
  return items.length ? `<div class="diag reveal">${items.join('')}</div>` : '';
}
/** Cómo se ha medido, todo junto y plegado al final: la tabla de la posición, si la hay, queda a la vista. */
function posicionHTML(e){ const m = e.id==='forward_carteras' && (e.intro||'').match(/<div class='ops-scroll'.*<\/div>/s); return m ? caja(`<h3>Posición de este mes</h3>${m[0]}`) : ''; }
function notaHTML(e){
  const [gen, ...resto] = (e.intro||'').split("<div class='vf-row'>"), fdr = e.nota_fdr ? e.nota_fdr+' Para darlo por demostrado, aquí se exige además superar el listón de todas las pruebas del laboratorio a la vez.' : '';
  const t = [e.sin_datos&&!e.sin_datos_txt?'':gen.replace(/<b>Posición registrada.*$/s,''), fdr, e.nota].filter(Boolean).map(x=>`<div class="texto">${x}</div>`).join('')
    + resto.map(x=>"<div class='vf-row'>"+x.replace(/<b>(.*?)<\/b>/,(m,n)=>`<b>${limpia(n)}</b>`)).join('') + (e.tickers&&e.tickers.length?`<div class="texto"><b>Valores analizados.</b> ${e.tickers.join(', ')}.</div>`:'');
  return t ? `<details class="medido reveal"><summary>Cómo se ha medido</summary><div class="body">${t}</div></details>` : '';
}
/** Valor con la unidad que le corresponde a cada medida. */
function conUnidad(medida,v){
  if(medida==='caída máxima') return `su peor caída es ${N(Math.abs(v),0)} puntos ${v>0?'menor':'mayor'}`;
  if(medida==='exceso mensual') return `${v>0?'gana':'pierde'} un ${N(Math.abs(v),2)}% al mes`;
  if(medida==='Sharpe') return `${v>0?'paga mejor':'paga peor'} el riesgo`;
  if(/vol/.test(medida)) return `${N(Math.abs(v),1)} puntos ${v>0?'mejor':'peor'} por operación`;
  return `${N(v,1,true)}% a ${medida.replace('sem','semana').replace(/^(\d+) semana$/,(m,n)=>n==='1'?'una semana':n+' semanas').replace(/^1 mes$/,'un mes')}`;
}
const ALERTA = {supervivencia:'<span class="etq etq-av" title="Medido solo sobre empresas que hoy siguen en el índice: las que quebraron faltan, y eso lo infla">faltan las que quebraron</span>'};

/** Qué dicen las tres pruebas de una estrategia: [a favor, palabras]. */
function dichos(f){
  const p = f.puntos[0]||{}, c = f.comp||{}, out = [];
  if(p.sig_fdr) out.push([p.valor>0, p.valor>0?'rinde más':'rinde menos']);
  if(c.dsh_fdr) out.push([c.dsh>0, c.dsh>0?'paga mejor el riesgo':'paga peor el riesgo']);
  if(c.ddd_fdr) out.push([c.ddd>0, c.ddd>0?'cae menos':'cae más']);
  return out;
}
const chipsVeredicto = f => (dichos(f).map(([si,t])=>`<span class="etq ${si?'etq-si':'etq-no'}">${may(t)}</span>`).join(' ') || '<span class="etq">No se distingue de su rival</span>') + (f.alerta?' '+ALERTA[f.alerta]:'');
const nombreRival = r => r.replace(', comprar y mantener','').replace(/ vs\.? /g,' frente a ');
const marca = t => `<b>${t}</b>`;
/** La conclusión de un experimento en una o dos frases. */
function conclusion(e){
  const fs = e.figuras||[], h = e.headline, s = e.significancia||{};
  if(e.sin_datos) return e.sin_datos_txt||e.intro||'Esta prueba no da para un veredicto.';
  if(e.panel){ const a = e.metales.filter(m=>m.aporta).map(m=>'el '+m.nombre.toLowerCase().replace('plata','la plata'));
    return `Los días movidos vienen seguidos de días movidos, y eso permite anticipar cuánto se moverá cada metal. Hacia dónde, no. ${a.length?`El modelo solo mejora a una media sencilla de los últimos días en ${lista(a)}.`:'Una media sencilla de los últimos días lo hace igual de bien que el modelo.'}`; }
  if(fs.length && fs[0].comp){
    const ok = fs.filter(f=>f.puntos[0].sig_fdr||f.comp.dsh_fdr||f.comp.ddd_fdr);
    if(!ok.length) return `${fs.length===1?'No se distingue':`Ninguna de las ${fs.length} se distingue`} de su rival: lo que se ve puede ser suerte.`;
    return `De ${fs.length} probadas, ${ok.length===1?'una muestra':ok.length+' muestran'} una diferencia que la suerte no explica: ${lista(ok.map(f=>`<b>${limpia(f.nombre)}</b> (${lista(dichos(f).map(x=>x[1]))})`))}.`;
  }
  if(fs.length){
    const ok = fs.flatMap(f=>f.puntos.filter(p=>p.sig_fdr).map(p=>({f,p}))), fav = ok.filter(x=>x.p.valor>0&&!x.f.alerta);
    if(!ok.length) return 'Ninguna anticipa nada que la suerte no explique.';
    return [...new Set(ok.map(x=>x.f))].map(f=>{ const ps = ok.filter(x=>x.f===f).map(x=>x.p);
      return `<b>${limpia(f.nombre)}</b>: ${lista(ps.map(p=>conUnidad(p.etiqueta,p.valor)))}${f.alerta?', aunque faltan las empresas que quebraron y eso lo infla':ps.every(p=>p.valor<0)?', al contrario de lo que promete':''}`; }).join('. ')+'.'+(fav.length?'':' Nada de esto sirve como ventaja.');
  }
  if(!h) return '';
  const v = Math.abs(h.valor), azar = s.p_valor!=null && s.p_valor>0.10;
  if(/^garch_/.test(e.id)) return azar||h.valor<=0 ? 'Se puede anticipar cuánto se moverá, no hacia dónde. Pero una media sencilla de los últimos días lo hace igual de bien que el modelo.'
    : `El modelo se equivoca un ${N(v)}% menos que una media sencilla de los últimos días, y ${marca('la suerte no lo explica')}. Dice cuánto se moverá, no hacia dónde.`;
  if(/^vol_implicita/.test(e.id)) return `No. Decidir con el modelo cuándo vender volatilidad sale ${N(v,1)} puntos peor que venderla siempre.`;
  if(e.id==='koncorde') return `Las señales van un ${N(v)}% por ${h.valor<0?'detrás':'delante'} de la bolsa${azar?', una diferencia que puede ser suerte':''}.`;
  if(e.id==='forward_mineras') return `Las cinco elegidas van ${N(v)} puntos por ${h.valor<0?'detrás':'delante'} del conjunto de las mineras. Hasta los dos años no demuestra nada.`;
  if(e.id==='forward_carteras') return `Ajustar la bolsa a la volatilidad va ${N(v)} puntos por ${h.valor<0?'detrás':'delante'} de la bolsa. Hasta los dos años no demuestra nada.`;
  if(e.id==='ml_forward') return `Parece ganar un ${N(v,1)}% al mes, pero solo se prueba con empresas que hoy siguen en el índice. Las que se hundieron no están, y eso lo infla.`;
  if(e.referencia) return 'Sirve de vara de medir: es lo que da no hacer nada.';
  if(e.dias_activos===0) return 'Nunca ha llegado a operar: la relación entre los dos metales no se ha confirmado ni una vez.';
  return azar ? 'No se distingue de no hacer nada.' : 'La diferencia es difícil de explicar por suerte.';
}

const contra = (a,b,u='%',dec=1,mejorAlto=true) => `<b class="${a===b?'':((a>b)===mejorAlto?'pos':'neg')}">${N(a,dec)}${u}</b> <span class="rival">${N(b,dec)}${u}</span>`;
function filaEstrategia(f, conLote){
  const c = f.comp;
  return `<tr><td class="nom"><span class="dot" style="background:${f.color}"></span>${conLote?`<a href="${url(conLote.id)}">${limpia(f.nombre)}</a>`:limpia(f.nombre)}
      <div class="sub">frente a ${nombreRival(c.rival)}, ${Math.round(c.meses/12)} años</div></td>
    <td data-l="Rentab. anual">${contra(c.cagr,c.cagr_r)}</td><td data-l="Caída máx.">${contra(c.dd,c.dd_r)}</td>
    <td data-l="Sharpe">${contra(c.sh,c.sh_r,'',2)}</td><td class="ver">${chipsVeredicto(f)}</td></tr>`;
}
const CAB_EST = ['Estrategia','Rentab. anual','Caída máx.','Sharpe','Qué está demostrado'];
const siNo = (ok,lote) => ok ? 'sí' : lote ? 'no, se queda a las puertas' : 'no';
function loteHTML(exp){
  const fs = exp.figuras;
  const pruebas = fs.flatMap(f=>{
    const p = f.puntos[0], c = f.comp, n = `<td>${limpia(f.nombre)}</td>`;
    const fila = (m,v,u,lo,hi,pv,ok,lote,d) => `<tr>${n}<td>${m}</td><td class="${ok?tono(v):''}">${N(v,d,true)}${u}</td><td class="est-obs">${IC(lo,hi,d)}</td><td>${N(pv,4)}</td><td>${siNo(ok,lote)}</td></tr>`;
    return [fila('Rentabilidad al mes',p.valor,'%',p.ic_lo,p.ic_hi,p.p,p.sig_fdr,p.lote,2), fila('Sharpe',c.dsh,'',c.dsh_lo,c.dsh_hi,c.dsh_p,c.dsh_fdr,c.dsh_lote,2), fila('Caída máxima, puntos',c.ddd,'',c.ddd_lo,c.ddd_hi,c.ddd_p,c.ddd_fdr,c.ddd_lote,1)];
  }).join('');
  return caja(`<h3>Resultados</h3><div class="ch-sub">La estrategia y, en gris, su rival. En verde o rojo, quién salió mejor; la última columna dice si eso está demostrado o puede ser suerte.</div>
      ${tabla(CAB_EST, fs.map(f=>filaEstrategia(f)).join(''),'est')}`)
    + caja(`<h3>Diferencia de Sharpe frente al rival</h3><div class="ch-sub">El punto es lo observado y la barra, su margen. Si toca la línea del cero, la diferencia puede ser suerte.</div>
      ${bosque(fs.map(f=>({t:limpia(f.nombre), v:f.comp.dsh, lo:f.comp.dsh_lo, hi:f.comp.dsh_hi, firme:f.comp.dsh_fdr})))}`)
    + caja(`<details class="plegado"><summary>Todas las pruebas</summary><div class="body">
      ${tabla(['Estrategia','Medida','Diferencia','Margen del 90%','p','Demostrado'],pruebas)}</div></details>`);
}
function matrizHTML(exp){
  const fs = exp.figuras, cols = [...new Set(fs.flatMap(f=>f.puntos.map(p=>p.etiqueta)))];
  const filas = fs.map(f=>`<tr><td class="nom"><span class="dot" style="background:${f.color}"></span>${limpia(f.nombre)}<div class="sub">${N(f.n_eventos,0)} veces ${f.alerta?ALERTA[f.alerta]:''}</div></td>${cols.map(c=>{
      const p = f.puntos.find(x=>x.etiqueta===c);
      if(!p) return '<td class="est-obs">—</td>';
      if(p.ic_lo===null) return `<td class="est-obs" title="Muestra insuficiente">${N(p.valor,1,true)}%<div class="sub">no evaluable</div></td>`;
      return `<td class="${p.sig_fdr?tono(p.valor)+' firme':'flojo'}" title="${IC(p.ic_lo,p.ic_hi)}; p = ${N(p.p,4)}">${N(p.valor,1,true)}%${p.sig_fdr?'<div class="sub">demostrado</div>':''}</td>`;
    }).join('')}</tr>`).join('');
  const det = fs.map((f,i)=>`<details class="plegado fig-det" data-i="${i}"><summary><span><span class="dot" style="background:${f.color}"></span>${limpia(f.nombre)}</span></summary><div class="body">
      <div class="canvas-h" style="height:180px"><canvas id="fig${i}"></canvas></div>
      ${tabla(['Plazo','Ventaja media','Margen del 90%','p','Demostrado','Veces'], f.puntos.map(p=>`<tr><td>${p.etiqueta}</td><td class="${p.sig_fdr?tono(p.valor):''}">${N(p.valor,2,true)}%</td><td class="est-obs">${IC(p.ic_lo,p.ic_hi)}</td><td>${N(p.p,4)}</td><td>${siNo(p.sig_fdr,p.lote)}</td><td class="est-obs">${N(p.n,0)}</td></tr>`).join(''))}</div></details>`).join('');
  return caja(`<h3>Ventaja media por plazo</h3><div class="ch-sub">Cuánto más que de costumbre se movió el precio a favor de la señal. Solo cuenta lo marcado como demostrado; lo demás cabe en la suerte.</div>
      ${tabla(['Señal',...cols],filas,'matriz')}`) + caja(`<h3>Detalle</h3>${det}`);
}
function activaDetalles(exp){
  document.querySelectorAll('.fig-det').forEach(d=>d.addEventListener('toggle',()=>{
    if(!d.open || d.dataset.ok) return; d.dataset.ok = 1;
    const f = exp.figuras[+d.dataset.i]; banda('fig'+d.dataset.i, f.puntos, f.color);
  }));
}
function opsHTML(exp){
  if(!exp.op_cols) return '';
  const cols = exp.op_cols, ops = exp.operaciones || [];
  const celda = (o,c)=>{
    const v = o[c.k];
    if(v===null || v===undefined || v==='') return '<td class="est-obs">—</td>';
    if(c.k==='retorno' || c.k==='indice') return `<td class="${c.k==='retorno'?tono(+v):'est-obs'}">${N(v,1,true)}%</td>`;
    if(c.k==='fecha' || c.k==='fecha_salida') return `<td>${fechaES(v)}</td>`;
    if(c.k==='accion_plata' || c.k==='accion_oro') return `<td class="${/COMPRAR/.test(v)?'pos':/VENDER/.test(v)?'neg':''}">${v}</td>`;
    return `<td>${typeof v==='number'?N(v,2):v}${c.sufijo||''}</td>`;
  };
  const par = exp.id==='par_oro_plata';
  const total = exp.operaciones_total || ops.length;
  return `<div class="opsbox reveal" id="operaciones"><h3>${par?'Veces que se han separado':'Operaciones'}</h3>
    <div class="ch-sub">${par?'Se apunta cuando el precio relativo se aleja mucho de su media.':'Cada señal compra a la apertura siguiente y vende cuando el indicador gira a la baja.'}
      ${total>ops.length?` Se muestran las ${ops.length} últimas de ${N(total,0)}; el resto, en <code>senales_log.csv</code>.`:''}</div>
    ${tabla(cols.map(c=>c.t), ops.length ? ops.map(o=>`<tr>${cols.map(c=>celda(o,c)).join('')}</tr>`).join('') : `<tr><td colspan="${cols.length}" class="ops-empty">Todavía no hay ninguna.</td></tr>`)}</div>`;
}
function horizonteHTML(exp){
  if(exp.horizonte_na) return caja(`<div class="texto">${exp.horizonte_na}</div>`);
  const hz = exp.horizonte; if(!hz || !hz.puntos || !hz.puntos.length) return '';
  const u = hz.unidad||'%';
  return caja(`<h3>${hz.titulo}</h3><div class="ch-sub">${hz.sub}</div><div class="canvas-h" style="height:240px"><canvas id="hz"></canvas></div>
    ${tabla(['Plazo','Media','Margen del 90%','p','Veredicto','Veces'], hz.puntos.map(p=>{
      const sig = p.p!==null && p.p<=0.10;
      return `<tr><td>${p.etiqueta}</td><td class="${sig?tono(p.valor):''}">${N(p.valor,2,true)}${u}</td><td class="est-obs">${IC(p.ic_lo,p.ic_hi)}</td><td>${N(p.p,4)}</td><td>${sig?(p.valor>0?'<b>a favor</b>':'<b>en contra</b>'):'<span class="est-obs">puede ser suerte</span>'}</td><td class="est-obs">${N(p.n,0)}</td></tr>`; }).join(''))}
    ${hz.nota?`<div class="texto" style="margin-top:12px">${hz.nota}</div>`:''}`);
}
function previsionHTML(exp){
  const pv = exp.prevision; if(!pv || !pv.puntos || !pv.puntos.length) return '';
  const u = pv.unidad||'%';
  return caja(`<h3>${pv.titulo}</h3><div class="ch-sub">${pv.sub} Última sesión: ${fechaES(pv.fecha)}.</div>
    <div class="texto"><b>Régimen:</b> ${pv.regimen}</div>
    <div class="canvas-h" style="height:240px"><canvas id="pv"></canvas></div>
    ${tabla(['Plazo','Volatilidad esperada','Margen habitual'], pv.puntos.map(p=>`<tr><td>${p.etiqueta}</td><td>${N(p.vol)}${u}</td><td class="est-obs">de ${N(p.lo)} a ${N(p.hi)}</td></tr>`).join(''))}
    ${pv.nota?`<div class="texto" style="margin-top:12px">${pv.nota}</div>`:''}`);
}
function curvasDe(exp){
  if(exp.curvas) return exp.curvas;
  if(!exp.curva || !exp.curva.length) return null;
  const out = [{nombre:exp.curva_nombre||(exp.curva2?'Modelo':''), color:exp.curva_color||exp.color||C.oro, datos:exp.curva}];
  if(exp.curva2 && exp.curva2.datos) out.push({nombre:exp.curva2.nombre||'Referencia', color:C.gris, datos:exp.curva2.datos, ancho:1.6});
  return out;
}

// ---------- Panel de volatilidad de metales ----------
function panelHTML(exp){
  const u = exp.unidad||'%', ms = exp.metales;
  return caja(`<h3>${exp.prev_titulo}</h3><div class="ch-sub">${exp.prev_sub}</div><div class="canvas-h"><canvas id="pvpanel"></canvas></div>
      ${tabla(['Metal','Espera ahora (1 día)','Media de largo plazo'], ms.map(m=>`<tr><td><span class="dot" style="background:${m.color}"></span><a href="lab.html?id=garch_${m.metal}">${m.nombre}</a></td><td>${N(m.actual)}${u}</td><td class="est-obs">${N(m.largo_plazo)}${u}</td></tr>`).join(''))}`)
    + caja(`<h3>${exp.hist_titulo}</h3><div class="ch-sub">${exp.hist_sub}</div><div class="canvas-h"><canvas id="histpanel"></canvas></div>`) + notaHTML(exp);
}
function dibujaPanel(exp){
  const cv = document.getElementById('pvpanel');
  if(cv && window.Chart) new Chart(cv,{type:'line', data:{labels:exp.plazos, datasets:exp.metales.map(m=>({label:m.nombre, data:m.prev.map(p=>p.vol), borderColor:m.color, backgroundColor:m.color, borderWidth:2.4, pointRadius:3, tension:.1}))},
    options:{responsive:true, maintainAspectRatio:false, interaction:{mode:'index',intersect:false}, plugins:{legend:{labels:{color:C.gris, boxHeight:2, font:MONO}}, tooltip:{callbacks:{label:c=>` ${c.dataset.label}: ${N(c.parsed.y)}%`}}},
      scales:{x:{grid:{color:C.rejilla}, ticks:{color:C.gris, font:MONO}}, y:{grid:{color:C.rejilla}, ticks:{color:C.tenue, font:MONO, callback:v=>v+'%'}}}}});
  lineas('histpanel', exp.metales.map(m=>({nombre:m.nombre, color:m.color, datos:m.hist||[], ancho:1.4})), {unidad:'%', dec:1});
}

// ---------- Página de un experimento ----------
function render(exp){
  const app = document.getElementById('app');
  const t = TITULO[exp.id]||exp.etiqueta||'';
  document.title = `${t}. Neural Capital Research`;
  const cab = `<h1 class="model-title">${t}</h1><p class="lead">${conclusion(exp)}</p>`;
  if(exp.panel){ app.innerHTML = cab + panelHTML(exp); dibujaPanel(exp); return muestra(); }
  if(exp.figuras && exp.figuras.length){
    app.innerHTML = cab + (exp.figuras[0].comp ? loteHTML(exp) : matrizHTML(exp)) + horizonteHTML(exp) + notaHTML(exp);
    activaDetalles(exp);
  }else{
    const cs = curvasDe(exp);
    app.innerHTML = cab
      + veredictoHTML(exp) + cardsHTML(exp) + posicionHTML(exp) + diagHTML(exp.diagnostico) + previsionHTML(exp)
      + (cs ? caja(`<h3>${exp.curva_titulo||'Curva de capital fuera de muestra'}</h3><div class="ch-sub">${exp.curva_sub||''}</div><div class="canvas-h"><canvas id="eq"></canvas></div>${exp.tabla||''}`) : (exp.tabla?caja(exp.tabla):''))
      + opsHTML(exp) + horizonteHTML(exp) + notaHTML(exp);
    if(cs) lineas('eq', cs, {unidad:exp.curva_unidad||'×', base:exp.curva_base===undefined?1:exp.curva_base});
    if(exp.prevision) banda('pv', exp.prevision.puntos, exp.prevision.color||C.oro, {claves:['vol','lo','hi'], ref:exp.prevision.largo_plazo, dec:1, signo:false});
  }
  if(exp.horizonte && exp.horizonte.puntos) banda('hz', exp.horizonte.puntos, exp.color||C.oro, {unidad:exp.horizonte.unidad||'%'});
  muestra();
}
const vacio = (t,x) => `<div class="empty"><b>${t}</b>${x}</div>`;
async function cargaDoc(){
  const meta = document.getElementById('meta'), aviso = document.getElementById('aviso');
  try{
    const doc = exige(await pideJSON('resultados.json'));
    if(meta) meta.textContent = 'Actualizado el ' + diaDe(doc.generado) + ' de ' + doc.generado.slice(0,4);
    const malas = [...((doc.salud||{}).faltan||[]).map(x=>'no se ha podido calcular '+x), ...((doc.salud||{}).avisos||[])];
    if(aviso){
      aviso.style.display = (doc.sintetico || malas.length) ? '' : 'none';
      const t = document.getElementById('aviso-txt');
      if(t) t.textContent = (doc.sintetico?'Datos sintéticos de verificación: no son reales. ':'') + (malas.length?'En esta ejecución: '+malas.map(x=>x.replace(/\.$/,'')).join('; ')+'.':'');
    }
    return doc;
  }catch(e){
    if(meta) meta.textContent = ''; if(aviso) aviso.style.display = 'none';
    document.getElementById('app').innerHTML = vacio('No se han podido cargar los resultados','Prueba a recargar la página dentro de unos minutos.');
    return null;
  }
}
async function initLab(){
  const viejos = {garch_vol:'garch_oro', figuras:'figuras_tecnicas'};
  let id = new URLSearchParams(location.search).get('id') || 'forward_carteras';
  id = viejos[id] || id;
  mountNav(id);
  const doc = await cargaDoc(); if(!doc) return;
  const exp = doc.experimentos.find(e=>e.id===id);
  if(!exp){ document.getElementById('app').innerHTML = vacio('No disponible hoy','Este experimento no está en la última ejecución del laboratorio, normalmente porque Yahoo no sirvió los datos. Vuelve a probar mañana.'); return; }
  render(exp);
  if(location.hash==='#operaciones') setTimeout(()=>{ const o=document.getElementById('operaciones'); if(o) o.scrollIntoView({behavior:'smooth'}); },300);
}

// ---------- Resumen: qué sobrevive ----------
function vivoHTML(exps){
  const e = id => exps.find(x=>x.id===id), tarj = [];
  const pon = (id,t,v,rival,sub) => tarj.push(`<a class="vivo" href="lab.html?id=${id}"><div class="k">${t}</div><div class="v ${tono(v)}">${N(v,1,true)}<small> pts</small></div><div class="s">frente a ${rival}<br>${sub}</div></a>`);
  const m = e('forward_mineras'), c = e('forward_carteras'), k = e('koncorde');
  const D = x => (x && x.resumen_vivo && x.resumen_vivo.difs) || {};
  if(D(m).mineras!==undefined) pon('forward_mineras','Selección de mineras',D(m).mineras,'GDX',`${m.resumen_vivo.meses} meses`);
  const nom = {V1:'Volatilidad objetivo', B3:'Defensivos y oro', C4:'Bolsa 60 / bonos 40'};
  Object.entries(D(c)).forEach(([id,v])=>pon('forward_carteras',nom[id]||id,v,'S&P 500',`${c.resumen_vivo.meses} meses`));
  if(D(k).koncorde!==undefined) pon('koncorde','Señales KONCORDE',D(k).koncorde,'S&P 500',`${N(k.resumen_vivo.operaciones,0)} señales`);
  return tarj.length ? `<div class="vivos reveal">${tarj.join('')}</div>` : '';
}
/** El último año de un valor, con la última semana iluminada. */
function trazo(x, dias=5){
  const c = x.cierres, W=600, H=150, lo=Math.min(...c), hi=Math.max(...c), n=c.length, X=i=>i/(n-1)*W, Y=v=>10+(1-(v-lo)/(hi-lo||1))*(H-20), col = x.dir>0?C.verde:C.rojo;
  const camino = (a,b) => c.slice(a,b).map((v,i)=>`${i?'L':'M'}${X(a+i).toFixed(1)} ${Y(v).toFixed(1)}`).join(''), k=n-1-dias, g='g'+x.ticker.replace(/\W/g,'');
  return `<div class="trazo"><svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img" aria-label="Precio del último año">
      <defs><linearGradient id="${g}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${C.oro}" stop-opacity=".28"/><stop offset="1" stop-color="${C.oro}" stop-opacity="0"/></linearGradient></defs>
      <path d="${camino(0,n)}L${W} ${H}L0 ${H}Z" fill="url(#${g})"/>
      <path d="${camino(0,k+1)}" class="l" stroke="${C.oro}"/><path d="${camino(k,n)}" class="l f" stroke="${col}"/></svg>
    <div class="pie"><span>${mesDe(x.fechas[0])}</span><span>${N(c[n-1], c[n-1]<100?2:0)} $</span></div></div>`;
}
/** La lista de la semana, una ventana por valor. */
function miraHTML(r){
  const cuando = r.desde.slice(0,7)===r.hasta.slice(0,7) ? `Del ${+r.desde.slice(8)} al ${diaDe(r.hasta)}` : `Del ${diaDe(r.desde)} al ${diaDe(r.hasta)}`, k = r.items.length;
  const niv = x => (x.niveles||[]).filter(z=>z.nivel).map(z=>`${z.nombre} en ${N(z.nivel,z.nivel<100?2:0)} $`).join('. ');
  return `<h1 class="model-title">Qué mirar esta semana</h1>
    <p class="lead">${k ? `${cuando}. De ${N(r.examinados,0)} empresas, mineras y materias primas, ${k===1?'esta es la que se ha salido':'estas son las que se han salido'} de lo normal. Casi siempre hay una noticia detrás.` : `${cuando} no se ha salido nada de lo normal entre las ${N(r.examinados,0)} empresas, mineras y materias primas que se revisan.`}</p>
    ${k?`<div class="miras">${r.items.map(x=>`<article class="mira" id="${x.ticker}"><div class="mira-cab"><div><h3>${x.nombre}</h3><div class="sub">${x.clase==='materia'?'Materia prima':`${x.ticker}, ${x.sector}`}</div></div><div class="mira-v ${tono(x.r)}">${N(x.r*100,0,true)}%</div></div>
      ${trazo(x)}<p>${x.frase}${niv(x)?` ${niv(x)}.`:''}</p><div class="botones"><a class="bot" href="${x.noticias}" target="_blank" rel="noopener">Noticias</a><a class="bot" href="visor.html?v=${x.ticker}">Gráfico</a></div></article>`).join('')}</div>`:''}
    ${(r.anteriores||[]).length?`<h2 class="sec">Semanas anteriores</h2><p class="sec-sub">Qué hizo cada una en el mes siguiente, junto a la bolsa.</p>${caja(tabla(['Valor','Semana','Qué pasó','Después','Bolsa'],r.anteriores.map(x=>`<tr><td class="nom">${x.nombre}</td><td>${fechaES(x.fecha)}</td><td>${x.dir>0?'Subió':'Cayó'}</td><td class="${tono(x.r)}">${N(x.r*100,1,true)}%${x.completo?'':' por ahora'}</td><td class="est-obs">${N(x.rr*100,1,true)}%</td></tr>`).join('')))}`:''}`;
}
async function initResumen(){
  mountNav('resumen');
  const [doc, radar] = await Promise.all([cargaDoc(), pideJSON('radar.json').catch(()=>null)]); if(!doc) return;
  const exps = doc.experimentos, g = doc.global || {supervivientes:[], por_experimento:{}}, esVol = x => /^garch_/.test(x.id);
  const filas = lista_ => { const m = new Map();
    lista_.forEach(x=>{ const k=x.id+'|'+x.nombre; if(!m.has(k)) m.set(k,{...x, v:[]}); m.get(k).v.push(x); });
    return [...m.values()].map(x=>`<tr><td class="nom"><a href="${url(x.id)}">${limpia(x.nombre)}</a><div class="sub">${TITULO[x.id]||x.experimento}</div></td><td class="val ${tono(x.valor)}">${may(lista(x.v.map(y=>conUnidad(y.medida,y.valor))))}</td></tr>`).join(''); };
  const favor = g.supervivientes.filter(x=>x.favor), contraL = g.supervivientes.filter(x=>!x.favor), otros = favor.filter(x=>!x.alerta&&!esVol(x)), sucios = favor.filter(x=>x.alerta);
  const plazo = m => m.replace('1 día','un día').replace('1 sem','una semana').replace('2 sem','dos semanas').replace('1 mes','un mes').replace('3 meses','tres meses');
  const filaVol = exps.filter(esVol).map(e=>{ const t = favor.filter(x=>x.id===e.id), v = ['1 día','1 mes'].map(h=>t.find(x=>x.medida===h)).filter(Boolean); if(!t.length) return '';
    return `<tr><td class="nom"><a href="${url(e.id)}">Prever cuánto se moverá</a><div class="sub">${TITULO[e.id]}</div></td><td class="val pos">Se equivoca ${lista((v.length?v:t.slice(0,1)).map((x,i)=>`un ${N(x.valor,0)}%${i?'':' menos'} a ${plazo(x.medida)}`))} que una media de los últimos días</td></tr>`; }).join('');
  const grupos = exps.filter(e=>g.por_experimento[e.id]).map(e=>{ const fs = g.supervivientes.filter(x=>x.id===e.id); return {id:e.id, t:TITULO[e.id]||e.etiqueta, n:g.por_experimento[e.id], a:fs.filter(x=>x.favor).length, b:fs.filter(x=>!x.favor).length}; });
  const CAB = ['Qué','Resultado'];
  document.getElementById('app').innerHTML = `${radar?miraHTML(radar):''}
    <h2 class="sec">Operaciones en vivo</h2><p class="sec-sub">Ventaja acumulada con dinero ficticio, apuntada antes de conocer el resultado. Hasta los dos años no demuestra nada.</p>
    ${vivoHTML(exps)}
    <h2 class="sec">Qué queda en pie</h2><p class="sec-sub">${N(g.pruebas,0)} pruebas después: se puede prever cuánto se moverá el mercado, no hacia dónde. Hay formas de caer menos, pero ninguna ha demostrado ser mejor negocio que comprar y mantener.</p>
    ${caja(tabla(CAB,(filaVol+filas(otros))||'<tr><td colspan="2">Nada.</td></tr>','largo'))}
    ${sucios.length?`<h2 class="sec">A favor, pero con trampa</h2><p class="sec-sub">Solo se puede probar con empresas que hoy siguen en el índice. Las que se hundieron faltan, y su ausencia fabrica el resultado.</p>${caja(tabla(CAB,filas(sucios),'largo'))}`:''}
    ${contraL.length?`<h2 class="sec">Lo que sale al revés</h2><p class="sec-sub">Ideas razonables que costaron dinero frente a la alternativa más simple.</p>${caja(tabla(CAB,filas(contraL),'largo'))}`:''}
    <h2 class="sec">Todo lo probado</h2>
    ${caja(tabla(['Modelo','Pruebas','A favor','En contra'],grupos.map(q=>`<tr><td class="nom"><a href="${url(q.id)}">${q.t}</a></td><td>${q.n}</td><td class="${q.a?'pos':'est-obs'}">${q.a||'—'}</td><td class="${q.b?'neg':'est-obs'}">${q.b||'—'}</td></tr>`).join(''),'largo'))}`;
  muestra();
  if(location.hash){ const d = document.getElementById(decodeURIComponent(location.hash.slice(1))); if(d) setTimeout(()=>d.scrollIntoView({block:'center'}),150); }
}

// ---------- Comparador de estrategias ----------
async function initComparador(){
  mountNav('rentabilidades');
  const doc = await cargaDoc(); if(!doc) return;
  const todas = doc.experimentos.flatMap(e=>(e.figuras||[]).filter(f=>f.comp).map(f=>({f, e})));
  const app = document.getElementById('app');
  const vistas = {
    bolsa: ['Frente a la bolsa', x=>/S&P 500/.test(x.f.comp.rival)],
    demostradas: ['Con algo demostrado', x=>x.f.puntos[0].sig_fdr||x.f.comp.dsh_fdr||x.f.comp.ddd_fdr],
    todas: ['Todas', ()=>true]};
  let vista = 'bolsa', col = 3, asc = false;
  app.innerHTML = `<h1 class="model-title">Rentabilidades</h1>
    <p class="lead">Las ${todas.length} estrategias del laboratorio, cada una contra el rival que le corresponde, netas de costes y con el efectivo remunerado.</p>
    ${caja(`<h3>Rentabilidad y caída máxima</h3><div class="ch-sub">Cada punto es una estrategia. Arriba, más rentable; a la derecha, menos caída. El rombo dorado es comprar la bolsa y mantener. En verde y en rojo, lo que no se explica por suerte.</div><div class="canvas-h" style="height:340px"><canvas id="nube"></canvas></div>`)}
    ${caja(`<div class="tf-toggle" id="vistas">${Object.entries(vistas).map(([k,[t]])=>`<button class="tf-btn ${k===vista?'active':''}" data-v="${k}">${t}</button>`).join('')}</div>
      <div class="ch-sub" style="margin-top:12px">La estrategia y, en gris, su rival. Pulsa una columna para ordenar.</div><div id="tabla-est"></div>`)}`;
  const pinta = () => {
    const filas = todas.filter(vistas[vista][1]).sort((a,b)=>{
      const k = x => { const c=x.f.comp; return [0, c.cagr-c.cagr_r, c.dd-c.dd_r, c.sh-c.sh_r][col]; };
      return (k(a)-k(b))*(asc?1:-1);
    });
    const d = document.getElementById('tabla-est');
    d.innerHTML = tabla(CAB_EST.map((t,i)=>i>=1&&i<=3?`<button class="orden" data-c="${i}">${t}${i===col?(asc?' ▲':' ▼'):''}</button>`:t), filas.map(x=>filaEstrategia(x.f,x.e)).join('')||`<tr><td colspan="5" class="ops-empty">Ninguna.</td></tr>`,'est');
    castellano(d); acomoda(d);
    d.querySelectorAll('.orden').forEach(b=>b.addEventListener('click',()=>{ const c=+b.dataset.c; asc = c===col ? !asc : false; col = c; pinta(); }));
  };
  document.querySelectorAll('#vistas .tf-btn').forEach(b=>b.addEventListener('click',()=>{ vista=b.dataset.v; document.querySelectorAll('#vistas .tf-btn').forEach(x=>x.classList.toggle('active',x===b)); pinta(); }));
  pinta();
  const nube = todas.filter(vistas.bolsa[1]), cv = document.getElementById('nube');
  if(cv && window.Chart && nube.length){
    const ref = nube.reduce((a,b)=>b.f.comp.meses>a.f.comp.meses?b:a).f.comp;
    new Chart(cv,{type:'scatter', data:{datasets:[
        {label:'Estrategias', data:nube.map(x=>({x:x.f.comp.dd, y:x.f.comp.cagr, n:limpia(x.f.nombre)})), pointRadius:5, pointHoverRadius:7, backgroundColor:nube.map(({f})=>{ const ok=[[f.puntos[0].sig_fdr,f.puntos[0].valor],[f.comp.dsh_fdr,f.comp.dsh],[f.comp.ddd_fdr,f.comp.ddd]].filter(x=>x[0]).map(x=>x[1]); return !ok.length?'rgba(138,151,166,.75)':ok.some(v=>v<0)?C.rojo:C.verde; })},
        {label:'S&P 500', data:[{x:ref.dd_r, y:ref.cagr_r, n:'S&P 500, comprar y mantener'}], pointStyle:'rectRot', pointRadius:9, pointHoverRadius:11, backgroundColor:C.oro}]},
      options:{responsive:true, maintainAspectRatio:false, plugins:{legend:{display:false}, tooltip:{callbacks:{label:c=>` ${c.raw.n}: ${N(c.raw.y)}% anual, caída ${N(c.raw.x)}%`}}},
        scales:{x:{title:{display:true,text:'Caída máxima',color:C.gris,font:MONO}, grid:{color:C.rejilla}, ticks:{color:C.tenue,font:MONO,callback:v=>N(v,0)+'%'}}, y:{title:{display:true,text:'Rentabilidad anual',color:C.gris,font:MONO}, grid:{color:C.rejilla}, ticks:{color:C.tenue,font:MONO,callback:v=>N(v,0)+'%'}}}}});
  }
  muestra();
}

// ---------- Visor de gráficos (velas y figuras dibujadas) ----------
const color = v => getComputedStyle(document.documentElement).getPropertyValue('--'+v).trim(), suave = c => c;
const V = {g:null, v:{}, tf:'diario', tk:null, todos:[], hl:-1}, TFS = ['diario','intradia','mensual'];
async function initVisor(){
  mountNav('visor');
  const app = document.getElementById('app'); let res;
  try{ let sem; [V.g,sem,res] = await Promise.all([pideJSON('graficos.json'), pideJSON('graficos_semana.json').catch(()=>null), pideJSON('resultados.json').then(exige).catch(()=>null)]);
    V.g.diario = V.g.diario||{}; if(sem) for(const [t,v] of Object.entries(sem.valores)) V.g.diario[t] = {fechas:sem.fechas, ...v}; }      // materias primas, mineras y grandes valores
  catch(e){ app.innerHTML = vacio('Los gráficos no están listos','Vuelve a mirar dentro de unas horas.'); return; }
  const ver = id => { const e = res && res.experimentos.find(x=>x.id===id); return Object.fromEntries(((e&&e.figuras)||[]).map(f=>[f.tipo,f.puntos.filter(p=>p.sig_fdr)])); };
  V.v = {diario:ver('figuras_tecnicas'), intradia:ver('figuras_intradia'), mensual:ver('figuras_mensual')};
  const nombre = t => { const d = TFS.map(k=>(V.g[k]||{})[t]).find(x=>x&&x.nombre&&x.nombre!==t); return d ? d.nombre : t; }, orden = ['Materias primas','Empresas','Mineras de oro y plata'];
  V.todos = [...new Set(TFS.flatMap(k=>Object.keys(V.g[k]||{})))].map(t=>({t, n:nombre(t), g:((V.g.diario||{})[t]||{}).grupo||'Empresas'})).sort((a,b)=>orden.indexOf(a.g)-orden.indexOf(b.g)||a.n.localeCompare(b.n,'es'));
  app.innerHTML = `<h1 class="model-title">Visor de gráficos</h1>
    <p class="lead">Las figuras que marcan los manuales, dibujadas con reglas fijas sobre el precio real.</p>
    <div class="visor-controls"><div class="tk-combo"><input id="tk-input" type="text" placeholder="Buscar" autocomplete="off" spellcheck="false" aria-label="Buscar valor"><div id="tk-list" class="tk-list" hidden></div></div>
      <div class="tf-toggle" id="tf">${[['diario','Diario'],['intradia','Intradía'],['mensual','Mensual']].map(([k,t])=>`<button type="button" class="tf-btn" data-t="${k}">${t}</button>`).join('')}</div></div>
    <div class="chartbox visor-caja"><div id="caja"><canvas id="velas"></canvas></div></div><div id="leyenda"></div>`;
  document.getElementById('tf').addEventListener('click', e=>{ const b = e.target.closest('[data-t]'); if(b){ V.tf = b.dataset.t; pintaVisor(); } });
  const inp = document.getElementById('tk-input'), lis = document.getElementById('tk-list'), cierra = () => { lis.hidden = true; inp.value = (V.todos.find(x=>x.t===V.tk)||{}).n||''; };
  const abre = q => { const k = norma(q), l = V.todos.filter(x=>!k||norma(x.n).includes(k)||x.t.toLowerCase().startsWith(k)); let g = '';
    lis.innerHTML = l.length ? l.map(x=>`${x.g!==g?`<div class="tk-sec">${g=x.g}</div>`:''}<div class="tk-opt${x.t===V.tk?' sel':''}" data-tk="${x.t}">${x.n}${x.n!==x.t&&x.g!=='Materias primas'?` <span>${x.t}</span>`:''}</div>`).join('') : '<div class="tk-sec">No está</div>'; lis.hidden = false; V.hl = -1; };
  const elige = t => { V.tk = t; cierra(); inp.blur(); pintaVisor(); };
  inp.addEventListener('focus', ()=>{ inp.select(); abre(''); const s = lis.querySelector('.sel'); if(s) lis.scrollTop = s.offsetTop-90; }); inp.addEventListener('input', ()=>abre(inp.value));
  inp.addEventListener('keydown', e=>{ const o = [...lis.querySelectorAll('.tk-opt')];
    if(e.key==='ArrowDown'||e.key==='ArrowUp'){ e.preventDefault(); V.hl = Math.max(0,Math.min(o.length-1,V.hl+(e.key==='ArrowDown'?1:-1))); o.forEach((x,i)=>x.classList.toggle('hl',i===V.hl)); if(o[V.hl]) o[V.hl].scrollIntoView({block:'nearest'}); }
    else if(e.key==='Enter'){ e.preventDefault(); const x = o[V.hl]||o[0]; if(x) elige(x.dataset.tk); } else if(e.key==='Escape'){ cierra(); inp.blur(); } });
  lis.addEventListener('click', e=>{ const o = e.target.closest('.tk-opt'); if(o) elige(o.dataset.tk); });
  document.addEventListener('click', e=>{ if(!e.target.closest('.tk-combo') && !lis.hidden) cierra(); });
  const q = (new URLSearchParams(location.search).get('v')||'').toUpperCase(), esta = t => V.todos.some(x=>x.t===t), algo = t => { const d = (V.g.diario||{})[t]; return d && (d.figuras||[]).length+(d.vigentes||[]).length; };
  V.tk = esta(q) ? q : ['AAPL','GOOGL','AMZN','GLD'].find(algo)||(V.todos[0]||{}).t||null; cierra();
  pintaVisor(); let t; window.addEventListener('resize', ()=>{ clearTimeout(t); t = setTimeout(pintaVisor,150); });
}
const norma = t => (t||'').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'').trim();
function pintaVisor(){
  const hay = TFS.filter(k=>(V.g[k]||{})[V.tk]), ley = document.getElementById('leyenda'); if(!hay.includes(V.tf)) V.tf = hay[0]||'diario';
  const G = V.g[V.tf]||{}; 
  document.querySelectorAll('#tf button').forEach(b=>{ b.classList.toggle('active',b.dataset.t===V.tf); b.hidden = !hay.includes(b.dataset.t); }); document.getElementById('tf').hidden = hay.length<2;
  if(!G[V.tk]){ dibuja(null); ley.innerHTML = '<p class="nota">Hoy no han llegado los datos. Vuelve a mirar mañana.</p>'; return; }
  const d = ventana(G[V.tk]); dibuja(d);
  const ver = V.v[V.tf]||{}, prec = x => N(x, x<100?2:0)+' $';
  const medido = t => { const v = ver[t]; return !v ? '' : v.length ? ` Medido en 60 valores: ${v.map(p=>conUnidad(p.etiqueta,p.valor)).join(', ')}.` : ' Medido en 60 valores, no anticipa nada.'; };
  const hechas = (d.figuras||[]).slice().reverse().map(f=>{ const r = f.trazos.find(t=>t.k==='rompe'); return `<li><span class="punto" style="background:${suave(f.color)}"></span><b>${f.nombre}</b>, ${diaVela(d.fechas[f.break])}, a ${prec(r.y)}${f.toques>2?`, tras ${f.toques} toques`:''}.<span class="est-obs">${medido(f.tipo)}</span></li>`; });
  const vivas = (d.vigentes||[]).filter(v=>v.nivel).map(v=>`<li><b>${v.nombre}</b> en ${prec(v.nivel)}, con ${v.toques} toques.</li>`);
  const corta = d.velas.length<G[V.tk].velas.length, fondo = G[V.tk].grupo==='Materias primas' ? `Precio del fondo ${V.tk}, que invierte en ello. ` : '';
  ley.innerHTML = (vivas.length?caja(`<h3>Sigue en pie</h3><ul class="llana">${vivas.join('')}</ul>`):'') + (hechas.length?caja(`<h3>Ya se ha roto</h3><ul class="llana">${hechas.join('')}</ul>`):'') + (!vivas.length&&!hechas.length?caja('<p class="texto">Ahora mismo no hay ninguna figura que cumpla las reglas. Es lo normal.</p>'):'')
    + (fondo||corta?`<p class="sec-sub" style="margin-top:14px">${fondo}${corta?'En una pantalla más ancha cabe el periodo entero.':''}</p>`:'');
  castellano(ley); ley.querySelectorAll('.reveal').forEach(x=>x.classList.add('in'));
}
const diaVela = f => /^\d{4}-\d\d-\d\d/.test(f||'') ? `el ${diaDe(f)}` : f||'';
/** En pantallas estrechas, las últimas velas que se distinguen (3,2 px cada una) y las figuras que caben enteras. */
function ventana(d){
  const ini = d.velas.length - Math.floor((document.getElementById('caja').clientWidth-58)/3.2); if(ini<=0) return d;
  const mueve = t => { const u = {...t}; ['x','x0','x1'].forEach(k=>{ if(k in u) u[k]-=ini; }); if(u.p) u.p = u.p.map(([x,y])=>[x-ini,y]); return u; };
  const desde = f => Math.min(...f.trazos.flatMap(t=>t.p?t.p.map(p=>p[0]):['x','x0'].filter(k=>k in t).map(k=>t[k])));
  const figs = l => (l||[]).filter(f=>desde(f)>=ini).map(f=>({...f, break:f.break-ini, trazos:f.trazos.map(mueve)}));
  const viv = (d.vigentes||[]).map(f=>({...f, trazos:f.trazos.map(mueve).filter(t=>!('x' in t)||t.x>=0).map(t=>{ if('x0' in t && t.x0<0){ if(t.k==='linea') t.y0 += (t.y1-t.y0)*(-t.x0)/(t.x1-t.x0); t.x0 = 0; } return t; })}));
  return {velas:d.velas.slice(ini), fechas:d.fechas&&d.fechas.slice(ini), figuras:figs(d.figuras), vigentes:viv};
}
function dibuja(d){
  const cv = document.getElementById('velas'), W = document.getElementById('caja').clientWidth||800, H = W<560?320:440, dpr = window.devicePixelRatio||1, x = cv.getContext('2d');
  cv.width = W*dpr; cv.height = H*dpr; cv.style.width = W+'px'; cv.style.height = H+'px'; x.setTransform(dpr,0,0,dpr,0,0); x.clearRect(0,0,W,H);
  if(!d || !d.velas || !d.velas.length) return;
  const K = Object.fromEntries(['tinta','suave','linea','sube','baja','gris','papel','marca'].map(k=>[k,color(k)])), vs = d.velas, n = vs.length, R = 54, B = 26, T = 8, todas = [...(d.figuras||[]),...(d.vigentes||[])];
  let lo = Math.min(...vs.map(v=>v[2])), hi = Math.max(...vs.map(v=>v[1]));
  todas.forEach(f=>f.trazos.forEach(t=>[t.y,t.y0,t.y1,...(t.p||[]).map(p=>p[1])].forEach(y=>{ if(y!==undefined && y>lo*.7 && y<hi*1.3){ lo=Math.min(lo,y); hi=Math.max(hi,y); } })));
  const m = (hi-lo)*.05||1; lo-=m; hi+=m; const w = (W-R)/n, X = i=>(i+.5)*w, Y = p=>T+(1-(p-lo)/(hi-lo))*(H-T-B);
  x.font = `${W<560?11.5:12.5}px Inter,system-ui,sans-serif`; x.textBaseline = 'middle'; x.lineWidth = 1;
  const paso = (()=>{ const b=(hi-lo)/5, e=10**Math.floor(Math.log10(b)); return [1,2,2.5,5,10].map(k=>k*e).find(k=>k>=b); })();      // marcas redondas
  for(let p=Math.ceil(lo/paso)*paso; p<hi; p+=paso){ x.strokeStyle=K.linea; x.beginPath(); x.moveTo(0,Y(p)); x.lineTo(W-R,Y(p)); x.stroke(); x.fillStyle=K.suave; x.fillText(N(p,paso<1?2:0),W-R+8,Y(p)); }
  if(d.fechas){ x.textBaseline='alphabetic'; x.fillStyle=K.suave; const q = W<560?2:4, et = f=>/^\d{4}-\d\d/.test(f)?(V.tf==='intradia'?`${+f.slice(8,10)} ${MES[+f.slice(5,7)-1].slice(0,3)}`:W<560?`${MES[+f.slice(5,7)-1].slice(0,3)} ${f.slice(0,4)}`:mesDe(f.slice(0,7)+'-01')):f; for(let k=0;k<=q;k++){ const i=Math.round(k*(n-1)/q); x.textAlign=k===0?'left':k===q?'right':'center'; x.fillText(et(d.fechas[i]),k===0?0:k===q?W-R:X(i),H-5); } x.textAlign='left'; }
  const g = Math.max(1,Math.min(9,w*.62));
  vs.forEach((v,i)=>{ const [o,h,l,c]=v, k=c>=o?K.sube:K.baja, a=X(i); x.globalAlpha=.95; x.strokeStyle=k; x.fillStyle=k; x.beginPath(); x.moveTo(a,Y(h)); x.lineTo(a,Y(l)); x.stroke(); const y=Math.min(Y(o),Y(c)); x.fillRect(a-g/2,y,g,Math.max(1,Math.abs(Y(o)-Y(c)))); });
  x.globalAlpha = 1; x.lineCap = 'round'; x.lineJoin = 'round';
  const raya = (a,b,c,e,k,an,pun)=>{ x.strokeStyle=k; x.lineWidth=an; x.setLineDash(pun||[]); x.beginPath(); x.moveTo(a,b); x.lineTo(c,e); x.stroke(); x.setLineDash([]); };
  const pinta = (f,viva)=>{ const k = viva?K.tinta:suave(f.color); f.trazos.forEach(t=>{
      if(t.k==='nivel') raya(X(t.x0),Y(t.y),viva?W-R:X(t.x1),Y(t.y),k,viva?1.6:2);
      else if(t.k==='linea') raya(X(t.x0),Y(t.y0),X(t.x1),Y(t.y1),k,viva?1.6:2);
      else if(t.k==='poli'){ x.strokeStyle=k; x.lineWidth=2; x.beginPath(); t.p.forEach(([a,b],i)=>i?x.lineTo(X(a),Y(b)):x.moveTo(X(a),Y(b))); x.stroke(); }
      else if(t.k==='toque'){ x.fillStyle=K.papel; x.strokeStyle=k; x.lineWidth=1.6; x.beginPath(); x.arc(X(t.x),Y(t.y),3.4,0,7); x.fill(); x.stroke(); }
      else if(t.k==='rompe'){ const a=X(t.x), s=t.dir>0?1:-1, b=Y(t.y)+s*22; x.fillStyle=k; x.beginPath(); x.moveTo(a,b-s*9); x.lineTo(a-6,b+s*1); x.lineTo(a+6,b+s*1); x.fill(); } }); };
  (d.vigentes||[]).forEach(f=>pinta(f,true)); (d.figuras||[]).forEach(f=>pinta(f,false));
}

// ---------- Arranque según la página ----------
document.addEventListener('DOMContentLoaded', ()=>{
  const p = document.body.dataset.page;
  if(p==='lab') initLab();
  else if(p==='resumen') initResumen();
  else if(p==='rentabilidades') initComparador();
  else if(p==='visor') initVisor();
  else if(p==='metodologia'){
    mountNav('metodologia'); observeReveals();
    const abre = () => { const d = location.hash && document.querySelector(location.hash); if(d && d.tagName==='DETAILS'){ d.open = true; d.scrollIntoView(); } };
    abre(); window.addEventListener('hashchange', abre);
  }
  else if(p==='analista') mountNav('analista');
});
