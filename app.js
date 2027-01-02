// ====== Neural Capital Research · app.js (compartido por todas las páginas internas) ======
const TELEGRAM = "https://t.me/neural_capital_research";
const MONO = {family:"'JetBrains Mono', ui-monospace, Menlo, Consolas, monospace"};
const C = {rejilla:'rgba(38,48,61,.4)', tenue:'#5c6775', gris:'#8a97a6', oro:'#e8b23a', verde:'#4ec98a', rojo:'#d2566a'};

// ---------- Utilidades ----------
/** Número a la española: N(1234.5,1) -> "1.234,5"; con signo=true añade + o −. */
function N(x, dec=1, signo=false){
  if(x===null || x===undefined || x==='' || isNaN(x)) return '—';
  const s = Math.abs(+x).toLocaleString('es-ES',{minimumFractionDigits:dec, maximumFractionDigits:dec});
  const cero = !/[1-9]/.test(s);
  return (+x<0 && !cero ? '−' : (signo && !cero ? '+' : '')) + s;
}
const limpia = n => n.replace(/ · [\d.]+ (eventos|meses)$/,'');      // el recuento ya va en su propia línea
const tono = v => v>0 ? 'pos' : (v<0 ? 'neg' : '');
const fechaES = f => /^\d{4}-\d\d-\d\d/.test(f||'') ? `${f.slice(8,10)}/${f.slice(5,7)}/${f.slice(0,4)}` : f;
const IC = (lo,hi,dec=2) => (lo===null||lo===undefined) ? 'no evaluable' : `[${N(lo,dec)}; ${N(hi,dec)}]`;
const caja = (html,cls='') => `<div class="chartbox reveal ${cls}">${html}</div>`;
const tabla = (cab,filas,cls='') => `<div class="ops-scroll"><table class="ops ${cls}"><thead><tr>${cab.map(c=>`<th>${c}</th>`).join('')}</tr></thead><tbody>${filas}</tbody></table></div>`;
async function pideJSON(url){
  const r = await fetch(url, {cache:'no-cache'});      // revalida: si no ha cambiado, no se descarga otra vez
  if(!r.ok) throw new Error(url+' '+r.status);
  return r.json();
}
/** Cifras que llegan ya escritas desde Python (-4.1%) a la española (−4,1%). Los miles de N() no se tocan. */
function castellano(raiz){
  const w = document.createTreeWalker(raiz, NodeFilter.SHOW_TEXT, {acceptNode:n=>/^(CODE|SCRIPT|STYLE)$/.test(n.parentElement.tagName)?NodeFilter.FILTER_REJECT:NodeFilter.FILTER_ACCEPT});
  for(let n; n=w.nextNode();){
    const t = n.nodeValue;
    if(!/\d/.test(t)) continue;
    const u = t.replace(/(^|[\s(\[;,])-(?=\d)/g,'$1−').replace(/(\d+)\.(\d+)(?![\d.])/g,(m,a,b)=>a==='0'||b.length!==3?a+','+b:m);
    if(u!==t) n.nodeValue = u;
  }
}
function muestra(){ const a=document.getElementById('app'); if(a) castellano(a); requestAnimationFrame(()=>document.querySelectorAll('.reveal').forEach(e=>e.classList.add('in'))); }

// ---------- Menú ----------
const MENU = [
  ['En vivo', [
    ['forward_mineras','Selección de mineras'],
    ['forward_carteras','Carteras'],
    ['koncorde','KONCORDE (S&P 500)']]],
  ['Estrategias', [
    ['*rentabilidades.html','<b>Comparador de todas</b>'],
    ['vol_objetivo','Volatilidad objetivo'],
    ['vol_lote2','Volatilidad objetivo, lote 2'],
    ['momentum_tsm','Momentum de serie temporal'],
    ['hipotesis_nuevas','Momentum, baja volatilidad, tamaño'],
    ['macro_rotacion','Rotación y filtros macro'],
    ['combinaciones','Combinaciones y estacionalidad'],
    ['cartera','Construcción de cartera'],
    ['primas_riesgo','Primas de riesgo'],
    ['mineras_macro','Mineras de oro (macro)'],
    ['ml_forward','Machine learning']]],
  ['Señales', [
    ['hipotesis_clasicas','Hipótesis clásicas'],
    ['sentimiento_vix','Sentimiento extremo (VIX)'],
    ['figuras_tecnicas','Figuras técnicas, diario'],
    ['figuras_intradia','Figuras técnicas, 1 hora'],
    ['figuras_mensual','Figuras técnicas, mensual'],
    ['pauta_techo','Método de techo (pauta plana)'],
    ['par_oro_plata','Par oro-plata'],
    ['par_platino_paladio','Par platino-paladio'],
    ['pares_sectores','Pares sectoriales'],
    ['oro_bh','Oro (referencia)'],
    ['plata_bh','Plata (referencia)']]],
  ['Volatilidad', [
    ['panel_metales','<b>Panel de metales</b>'],
    ['garch_oro','Oro'],['garch_plata','Plata'],['garch_platino','Platino'],['garch_paladio','Paladio'],['garch_cobre','Cobre'],['garch_sp500','S&P 500'],
    ['vol_implicita_sp500','Implícita, S&P 500'],
    ['vol_implicita_oro','Implícita, oro']]],
];
function navHTML(activo){
  const grupo = ([t, items]) => {
    const dentro = items.some(([id])=>id===activo);
    return `<div class="nav-item"><button class="nav-trigger ${dentro?'activo':''}" type="button" aria-expanded="false">${t} ▾</button>
      <div class="nav-drop">${items.map(([id,n])=>`<a href="${id[0]==='*'?id.slice(1):'lab.html?id='+id}" class="${id===activo?'active':''}">${n}</a>`).join('')}</div></div>`;
  };
  const enlace = (id,url,t) => `<a class="nav-link ${activo===id?'activo':''}" href="${url}">${t}</a>`;
  return `<div class="nav-inner">
    <a class="nav-logo" href="resumen.html">Neural <b>Capital</b> Research</a>
    <button class="nav-hamb" type="button" aria-label="Abrir el menú" aria-expanded="false">☰</button>
    <div class="nav-menu">
      ${enlace('resumen','resumen.html','Resumen')}
      ${MENU.map(grupo).join('')}
      ${enlace('visor','visor.html','Visor')}
      ${enlace('analista','analista.html','Analista')}
      ${enlace('metodologia','metodologia.html','Metodología')}
      <a class="nav-link" href="${TELEGRAM}" target="_blank" rel="noopener">Canal ↗</a>
    </div></div>`;
}
function mountNav(activo){
  const el = document.getElementById('topnav'); if(!el) return;
  el.className = 'topnav'; el.innerHTML = navHTML(activo);
  const menu = el.querySelector('.nav-menu'), hamb = el.querySelector('.nav-hamb');
  hamb.addEventListener('click', ()=>{ const a = menu.classList.toggle('abierto'); hamb.setAttribute('aria-expanded', a); });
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
  const medido = s.p_valor!==null && s.p_valor!==undefined && s.ic90 && s.ic90[0]!==null;
  let cls='v-gris', txt='EN CURSO';
  const quieto = exp.dias_activos===0;
  if(quieto) txt='NO HA LLEGADO A OPERAR';
  else if(exp.alerta){ cls='v-bad'; txt='INFLADO POR SUPERVIVENCIA'; }
  else if(exp.referencia){ txt='REFERENCIA'; }
  else if(medido){
    if(s.p_valor<=0.10 && h.valor>0){ cls='v-good'; txt='✓ A FAVOR, DISTINGUIBLE DEL AZAR'; }
    else if(s.p_valor<=0.10 && h.valor<0){ cls='v-rojo'; txt='✕ EN CONTRA, DISTINGUIBLE DEL AZAR'; }
    else { cls='v-bad'; txt='NO SE DISTINGUE DEL AZAR'; }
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
    <div class="nl-cap">Intervalo de confianza al 90% (${s.etiqueta}): <b>${IC(a,b)}</b> · p = <b>${N(s.p_valor,3)}</b>. Si el intervalo cruza el cero, el azar basta para explicarlo.</div></div>`;
}
const cardsHTML = e => (e.cards&&e.cards.length) ? `<div class="grid reveal">${e.cards.map(c=>`<div class="card"><div class="k">${c.k}</div><div class="v ${c.tono||''}">${c.v}</div></div>`).join('')}</div>` : '';
function diagHTML(d){
  const lab = {cointegrated:'Cointegrado ahora', coint_pvalue:'p de cointegración', beta:'Ratio de cobertura β', half_life:'Vida media de la reversión'};
  const items = Object.entries(d||{}).filter(([,v])=>v!==null && v!==undefined).map(([k,v])=>
    `<div class="chip">${lab[k]||k}: <b>${k==='cointegrated'?(v?'sí':'no'):k==='half_life'?Math.round(v)+' días':typeof v==='number'?N(v,3):v}</b></div>`);
  return items.length ? `<div class="diag reveal">${items.join('')}</div>` : '';
}
/** Introducción: lo general a la vista; la razón de cada estrategia, plegada. */
function introHTML(e){
  if(!e.intro && !e.nota_fdr) return '';
  const [gen, ...resto] = (e.intro||'').split("<div class='vf-row'>");
  const tk = e.tickers && e.tickers.length ? `<details class="plegado"><summary>Valores analizados (${e.tickers.length}) <span class="chev">▶</span></summary><div class="body mono-l">${e.tickers.join(' · ')}</div></details>` : '';
  return caja(`<div class="texto">${gen}</div>${e.nota_fdr?`<div class="texto fdr">${e.nota_fdr}</div>`:''}
    ${resto.length?`<details class="plegado"><summary>Razón económica de cada una <span class="chev">▶</span></summary><div class="body"><div class='vf-row'>${resto.join("<div class='vf-row'>")}</div></details>`:''}${tk}`);
}
const notaHTML = e => e.nota ? caja(`<div class="texto">${e.nota}</div>`) : '';
/** Valor con la unidad que le corresponde a cada medida. */
function conUnidad(medida,v){
  if(medida==='caída máxima') return `${N(Math.abs(v),1)} pts ${v>0?'menos':'más'} de caída`;
  if(medida==='exceso mensual') return `${N(v,2,true)}% al mes`;
  if(medida==='Sharpe') return `${N(v,2,true)} de Sharpe`;
  if(/vol/.test(medida)) return `${N(v,2,true)} pts de volatilidad`;
  return `${N(v,1,true)}% a ${medida}`;
}
const ALERTA = {supervivencia:'<span class="etq etq-av" title="Medido solo sobre empresas que hoy siguen en el índice: las que quebraron faltan, y eso lo infla">sesgo de supervivencia</span>'};

/** Qué dicen las tres pruebas de una estrategia, en palabras. */
function chipsVeredicto(f){
  const p = f.puntos[0]||{}, c = f.comp||{}, out = [];
  const pon = (ok,v,si,no) => { if(ok) out.push(`<span class="etq ${v>0?'etq-si':'etq-no'}">${v>0?si:no}</span>`); };
  pon(p.sig_fdr, p.valor, 'rinde más', 'rinde menos');
  pon(c.dsh_fdr, c.dsh, 'mejor Sharpe', 'peor Sharpe');
  pon(c.ddd_fdr, c.ddd, 'cae menos', 'cae más');
  return (out.join(' ') || '<span class="etq">sin diferencia demostrable</span>') + (f.alerta?' '+ALERTA[f.alerta]:'');
}
const contra = (a,b,u='%',dec=1,mejorAlto=true) => `<b class="${a===b?'':((a>b)===mejorAlto?'pos':'neg')}">${N(a,dec)}${u}</b> <span class="rival">${N(b,dec)}${u}</span>`;
function filaEstrategia(f, conLote){
  const c = f.comp;
  return `<tr><td class="nom"><span class="dot" style="background:${f.color}"></span>${conLote?`<a href="lab.html?id=${conLote.id}">${f.nombre}</a>`:f.nombre}
      <div class="sub">frente a ${c.rival} · ${c.meses} meses${conLote?' · '+conLote.etiqueta:''}</div></td>
    <td data-l="Rentab. anual">${contra(c.cagr,c.cagr_r)}</td><td data-l="Caída máx.">${contra(c.dd,c.dd_r)}</td>
    <td data-l="Sharpe">${contra(c.sh,c.sh_r,'',2)}</td><td class="ver">${chipsVeredicto(f)}</td></tr>`;
}
const CAB_EST = ['Estrategia','Rentab. anual','Caída máx.','Sharpe','Qué está demostrado'];
function loteHTML(exp){
  const fs = exp.figuras, g = d => d && d.global && d.global.length ? '<b>✓</b>' : '—';
  const pruebas = fs.flatMap(f=>{
    const p = f.puntos[0], c = f.comp, n = `<td>${f.nombre}</td>`;
    const fila = (m,v,u,lo,hi,pv,fdr,gl,d) => `<tr>${n}<td>${m}</td><td class="${fdr?tono(v):''}">${N(v,d,true)}${u}</td><td class="est-obs">${IC(lo,hi,d)}</td><td>${N(pv,4)}</td><td>${fdr?'<b>✓</b>':'—'}</td><td>${gl?'<b>✓</b>':'—'}</td></tr>`;
    const gl = c.global||[];
    return [fila('Exceso al mes',p.valor,'%',p.ic_lo,p.ic_hi,p.p,p.sig_fdr,(p.global||[]).length,2),
            fila('Δ Sharpe',c.dsh,'',c.dsh_lo,c.dsh_hi,c.dsh_p,c.dsh_fdr,gl.includes('Sharpe'),2),
            fila('Δ Caída (pts)',c.ddd,'',c.ddd_lo,c.ddd_hi,c.ddd_p,c.ddd_fdr,gl.includes('caída máxima'),1)];
  }).join('');
  return caja(`<h3>Resultados</h3><div class="ch-sub">En grande, la estrategia; en gris, su rival. Verde o rojo dicen quién salió mejor en la muestra; si eso está <b>demostrado</b> lo dice la última columna.</div>
      ${tabla(CAB_EST, fs.map(f=>filaEstrategia(f)).join(''),'est')}`)
    + caja(`<h3>Diferencia de Sharpe frente al rival</h3><div class="ch-sub">Punto, lo observado; barra, intervalo de confianza al 90%. Si la barra toca la línea del cero, la diferencia puede ser azar.</div>
      ${bosque(fs.map(f=>({t:f.nombre, v:f.comp.dsh, lo:f.comp.dsh_lo, hi:f.comp.dsh_hi, firme:f.comp.dsh_fdr})))}`)
    + caja(`<details class="plegado"><summary>Todas las pruebas, una a una <span class="chev">▶</span></summary><div class="body">
      ${tabla(['Estrategia','Medida','Diferencia','IC 90%','p','FDR del lote','FDR global'],pruebas)}</div></details>`);
}
function matrizHTML(exp){
  const fs = exp.figuras, cols = [...new Set(fs.flatMap(f=>f.puntos.map(p=>p.etiqueta)))];
  const filas = fs.map(f=>`<tr><td class="nom"><span class="dot" style="background:${f.color}"></span>${limpia(f.nombre)}<div class="sub">${N(f.n_eventos,0)} eventos ${f.alerta?ALERTA[f.alerta]:''}</div></td>${cols.map(c=>{
      const p = f.puntos.find(x=>x.etiqueta===c);
      if(!p) return '<td class="est-obs">—</td>';
      if(p.ic_lo===null) return `<td class="est-obs" title="Muestra insuficiente">${N(p.valor,1,true)}%<div class="sub">no evaluable</div></td>`;
      return `<td class="${p.sig_fdr?tono(p.valor)+' firme':'flojo'}" title="IC 90% ${IC(p.ic_lo,p.ic_hi)} · p = ${N(p.p,4)}">${N(p.valor,1,true)}%${p.sig_fdr?'<div class="sub">demostrado</div>':''}</td>`;
    }).join('')}</tr>`).join('');
  const det = fs.map((f,i)=>`<details class="plegado fig-det" data-i="${i}"><summary><span><span class="dot" style="background:${f.color}"></span>${limpia(f.nombre)}</span><span class="chev">▶</span></summary><div class="body">
      <div class="canvas-h" style="height:180px"><canvas id="fig${i}"></canvas></div>
      ${tabla(['Plazo','Ventaja media','IC 90%','p','FDR del lote','FDR global','n'], f.puntos.map(p=>`<tr><td>${p.etiqueta}</td><td class="${p.sig_fdr?tono(p.valor):''}">${N(p.valor,2,true)}%</td><td class="est-obs">${IC(p.ic_lo,p.ic_hi)}</td><td>${N(p.p,4)}</td><td>${p.sig_fdr?'<b>✓</b>':'—'}</td><td>${(p.global||[]).length?'<b>✓</b>':'—'}</td><td class="est-obs">${N(p.n,0)}</td></tr>`).join(''))}</div></details>`).join('');
  return caja(`<h3>Ventaja media por plazo</h3><div class="ch-sub">Por encima (+) o por debajo (−) de lo que el propio valor hace de media, en la dirección de la señal. Solo cuentan las casillas marcadas como demostradas; el resto cabe en el azar.</div>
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
  return `<div class="opsbox reveal" id="operaciones"><h3>${par?'Divergencias registradas en vivo':'Operaciones registradas en vivo'}</h3>
    <div class="ch-sub">${par?'El par solo se abre cuando está cointegrado y el ratio se desvía al menos 2σ.':'Cada señal compra a la apertura siguiente y vende cuando el indicador gira a la baja.'}
      ${total>ops.length?` Se muestran las ${ops.length} últimas de ${N(total,0)}; el resto, en <code>senales_log.csv</code>.`:''}</div>
    ${tabla(cols.map(c=>c.t), ops.length ? ops.map(o=>`<tr>${cols.map(c=>celda(o,c)).join('')}</tr>`).join('') : `<tr><td colspan="${cols.length}" class="ops-empty">Todavía no hay ninguna.</td></tr>`)}</div>`;
}
function horizonteHTML(exp){
  if(exp.horizonte_na) return caja(`<div class="texto">${exp.horizonte_na}</div>`);
  const hz = exp.horizonte; if(!hz || !hz.puntos || !hz.puntos.length) return '';
  const u = hz.unidad||'%';
  return caja(`<h3>${hz.titulo}</h3><div class="ch-sub">${hz.sub}</div><div class="canvas-h" style="height:240px"><canvas id="hz"></canvas></div>
    ${tabla(['Plazo','Media','IC 90%','p','Veredicto','n'], hz.puntos.map(p=>{
      const sig = p.ic_lo!==null && (p.ic_lo>0 || p.ic_hi<0);
      return `<tr><td>${p.etiqueta}</td><td class="${sig?tono(p.valor):''}">${N(p.valor,2,true)}${u}</td><td class="est-obs">${IC(p.ic_lo,p.ic_hi)}</td><td>${N(p.p,4)}</td><td>${sig?(p.valor>0?'<b>a favor</b>':'<b>en contra</b>'):'<span class="est-obs">azar</span>'}</td><td class="est-obs">${N(p.n,0)}</td></tr>`; }).join(''))}
    ${hz.nota?`<div class="texto" style="margin-top:12px">${hz.nota}</div>`:''}`);
}
function previsionHTML(exp){
  const pv = exp.prevision; if(!pv || !pv.puntos || !pv.puntos.length) return '';
  const u = pv.unidad||'%';
  return caja(`<h3>${pv.titulo}</h3><div class="ch-sub">${pv.sub} Última sesión: ${fechaES(pv.fecha)}.</div>
    <div class="texto"><b>Régimen:</b> ${pv.regimen}</div>
    <div class="canvas-h" style="height:240px"><canvas id="pv"></canvas></div>
    ${tabla(['Plazo','Volatilidad esperada','Banda 5–95%'], pv.puntos.map(p=>`<tr><td>${p.etiqueta}</td><td>${N(p.vol)}${u}</td><td class="est-obs">[${N(p.lo)}; ${N(p.hi)}]</td></tr>`).join(''))}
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
  document.title = `${exp.etiqueta} · Neural Capital Research`;
  const cab = `<h1 class="model-title">${exp.etiqueta||''}</h1><div class="tipo">${exp.tipo||''}</div>`;
  if(exp.panel){ app.innerHTML = cab + panelHTML(exp); dibujaPanel(exp); return muestra(); }
  if(exp.figuras && exp.figuras.length){
    app.innerHTML = cab + introHTML(exp) + (exp.figuras[0].comp ? loteHTML(exp) : matrizHTML(exp)) + horizonteHTML(exp) + notaHTML(exp);
    activaDetalles(exp);
  }else{
    const cs = curvasDe(exp);
    app.innerHTML = cab
      + (exp.sin_datos ? caja(`<div class="texto"><b>${exp.sin_datos_txt||'Esta prueba no da para un veredicto estadístico.'}</b></div>`) : '')
      + veredictoHTML(exp) + cardsHTML(exp) + introHTML(exp) + diagHTML(exp.diagnostico) + previsionHTML(exp)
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
    const doc = await pideJSON('resultados.json');
    if(meta) meta.textContent = 'Datos del ' + doc.generado;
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
async function initResumen(){
  mountNav('resumen');
  const doc = await cargaDoc(); if(!doc) return;
  const exps = doc.experimentos, g = doc.global || {supervivientes:[], por_experimento:{}};
  /** Una fila por hallazgo: varias mediciones de lo mismo van juntas. */
  const filas = lista => { const m = new Map();
    lista.forEach(x=>{ const k=x.id+'|'+x.nombre; if(!m.has(k)) m.set(k,{...x, v:[]}); m.get(k).v.push(x); });
    return [...m.values()].map(x=>`<tr><td class="nom"><a href="lab.html?id=${x.id}">${limpia(x.nombre)}</a>${x.nombre!==x.experimento?`<div class="sub">${x.experimento}</div>`:''}</td>
      <td class="val ${tono(x.valor)}">${x.v.map(y=>conUnidad(y.medida,y.valor)).join('<br>')}</td><td>${N(Math.min(...x.v.map(y=>y.p)),4)}</td></tr>`).join(''); };
  const favor = g.supervivientes.filter(x=>x.favor), contraL = g.supervivientes.filter(x=>!x.favor);
  const esVol = x => /^garch_/.test(x.id);
  const limpios = favor.filter(x=>!x.alerta), vol = limpios.filter(esVol), otros = limpios.filter(x=>!esVol(x)), sucios = favor.filter(x=>x.alerta);
  const mejorSharpe = otros.filter(x=>x.medida==='Sharpe').length;
  const garch = exps.filter(e=>/^garch_/.test(e.id)&&e.headline).map(e=>e.headline.valor), pruebasVol = exps.filter(esVol).reduce((a,e)=>a+(g.por_experimento[e.id]||0),0);
  const filaVol = vol.length ? `<tr><td class="nom"><a href="lab.html?id=panel_metales">La volatilidad se puede prever</a><div class="sub">GARCH frente a repetir la volatilidad reciente, en los metales y el S&P 500</div></td>
      <td class="val pos">error un ${N(Math.min(...garch))}–${N(Math.max(...garch))}% menor a un día<br>${vol.length} de ${pruebasVol} mediciones</td><td>${N(Math.min(...vol.map(x=>x.p)),4)}</td></tr>` : '';
  const grupos = []; exps.filter(e=>g.por_experimento[e.id]).forEach(e=>{
    const k = esVol(e)?'garch':e.id, fs = g.supervivientes.filter(x=>x.id===e.id);
    let q = grupos.find(x=>x.k===k); if(!q) grupos.push(q={k, id:esVol(e)?'panel_metales':e.id, t:esVol(e)?'GARCH, volatilidad de los metales y del S&P 500':e.etiqueta, n:0, a:0, b:0});
    q.n += g.por_experimento[e.id]; q.a += fs.filter(x=>x.favor).length; q.b += fs.filter(x=>!x.favor).length;
  });
  const CAB = ['Qué','Resultado','p'];
  document.getElementById('app').innerHTML = `
    <h1 class="model-title">Qué queda en pie</h1>
    <p class="lead">Después de <b>${N(g.pruebas,0)} pruebas</b>, y corrigiendo por haber hecho tantas: la volatilidad se puede prever, el precio no; hay formas de <b>caer menos</b>, ${mejorSharpe?`y ${mejorSharpe} de compensar mejor el riesgo`:'pero ninguna demuestra pagar mejor el riesgo que comprar y mantener'}.</p>
    <h2 class="sec">En vivo</h2><p class="sec-sub">Ventaja acumulada con operaciones ficticias registradas antes de conocer el resultado. Con tan pocos meses, ninguna cifra demuestra nada todavía.</p>
    ${vivoHTML(exps)}
    <h2 class="sec">Demostrado a favor</h2><p class="sec-sub">Lo que el azar no explica. Tener menos bolsa o repartirla reduce la caída casi por construcción: es útil, pero no es acertar.</p>
    ${caja(tabla(CAB,(filaVol+filas(otros))||'<tr><td colspan="3">Nada.</td></tr>','largo'))}
    ${sucios.length?`<h2 class="sec">A favor, pero contaminado</h2><p class="sec-sub">Medido solo con empresas que hoy siguen en el índice. Las que cayeron y quebraron faltan, y su ausencia fabrica justo este resultado.</p>${caja(tabla(CAB,filas(sucios),'largo'))}`:''}
    ${contraL.length?`<h2 class="sec">Demostrado en contra</h2><p class="sec-sub">Ideas que los datos desmienten: seguirlas salió peor que su alternativa más simple.</p>${caja(tabla(CAB,filas(contraL),'largo'))}`:''}
    <h2 class="sec">Todo lo probado</h2>
    ${caja(tabla(['Experimento','Pruebas','A favor','En contra'],grupos.map(q=>`<tr><td class="nom"><a href="lab.html?id=${q.id}">${q.t}</a></td><td>${q.n}</td><td class="${q.a?'pos':'est-obs'}">${q.a||'—'}</td><td class="${q.b?'neg':'est-obs'}">${q.b||'—'}</td></tr>`).join(''),'largo'))}`;
  muestra();
}

// ---------- Comparador de estrategias ----------
async function initComparador(){
  mountNav('*rentabilidades.html');
  const doc = await cargaDoc(); if(!doc) return;
  const todas = doc.experimentos.flatMap(e=>(e.figuras||[]).filter(f=>f.comp).map(f=>({f, e})));
  const app = document.getElementById('app');
  const vistas = {
    bolsa: ['Frente a la bolsa', x=>/S&P 500/.test(x.f.comp.rival)],
    demostradas: ['Con algo demostrado', x=>x.f.puntos[0].sig_fdr||x.f.comp.dsh_fdr||x.f.comp.ddd_fdr],
    todas: ['Todas', ()=>true]};
  let vista = 'bolsa', col = 3, asc = false;
  app.innerHTML = `<h1 class="model-title">Comparador de estrategias</h1>
    <p class="lead">Las ${todas.length} estrategias del laboratorio, cada una contra el rival que le corresponde, netas de costes y con el efectivo remunerado.</p>
    ${caja(`<h3>Rentabilidad y caída máxima</h3><div class="ch-sub">Cada punto es una estrategia medida frente al S&P 500. Arriba, más rentabilidad; a la derecha, menos caída. El rombo es comprar y mantener la bolsa; en verde, lo demostrado a favor, y en rojo, en contra.</div><div class="canvas-h" style="height:340px"><canvas id="nube"></canvas></div>`)}
    ${caja(`<div class="tf-toggle" id="vistas">${Object.entries(vistas).map(([k,[t]])=>`<button class="tf-btn ${k===vista?'active':''}" data-v="${k}">${t}</button>`).join('')}</div>
      <div class="ch-sub" style="margin-top:12px">En grande, la estrategia; en gris, su rival. Pulsa una columna para ordenar por la ventaja sobre el rival.</div><div id="tabla-est"></div>`)}`;
  const pinta = () => {
    const filas = todas.filter(vistas[vista][1]).sort((a,b)=>{
      const k = x => { const c=x.f.comp; return [0, c.cagr-c.cagr_r, c.dd-c.dd_r, c.sh-c.sh_r][col]; };
      return (k(a)-k(b))*(asc?1:-1);
    });
    const d = document.getElementById('tabla-est');
    d.innerHTML = tabla(CAB_EST.map((t,i)=>i>=1&&i<=3?`<button class="orden" data-c="${i}">${t}${i===col?(asc?' ▲':' ▼'):''}</button>`:t), filas.map(x=>filaEstrategia(x.f,x.e)).join('')||`<tr><td colspan="5" class="ops-empty">Ninguna.</td></tr>`,'est');
    d.querySelectorAll('.orden').forEach(b=>b.addEventListener('click',()=>{ const c=+b.dataset.c; asc = c===col ? !asc : false; col = c; pinta(); }));
  };
  document.querySelectorAll('#vistas .tf-btn').forEach(b=>b.addEventListener('click',()=>{ vista=b.dataset.v; document.querySelectorAll('#vistas .tf-btn').forEach(x=>x.classList.toggle('active',x===b)); pinta(); }));
  pinta();
  const nube = todas.filter(vistas.bolsa[1]), cv = document.getElementById('nube');
  if(cv && window.Chart && nube.length){
    const ref = nube.reduce((a,b)=>b.f.comp.meses>a.f.comp.meses?b:a).f.comp;
    new Chart(cv,{type:'scatter', data:{datasets:[
        {label:'Estrategias', data:nube.map(x=>({x:x.f.comp.dd, y:x.f.comp.cagr, n:x.f.nombre})), pointRadius:5, pointHoverRadius:7, backgroundColor:nube.map(({f})=>{ const ok=[[f.puntos[0].sig_fdr,f.puntos[0].valor],[f.comp.dsh_fdr,f.comp.dsh],[f.comp.ddd_fdr,f.comp.ddd]].filter(x=>x[0]).map(x=>x[1]); return !ok.length?'rgba(138,151,166,.75)':ok.some(v=>v<0)?C.rojo:C.verde; })},
        {label:'S&P 500', data:[{x:ref.dd_r, y:ref.cagr_r, n:'S&P 500, comprar y mantener'}], pointStyle:'rectRot', pointRadius:9, pointHoverRadius:11, backgroundColor:C.oro}]},
      options:{responsive:true, maintainAspectRatio:false, plugins:{legend:{display:false}, tooltip:{callbacks:{label:c=>` ${c.raw.n}: ${N(c.raw.y)}% anual, caída ${N(c.raw.x)}%`}}},
        scales:{x:{title:{display:true,text:'Caída máxima',color:C.gris,font:MONO}, grid:{color:C.rejilla}, ticks:{color:C.tenue,font:MONO,callback:v=>N(v,0)+'%'}}, y:{title:{display:true,text:'Rentabilidad anual',color:C.gris,font:MONO}, grid:{color:C.rejilla}, ticks:{color:C.tenue,font:MONO,callback:v=>N(v,0)+'%'}}}}});
  }
  muestra();
}

// ---------- Visor de gráficos (velas + figuras dibujadas) ----------
let VISOR = { graf:null, verd:{diario:{}, intradia:{}, mensual:{}}, tf:'diario', tk:null };

async function initVisor(){
  mountNav('visor');
  document.getElementById('meta').textContent = '';
  const aviso = document.getElementById('aviso'); if(aviso) aviso.style.display = 'none';
  const app = document.getElementById('app');
  let graf, res;
  try{
    [graf, res] = await Promise.all([pideJSON('graficos.json'), pideJSON('resultados.json').catch(()=>null)]);
  }catch(e){
    app.innerHTML = `<div class="empty"><b>Aún no disponible</b>El visor necesita que el laboratorio genere <code>graficos.json</code>. Vuelve cuando termine la próxima corrida (pestaña <b>Actions</b>).</div>`;
    return;
  }
  VISOR.graf = graf;
  // veredicto de cada figura: solo cuentan las mediciones que superan la corrección del lote
  const mapaVerd = idExp => {
    const m = {}, e = res && (res.experimentos||[]).find(x=>x.id===idExp);
    ((e && e.figuras) || []).forEach(f=>{ m[f.tipo] = f.puntos.filter(p=>p.sig_fdr); });
    return m;
  };
  VISOR.verd.diario   = mapaVerd('figuras_tecnicas');
  VISOR.verd.intradia = mapaVerd('figuras_intradia');
  VISOR.verd.mensual  = mapaVerd('figuras_mensual');

  app.innerHTML = `
    <div class="visor-head">
      <h2 class="ch-title">Visor de gráficos</h2>
      <div class="ch-sub">Las figuras que detecta el laboratorio, dibujadas sobre el precio real con reglas fijas. Cada una lleva su veredicto histórico. Datos del último cierre, no en vivo.</div>
    </div>
    <div class="visor-controls">
      <div class="tf-toggle">
        <button data-tf="diario" class="tf-btn active">Diario</button>
        <button data-tf="intradia" class="tf-btn">Intradía 1h</button>
        <button data-tf="mensual" class="tf-btn">Mensual</button>
      </div>
      <div class="tk-combo">
        <input id="tk-input" type="text" placeholder="Buscar valor…" autocomplete="off" spellcheck="false" aria-label="Buscar valor">
        <div id="tk-list" class="tk-list" hidden></div>
      </div>
    </div>
    <div class="chartbox" style="padding:14px"><div class="visor-canvas-wrap"><canvas id="velas"></canvas></div></div>
    <div id="visor-leyenda"></div>
  `;
  app.querySelectorAll('.tf-btn').forEach(b=>b.addEventListener('click',()=>{
    VISOR.tf = b.dataset.tf;
    app.querySelectorAll('.tf-btn').forEach(x=>x.classList.toggle('active', x===b));
    poblarTickers(); renderVisor();
  }));
  const inp = document.getElementById('tk-input');
  const lista = document.getElementById('tk-list');
  inp.addEventListener('focus', comboAbrir);
  inp.addEventListener('input', ()=>comboRender(inp.value));
  inp.addEventListener('keydown', e=>{
    const opts = [...lista.querySelectorAll('.tk-opt')];
    if(e.key==='ArrowDown'){ e.preventDefault(); if(lista.hidden) comboAbrir(); VISOR._hl = Math.min((VISOR._hl ?? -1)+1, opts.length-1); }
    else if(e.key==='ArrowUp'){ e.preventDefault(); VISOR._hl = Math.max((VISOR._hl ?? 0)-1, 0); }
    else if(e.key==='Enter'){ e.preventDefault(); const o = opts[VISOR._hl] || opts[0]; if(o) comboElegir(o.dataset.tk); return; }
    else if(e.key==='Escape'){ comboCerrar(); inp.blur(); return; }
    else return;
    [...lista.querySelectorAll('.tk-opt')].forEach((o,i)=>o.classList.toggle('hl', i===VISOR._hl));
    if(opts[VISOR._hl]) opts[VISOR._hl].scrollIntoView({block:'nearest'});
  });
  lista.addEventListener('mousedown', e=>{ const o = e.target.closest('.tk-opt'); if(o){ e.preventDefault(); comboElegir(o.dataset.tk); } });
  document.addEventListener('click', e=>{ if(!e.target.closest('.tk-combo')) comboCerrar(); });
  poblarTickers(); renderVisor();
  let rt; window.addEventListener('resize', ()=>{ clearTimeout(rt); rt=setTimeout(renderVisor,150); });
}

function poblarTickers(){
  const tickers = Object.keys(VISOR.graf[VISOR.tf]||{}).sort();
  if(!VISOR.tk || !tickers.includes(VISOR.tk)) VISOR.tk = tickers[0] || null;
  const inp = document.getElementById('tk-input');
  if(inp) inp.value = VISOR.tk || '';
  comboCerrar();
}

function comboRender(filtro){
  const lista = document.getElementById('tk-list'); if(!lista) return;
  const all = Object.keys(VISOR.graf[VISOR.tf]||{}).sort();
  const q = (filtro||'').trim().toUpperCase();
  const items = all.filter(t=>t.toUpperCase().includes(q));
  lista.innerHTML = items.length
    ? items.map(t=>`<div class="tk-opt${t===VISOR.tk?' sel':''}" data-tk="${t}">${t}</div>`).join('')
    : '<div class="tk-empty">Sin coincidencias</div>';
  VISOR._hl = -1;
}
function comboAbrir(){ const l=document.getElementById('tk-list'); if(!l) return; l.hidden=false; comboRender(document.getElementById('tk-input').value); }
function comboCerrar(){ const l=document.getElementById('tk-list'); if(l) l.hidden=true; }
function comboElegir(tk){
  if(!tk) return;
  VISOR.tk = tk;
  const inp = document.getElementById('tk-input'); if(inp) inp.value = tk;
  comboCerrar(); renderVisor();
}

function renderVisor(){
  const ley = document.getElementById('visor-leyenda');
  const hayTickers = Object.keys(VISOR.graf[VISOR.tf]||{}).length > 0;
  if(!hayTickers){
    dibujarVelas(null);
    if(ley) ley.innerHTML = `<div class="chartbox reveal in"><div class="ch-sub">Esta temporalidad todavía no tiene datos en la última corrida —habitual en el intradía si Yahoo limitó las descargas—. Prueba la otra temporalidad o vuelve tras la próxima corrida.</div></div>`;
    return;
  }
  const datos = (VISOR.graf[VISOR.tf]||{})[VISOR.tk];
  if(!datos){ dibujarVelas(null); if(ley) ley.innerHTML=''; return; }
  dibujarVelas(datos);
  const verd = VISOR.verd[VISOR.tf] || {};
  const vistos = {}; (datos.figuras||[]).forEach(f=>{ vistos[f.tipo]=f; });
  const filas = Object.values(vistos).map(f=>{
    const v = verd[f.tipo]; let txt = 'sin veredicto histórico';
    if(v) txt = v.length
      ? v.map(p=>`a ${p.etiqueta}, ${N(p.valor,1,true)}% sobre lo normal: ${p.valor<0?'tendió a fallar':'tuvo ventaja'}`).join('; ')
      : 'en el histórico no se distingue del azar';
    return `<div class="vf-row"><span class="dot" style="background:${f.color}"></span><b>${f.nombre}</b><span class="est-obs"> — ${txt}${f.fuerza?` · fuerza ${f.fuerza}/100`:''}</span></div>`;
  }).join('');
  if(ley) ley.innerHTML = `<div class="chartbox reveal in"><h3>Figuras en este gráfico</h3>${filas || '<div class="ch-sub">No hay figuras en la ventana visible de este valor.</div>'}</div>`;
}

function dibujarVelas(datos){
  const cv = document.getElementById('velas'); if(!cv) return;
  const cssW = (cv.parentElement.clientWidth||800), cssH = 420;
  const dpr = window.devicePixelRatio||1;
  cv.width = cssW*dpr; cv.height = cssH*dpr; cv.style.width = cssW+'px'; cv.style.height = cssH+'px';
  const ctx = cv.getContext('2d'); ctx.setTransform(dpr,0,0,dpr,0,0); ctx.clearRect(0,0,cssW,cssH);
  if(!datos || !datos.velas || !datos.velas.length) return;
  const velas = datos.velas, figs = datos.figuras||[];
  const padL=8, padR=60, padT=12, padB=22;
  const plotW = cssW-padL-padR, plotH = cssH-padT-padB;
  let lo=Infinity, hi=-Infinity;
  velas.forEach(v=>{ if(v[2]<lo)lo=v[2]; if(v[1]>hi)hi=v[1]; });
  figs.forEach(f=>f.trazos.forEach(t=>['y','y0','y1'].forEach(k=>{ if(k in t){ if(t[k]<lo)lo=t[k]; if(t[k]>hi)hi=t[k]; } })));
  if(!isFinite(lo)||!isFinite(hi)||hi<=lo){ lo=Math.min(...velas.map(v=>v[2])); hi=Math.max(...velas.map(v=>v[1])); }
  const pad=(hi-lo)*0.06||1; lo-=pad; hi+=pad;
  const n=velas.length, step=plotW/n;
  const X=i=>padL+(i+0.5)*step, Y=p=>padT+(1-(p-lo)/(hi-lo))*plotH;
  ctx.strokeStyle='rgba(38,48,61,.55)'; ctx.fillStyle='#5c6775'; ctx.font="11px 'JetBrains Mono',monospace"; ctx.lineWidth=1;
  for(let t=0;t<=5;t++){ const p=lo+(hi-lo)*t/5, y=Y(p);
    ctx.beginPath(); ctx.moveTo(padL,y); ctx.lineTo(padL+plotW,y); ctx.stroke();
    ctx.fillText(N(p,2), padL+plotW+6, y+3);
  }
  // etiquetas de eje X (fechas en diario, horas en intradía)
  const fechas = datos.fechas;
  if(fechas && fechas.length===n){
    ctx.fillStyle='#5c6775'; ctx.font="10px 'JetBrains Mono',monospace";
    const nlab = Math.min(cssW<520 ? 3 : 6, n);
    for(let k=0;k<nlab;k++){
      const i = Math.round(k*(n-1)/Math.max(1,nlab-1));
      if(k===0){ ctx.textAlign='left'; ctx.fillText(fechaES(fechas[i]), padL, cssH-6); }
      else if(k===nlab-1){ ctx.textAlign='right'; ctx.fillText(fechaES(fechas[i]), padL+plotW, cssH-6); }
      else { ctx.textAlign='center'; ctx.fillText(fechaES(fechas[i]), X(i), cssH-6); }
    }
    ctx.textAlign='left';
  }
  const bw=Math.max(1, step*0.62);
  velas.forEach((v,i)=>{ const o=v[0],h=v[1],l=v[2],c=v[3]; const col=c>=o?'#6ec08a':'#d2566a'; const x=X(i);
    ctx.strokeStyle=col; ctx.lineWidth=1; ctx.beginPath(); ctx.moveTo(x,Y(h)); ctx.lineTo(x,Y(l)); ctx.stroke();
    ctx.fillStyle=col; const yo=Y(o),yc=Y(c); ctx.fillRect(x-bw/2, Math.min(yo,yc), bw, Math.max(1,Math.abs(yc-yo)));
  });
  figs.forEach(f=>{ const col=f.color||'#e8b23a';
    f.trazos.forEach(t=>{ ctx.strokeStyle=col; ctx.fillStyle=col; ctx.lineWidth=1.7;
      if(t.k==='hline'){ ctx.setLineDash([5,4]); ctx.beginPath(); ctx.moveTo(X(t.x0),Y(t.y)); ctx.lineTo(X(t.x1),Y(t.y)); ctx.stroke(); ctx.setLineDash([]); }
      else if(t.k==='line'){ ctx.beginPath(); ctx.moveTo(X(t.x0),Y(t.y0)); ctx.lineTo(X(t.x1),Y(t.y1)); ctx.stroke(); }
      else if(t.k==='pico'){ ctx.beginPath(); ctx.arc(X(t.x),Y(t.y),3.2,0,7); ctx.fill(); }
      else if(t.k==='break'){ ctx.beginPath(); ctx.arc(X(t.x),Y(t.y),4.8,0,7); ctx.fill();
        ctx.globalAlpha=.9; ctx.lineWidth=1.6; ctx.strokeStyle='#0b0f14'; ctx.stroke(); ctx.globalAlpha=1; }
    });
  });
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
    const abre = () => { const d = location.hash && document.querySelector(location.hash); if(d && d.tagName==='DETAILS') d.open = true; };
    abre(); window.addEventListener('hashchange', abre);
  }
  else if(p==='analista') mountNav('analista');
});
