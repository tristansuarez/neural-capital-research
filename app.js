// Neural Capital Research: lo común a todas las páginas.
'use strict';

// ---------- Utilidades ----------
/** Número a la española: N(1234.5,1) -> "1.234,5"; con signo=true añade + o −. */
function N(x, dec=1, signo=false){
  if(x===null || x===undefined || x==='' || isNaN(x)) return '—';
  const s = Math.abs(+x).toLocaleString('es-ES',{minimumFractionDigits:dec, maximumFractionDigits:dec});
  const cero = !/[1-9]/.test(s);
  return (+x<0 && !cero ? '−' : (signo && !cero ? '+' : '')) + s;
}
const tono = v => v>0 ? 'pos' : (v<0 ? 'neg' : '');
const MES = ['enero','febrero','marzo','abril','mayo','junio','julio','agosto','septiembre','octubre','noviembre','diciembre'];
const fechaES = f => /^\d{4}-\d\d-\d\d/.test(f||'') ? `${f.slice(8,10)}/${f.slice(5,7)}/${f.slice(0,4)}` : f;
const diaDe = f => `${+f.slice(8,10)} de ${MES[+f.slice(5,7)-1]}`;
const mesDe = f => `${MES[+f.slice(5,7)-1]} de ${f.slice(0,4)}`;
const IC = (lo,hi,dec=2) => (lo===null||lo===undefined) ? 'no evaluable' : `de ${N(lo,dec)} a ${N(hi,dec)}`;
const marca = t => `<span class="marca">${t}</span>`;
const tabla = (cab,filas,cls='') => `<div class="ops-scroll"><table class="ops ${cls}"><thead><tr>${cab.map(c=>`<th>${c}</th>`).join('')}</tr></thead><tbody>${filas}</tbody></table></div>`;
const may = t => t ? t[0].toUpperCase()+t.slice(1) : t;
const lista = a => a.length<2 ? a.join('') : a.slice(0,-1).join(', ')+' y '+a[a.length-1];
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

// ---------- Qué hay en cada sitio ----------
const PAGINAS = [['index','index.html','Qué mirar'],['resumen','resumen.html','Qué funciona'],['vivo','vivo.html','En vivo'],['visor','visor.html','Gráficos'],['analista','analista.html','Preguntar']];
const GRUPOS = [
  ['Carteras y estrategias', [['vol_objetivo','Ajustar la bolsa a la volatilidad'],['vol_lote2','Variantes de lo anterior'],['cartera','Repartir entre bolsa, bonos y oro'],['combinaciones','Mezclas y meses del año'],['momentum_tsm','Salir cuando el precio pierde su media'],['macro_rotacion','Seguir los tipos, el crédito o el dólar'],['primas_riesgo','Cobrar por asumir riesgos'],['mineras_macro','Mineras frente al oro'],['hipotesis_nuevas','Momentum, poca volatilidad y tamaño'],['ml_forward','Aprendizaje automático']]],
  ['Señales sobre el precio', [['figuras_tecnicas','Figuras, velas diarias'],['figuras_intradia','Figuras, velas de una hora'],['figuras_mensual','Figuras, velas mensuales'],['pauta_techo','Ponerse corto tras un techo'],['hipotesis_clasicas','Comprar caídas, seguir saltos, meses buenos'],['sentimiento_vix','Comprar con miedo, vender con euforia'],['par_oro_plata','Par oro y plata'],['par_platino_paladio','Par platino y paladio'],['pares_sectores','Pares de sectores']]],
  ['Cuánto se moverá', [['garch_sp500','S&P 500'],['garch_oro','Oro'],['garch_plata','Plata'],['garch_platino','Platino'],['garch_paladio','Paladio'],['garch_cobre','Cobre'],['panel_metales','Los metales, juntos'],['vol_implicita_sp500','Contra el mercado de opciones, S&P 500'],['vol_implicita_oro','Contra el mercado de opciones, oro']]],
  ['En vivo', [['forward_carteras','Tres carteras'],['forward_mineras','Selección de mineras'],['koncorde','Señales KONCORDE']]],
  ['Para comparar', [['oro_bh','Comprar oro y esperar'],['plata_bh','Comprar plata y esperar']]]];
const TITULO = Object.fromEntries(GRUPOS.flatMap(g=>g[1]));
Object.assign(TITULO, {garch_sp500:'Cuánto se moverá el S&P 500', garch_oro:'Cuánto se moverá el oro', garch_plata:'Cuánto se moverá la plata', garch_platino:'Cuánto se moverá el platino', garch_paladio:'Cuánto se moverá el paladio', garch_cobre:'Cuánto se moverá el cobre', panel_metales:'Cuánto se moverán los metales', vol_implicita_sp500:'¿Sabe más que el mercado de opciones? S&P 500', vol_implicita_oro:'¿Sabe más que el mercado de opciones? Oro', vol_lote2:'Variantes de ajustar la bolsa a la volatilidad', figuras_tecnicas:'Figuras en velas diarias', figuras_intradia:'Figuras en velas de una hora', figuras_mensual:'Figuras en velas mensuales'});
const url = id => `lab.html?id=${id}`;

function mountNav(aqui){
  const el = document.getElementById('cab'); if(!el) return;
  el.className = 'cab';
  el.innerHTML = `<a class="casa" href="index.html">Neural Capital Research</a><nav>${PAGINAS.map(([id,u,t])=>`<a href="${u}"${id===aqui?' class="aqui" aria-current="page"':''}>${t}</a>`).join('')}</nav>`;
  const pie = document.querySelector('footer');
  if(pie) pie.innerHTML = '<span>Contenido educativo. No es recomendación de inversión.</span><a href="metodologia.html">Método</a><a href="https://t.me/neural_capital_research">Canal de Telegram</a><a href="https://github.com/tristansuarez/neural-capital-research">Código y datos</a>';
}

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
function muestra(){ const a = document.getElementById('app'); if(a) castellano(a); acomoda(); }

// ---------- Gráficos ----------
const color = v => getComputedStyle(document.documentElement).getPropertyValue('--'+v).trim();
const tinte = c => ({'#5fb7c4':'acento','#4ec98a':'sube','#6ec08a':'sube','#d2566a':'baja','#e8b23a':'oro','#8b95a1':'gris','#8a97a6':'gris'})[(c||'').toLowerCase()];
/** Los colores de los datos son de la web antigua, oscura: se pasan a los de ahora. */
const suave = c => tinte(c) ? color(tinte(c)) : ({'#b48ad6':'#8f78b8','#88c0d0':'#5a9fb5','#d08a5a':'#b97a4a','#c0c5cc':'#93a0a6','#8fb8c9':'#5a8fa8'})[(c||'').toLowerCase()] || c || color('acento');
function preparaChart(){
  if(!window.Chart) return;
  Chart.defaults.font.family = '"Alegreya Sans",system-ui,sans-serif'; Chart.defaults.font.size = MOVIL.matches ? 14 : 15;
  Chart.defaults.color = color('suave'); Chart.defaults.animation = false;
  Object.assign(Chart.defaults.plugins.legend.labels, {boxWidth:16, boxHeight:2, padding:14});
  Chart.defaults.plugins.legend.align = 'start';
  Object.assign(Chart.defaults.plugins.tooltip, {backgroundColor:color('tinta'), titleColor:color('papel'), bodyColor:color('papel'), padding:10, cornerRadius:8, displayColors:false});
}
const ejes = (x={},y={}) => ({x:{grid:{display:false}, border:{color:color('linea')}, ...x}, y:{grid:{color:color('linea')}, border:{display:false}, ...y}});
/** Líneas con un eje de fechas común. series: [{nombre,color,datos:[{fecha,valor}],ancho}] */
function lineas(id, series, {unidad='', base=null, dec=2}={}){
  const cv = document.getElementById(id); if(!cv || !window.Chart) return;
  const labels = [...new Set(series.flatMap(s=>s.datos.map(p=>p.fecha)))].sort();
  const datasets = series.map(s=>{ const m = new Map(s.datos.map(p=>[p.fecha,p.valor]));
    return {label:s.nombre, data:labels.map(f=>m.has(f)?m.get(f):null), borderColor:suave(s.color), backgroundColor:suave(s.color), borderWidth:s.ancho||2.2, pointRadius:0, tension:.25, spanGaps:true}; });
  if(base!==null) datasets.push({label:'base', data:labels.map(()=>base), borderColor:color('gris'), borderWidth:1, pointRadius:0});
  const cuantas = cv.parentElement.clientWidth<520 ? [0,.5,1] : [0,.25,.5,.75,1], pasos = new Set(cuantas.map(k=>Math.round(k*(labels.length-1))));
  const texto = f => labels.length>400 ? f.slice(0,4) : MES[+f.slice(5,7)-1].slice(0,3)+' '+f.slice(0,4);
  return new Chart(cv,{type:'line', data:{labels, datasets}, options:{responsive:true, maintainAspectRatio:false, interaction:{mode:'index', intersect:false},
    plugins:{legend:{display:series.length>1, labels:{filter:i=>i.text!=='base'}}, tooltip:{filter:i=>i.dataset.label!=='base' && i.parsed.y!==null,
      callbacks:{title:i=>fechaES(i[0].label), label:c=>`${c.dataset.label}: ${N(c.parsed.y,dec)}${unidad}`}}},
    scales:ejes({ticks:{autoSkip:false, maxRotation:0, callback(v,i){ return pasos.has(i) ? texto(labels[i]) : ''; }}}, {ticks:{maxTicksLimit:6, callback:v=>N(v, Math.abs(v)<10?2:0)+unidad}})}});
}
/** Valor por plazo con su banda de confianza. */
function banda(id, puntos, {unidad='%', claves=['valor','ic_lo','ic_hi'], ref=0, dec=2, signo=true}={}){
  const cv = document.getElementById(id); if(!cv || !window.Chart) return;
  const [v,lo,hi] = claves, L = puntos.map(p=>p.etiqueta), invis = {borderColor:'transparent', pointRadius:0}, a = color('acento');
  return new Chart(cv,{type:'line', data:{labels:L, datasets:[
      {...invis, label:'_hi', data:puntos.map(p=>p[hi]), fill:'+1', backgroundColor:color('banda')}, {...invis, label:'_lo', data:puntos.map(p=>p[lo]), fill:false},
      {label:'valor', data:puntos.map(p=>p[v]), borderColor:a, borderWidth:2.4, pointRadius:4, pointBackgroundColor:a, tension:.25},
      {label:'_ref', data:L.map(()=>ref), borderColor:color('gris'), borderWidth:1, pointRadius:0}]},
    options:{responsive:true, maintainAspectRatio:false, plugins:{legend:{display:false}, tooltip:{filter:i=>i.dataset.label==='valor', callbacks:{label:c=>{ const p=puntos[c.dataIndex]; return `${N(p[v],dec,signo)}${unidad} (${IC(p[lo],p[hi],dec)})`; }}}},
      scales:ejes({ticks:{maxRotation:0, autoSkip:true}}, {ticks:{maxTicksLimit:6, callback:x=>N(x,Math.abs(x)<10?1:0)+unidad}})}});
}
/** El último año de un valor, con los últimos `dias` cierres subrayados. */
function trazo(fechas, cierres, dias=5){
  const W=600, H=170, lo=Math.min(...cierres), hi=Math.max(...cierres), n=cierres.length, X=i=>i/(n-1)*W, Y=v=>8+(1-(v-lo)/(hi-lo||1))*(H-16);
  const d = cierres.map((v,i)=>`${i?'L':'M'}${X(i).toFixed(1)} ${Y(v).toFixed(1)}`).join(''), i0=n-1-dias, x0=X(i0)-7;
  return `<div class="trazo"><svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img" aria-label="Precio del último año, con la última semana marcada">
      <rect x="${x0.toFixed(1)}" y="0" width="${(W-x0+7).toFixed(1)}" height="${H}" rx="3" fill="var(--marca)"/>
      <path d="${d}" fill="none" stroke="var(--tinta)" stroke-width="1.8" stroke-linejoin="round" vector-effect="non-scaling-stroke"/></svg>
    <div class="pie"><span>${mesDe(fechas[0])}</span><span>${N(cierres[n-1], cierres[n-1]<100?2:0)} $</span></div></div>`;
}
/** Punto e intervalo de cada fila frente al cero. filas: [{t,v,lo,hi,firme}] */
function bosque(filas, {unidad='', dec=2}={}){
  const ok = filas.filter(f=>f.lo!==null && f.lo!==undefined); if(!ok.length) return '';
  let lo = Math.min(0,...ok.map(f=>f.lo)), hi = Math.max(0,...ok.map(f=>f.hi)); const m = (hi-lo)*.06||1; lo-=m; hi+=m;
  const X = v => (v-lo)/(hi-lo)*100;
  return `<div>${ok.map(f=>{ const c = f.firme ? `var(--${f.v>0?'sube':'baja'})` : 'var(--gris)';
    return `<div class="bq-fila"><div class="bq-t">${f.t}</div><div class="bq-e"><i class="bq-0" style="left:${X(0)}%"></i><i class="bq-ic" style="left:${X(f.lo)}%;width:${X(f.hi)-X(f.lo)}%;background:${c}"></i><i class="bq-p" style="left:${X(f.v)}%;background:${c}"></i></div><div class="bq-v">${N(f.v,dec,true)}${unidad}</div></div>`; }).join('')}</div>`;
}

// ---------- Decir los resultados con palabras ----------
/** Valor con la unidad que le corresponde a cada medida. */
function conUnidad(medida,v){
  if(medida==='caída máxima') return `su peor caída es ${N(Math.abs(v),0)} puntos ${v>0?'menor':'mayor'}`;
  if(medida==='exceso mensual') return `${v>0?'gana':'pierde'} un ${N(Math.abs(v),2)}% al mes`;
  if(medida==='Sharpe') return `${v>0?'paga mejor':'paga peor'} el riesgo`;
  if(/vol/.test(medida)) return `${N(Math.abs(v),1)} puntos ${v>0?'mejor':'peor'} por operación`;
  return `${N(v,1,true)}% a ${medida.replace('sem','semana').replace(/^(\d+) semana$/,(m,n)=>n==='1'?'una semana':n+' semanas').replace(/^1 mes$/,'un mes')}`;
}
/** Qué dicen las tres pruebas de una estrategia. */
function chipsVeredicto(f){
  const p = f.puntos[0]||{}, c = f.comp||{}, out = [];
  if(p.sig_fdr) out.push(p.valor>0?'rinde más':'rinde menos');
  if(c.dsh_fdr) out.push(c.dsh>0?'paga mejor el riesgo':'paga peor el riesgo');
  if(c.ddd_fdr) out.push(c.ddd>0?'cae menos':'cae más');
  return out.length ? marca(may(lista(out)))+(f.alerta?' <span class="est-obs">con trampa: faltan las empresas que quebraron</span>':'') : '<span class="est-obs">No se distingue de su rival</span>';
}
const contra = (a,b,u='%',dec=1) => `<span class="dato">${N(a,dec)}${u}</span> <span class="rival">rival ${N(b,dec)}${u}</span>`;
const nombreRival = r => r.replace(', comprar y mantener','').replace(/ vs\.? /g,' frente a ');
function filaEstrategia(f, lote){
  const c = f.comp;
  return `<tr><td class="nom">${lote?`<a href="${url(lote.id)}">${limpia(f.nombre)}</a>`:limpia(f.nombre)}<div class="sub">frente a ${nombreRival(c.rival)}, ${Math.round(c.meses/12)} años</div></td>
    <td data-l="Al año">${contra(c.cagr,c.cagr_r)}</td><td data-l="Peor caída">${contra(c.dd,c.dd_r)}</td><td data-l="Sharpe">${contra(c.sh,c.sh_r,'',2)}</td><td class="ver">${chipsVeredicto(f)}</td></tr>`;
}
const CAB_EST = ['Estrategia','Al año','Peor caída','Sharpe','Qué está demostrado'];
/** La conclusión de un experimento en una o dos frases. */
function conclusion(e){
  const fs = e.figuras||[], h = e.headline, s = e.significancia||{};
  if(e.sin_datos) return e.sin_datos_txt||e.intro||'Esta prueba no da para un veredicto.';
  if(e.panel){ const a = e.metales.filter(m=>m.aporta).map(m=>'el '+m.nombre.toLowerCase().replace('plata','la plata'));
    return `Los días movidos vienen seguidos de días movidos, y eso permite anticipar cuánto se moverá cada metal. Hacia dónde, no. ${a.length?`El modelo solo mejora a una media sencilla de los últimos días en ${lista(a)}.`:'Una media sencilla de los últimos días lo hace igual de bien que el modelo.'}`; }
  if(fs.length && fs[0].comp){
    const ok = fs.filter(f=>f.puntos[0].sig_fdr||f.comp.dsh_fdr||f.comp.ddd_fdr);
    if(!ok.length) return `${fs.length===1?'No se distingue':`Ninguna de las ${fs.length} se distingue`} de su rival: lo que se ve puede ser suerte.`;
    return `De ${fs.length} probadas, ${ok.length===1?'una muestra':ok.length+' muestran'} una diferencia que la suerte no explica: ${lista(ok.map(f=>`<b>${limpia(f.nombre)}</b> (${chipsVeredicto(f).replace(/<[^>]+>/g,'').toLowerCase()})`))}.`;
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

// ---------- Carga ----------
async function cargaDoc(){
  try{
    const doc = exige(await pideJSON('resultados.json')), malas = [...((doc.salud||{}).faltan||[]).map(x=>'no se ha podido calcular '+(TITULO[x]||x)), ...((doc.salud||{}).avisos||[])], av = document.getElementById('aviso');
    if(av && (doc.sintetico||malas.length)){ av.hidden = false; av.textContent = (doc.sintetico?'Datos inventados para comprobar que la web funciona. ':'') + (malas.length?'En la última actualización: '+malas.map(x=>x.replace(/\.$/,'')).join('; ')+'.':''); }
    return doc;
  }catch(e){ document.getElementById('app').innerHTML = '<h1>No se han podido cargar los datos</h1><p>Recarga la página dentro de unos minutos.</p>'; return null; }
}

// ---------- Qué mirar ----------
async function initMirar(){
  const app = document.getElementById('app'); let r;
  try{ r = await pideJSON('radar.json'); }catch(e){ app.innerHTML = '<h1>Qué mirar esta semana</h1><p class="lead">Todavía no hay lista. Sale los sábados, con la semana ya cerrada.</p>'; return; }
  const cuando = r.desde.slice(0,7)===r.hasta.slice(0,7) ? `Del ${+r.desde.slice(8)} al ${diaDe(r.hasta)}` : `Del ${diaDe(r.desde)} al ${diaDe(r.hasta)}`;
  const nivel = x => (x.niveles||[]).filter(n=>n.nivel).map(n=>`${n.nombre} en ${N(n.nivel,n.nivel<100?2:0)} $`);
  app.innerHTML = `<h1>Qué mirar esta semana</h1>
    <p class="lead">${r.items.length ? `${cuando}. Entre ${N(r.examinados,0)} empresas, mineras y materias primas, ${r.items.length===1?'esta es la que se ha salido':'estas son las que más se han salido'} de lo normal.` : `${cuando} no ha pasado nada fuera de lo normal en las ${N(r.examinados,0)} empresas, mineras y materias primas que se revisan.`}</p>
    ${r.items.map(x=>`<section class="mira" id="${x.ticker}"><div><h2>${x.nombre} <small>${x.clase==='materia'?'':x.ticker+', '+x.sector}</small></h2><p>${x.frase}</p>
      ${nivel(x).length?`<p class="sub">${nivel(x).join('. ')}.</p>`:''}<div class="ir"><a href="${x.noticias}" target="_blank" rel="noopener">Buscar la noticia</a><a href="visor.html?v=${x.ticker}">Ver las velas</a></div></div>${trazo(x.fechas,x.cierres)}</section>`).join('')}
    ${r.items.length?'<p class="nota">Casi siempre hay una noticia detrás: unos resultados, una compra, un cambio de previsiones. Esto dice dónde mirar, no qué comprar.</p>':''}
    ${(r.anteriores||[]).length?`<h2>Las semanas anteriores</h2><p class="nota">Qué hizo cada una en el mes siguiente.</p>${tabla(['Empresa o materia prima','Semana','Qué pasó','Después','La bolsa'],r.anteriores.map(x=>`<tr><td>${x.nombre}</td><td>${fechaES(x.fecha)}</td><td>${x.dir>0?'Subió':'Cayó'}</td><td class="${tono(x.r)}">${N(x.r*100,1,true)}%${x.completo?'':' por ahora'}</td><td class="est-obs">${N(x.rr*100,1,true)}%</td></tr>`).join(''))}`:''}
    <h2>Cómo se elige</h2><p>Su mayor subida o caída semanal en un año, un precio que no se veía en dos, un nivel que cede o el doble de negociación de lo habitual. Hacen falta varias cosas a la vez. El criterio se fijó antes de ver a quién elegía, y todo lo elegido queda apuntado para comprobar si sirve. <a href="metodologia.html#mirar">Más detalle</a>.</p>`;
  castellano(app); acomoda();
  if(location.hash){ const d = document.getElementById(decodeURIComponent(location.hash.slice(1))); if(d) d.scrollIntoView(); }
}

// ---------- Qué funciona ----------
async function initResumen(){
  const doc = await cargaDoc(); if(!doc) return;
  const exps = doc.experimentos, g = doc.global, vol = x => /^garch_/.test(x.id);
  const agrupa = l => { const m = new Map(); l.forEach(x=>{ const k=x.id+'|'+x.nombre; if(!m.has(k)) m.set(k,{...x,v:[]}); m.get(k).v.push(x); }); return [...m.values()]; };
  const filas = (l,si) => agrupa(l).map(x=>`<tr><td class="nom"><a href="${url(x.id)}">${limpia(x.nombre)}</a></td><td>${si?marca(may(lista(x.v.map(y=>conUnidad(y.medida,y.valor))))):may(lista(x.v.map(y=>conUnidad(y.medida,y.valor))))}</td></tr>`).join('');
  const fav = g.supervivientes.filter(x=>x.favor), limpios = fav.filter(x=>!x.alerta&&!vol(x)), sucios = fav.filter(x=>x.alerta), malos = g.supervivientes.filter(x=>!x.favor);
  const nomVol = {garch_sp500:'el S&P 500', garch_oro:'el oro', garch_plata:'la plata', garch_platino:'el platino', garch_paladio:'el paladio', garch_cobre:'el cobre'};
  const filaVol = Object.keys(nomVol).map(id=>{ const t = fav.filter(x=>x.id===id), v = ['1 día','1 mes'].map(h=>t.find(x=>x.medida===h)).filter(Boolean).concat(t).slice(0,2).filter((x,i,a)=>a.indexOf(x)===i); return v.length ? `<tr><td class="nom"><a href="${url(id)}">Prever cuánto se moverá ${nomVol[id]}</a></td><td>${marca(`Se equivoca ${lista(v.map((x,i)=>`un ${N(x.valor,0)}%${i?'':' menos'} a ${x.medida.replace('1 día','un día').replace('1 sem','una semana').replace('2 sem','dos semanas').replace('1 mes','un mes').replace('3 meses','tres meses')}`))} que una media de los últimos días`)}</td></tr>` : ''; }).join('');
  const res = id => { const e = exps.find(x=>x.id===id); if(!e) return null; if(e.sin_datos) return e.modelo==='pares_sectores'?'nada':'sin muestra'; if(e.modelo==='forward'||e.id==='koncorde') return 'en curso'; if(e.referencia||e.panel) return '';
    const s = g.supervivientes.filter(x=>x.id===id), a = s.filter(x=>x.favor&&!x.alerta).length, b = s.filter(x=>!x.favor).length; return a&&b?'a favor y en contra':a?marca('a favor'):b?'en contra':s.length?'inflado':'nada'; };
  document.getElementById('app').innerHTML = `<h1>Qué funciona y qué no</h1>
    <p class="lead">${N(g.pruebas,0)} pruebas después: se puede prever cuánto se moverá el mercado, no hacia dónde. Hay formas de caer menos que la bolsa. Ninguna ha demostrado ser mejor negocio que comprar y esperar.</p>
    <h2>Lo que la suerte no explica</h2>
    ${tabla(['Idea','Resultado'],filaVol+filas(limpios,true),'lista')}
    <p class="nota" style="margin-top:14px">Tener menos bolsa, o repartirla, reduce la caída casi por construcción. Es útil, pero no es acertar.</p>
    ${malos.length?`<h2>Lo que sale al revés</h2><p class="nota">Ideas razonables que costaron dinero frente a la alternativa más simple.</p>${tabla(['Idea','Resultado'],filas(malos),'lista')}`:''}
    ${sucios.length?`<h2>Lo que parece bueno y no lo es</h2><p class="nota">Solo se puede probar con empresas que hoy siguen en el índice. Las que se hundieron no están, y su ausencia fabrica el resultado.</p>${tabla(['Idea','Resultado'],filas(sucios),'lista')}`:''}
    <h2>Todo lo probado</h2><p class="nota">Cada una tiene su página. También se pueden <a href="rentabilidades.html">comparar todas las estrategias</a> en una tabla.</p>
    <div class="indice">${GRUPOS.filter(x=>x[0]!=='En vivo').map(([t,items])=>{ const li = items.map(([id,n])=>[id,n,res(id)]).filter(x=>x[2]!==null); return li.length?`<div><h3>${t}</h3><ul>${li.map(([id,n,r])=>`<li><a href="${url(id)}">${n}</a><span>${r}</span></li>`).join('')}</ul></div>`:''; }).join('')}</div>`;
  muestra();
}

// ---------- En vivo ----------
const MESES_MIN = 24;
async function initVivo(){
  const doc = await cargaDoc(); if(!doc) return;
  const E = Object.fromEntries(doc.experimentos.map(e=>[e.id,e])), c = E.forward_carteras||{}, m = E.forward_mineras||{}, k = E.koncorde||{}, v = c.resumen_vivo;
  const T = {V1:'Ajustar la bolsa a la volatilidad', B3:'Bolsa, y defensivos con oro cuando pierde su media', C4:'60% bolsa y 40% bonos'};
  document.getElementById('app').innerHTML = `<h1>En vivo</h1>
    <p class="lead">Decisiones escritas antes de conocer el resultado, con dinero ficticio. Es la única prueba que no se puede trucar, y la más lenta: hasta los dos años no demuestra nada.</p>
    ${v?`<h2>Tres carteras</h2>${tabla(['Cartera',`Este mes`,'Frente a la bolsa'],Object.entries(v.posiciones||{}).map(([id,x])=>`<tr><td class="nom">${T[id]||id}</td><td>${x.posicion}</td><td><b class="${tono(v.difs[id])}">${N(v.difs[id],1,true)} puntos</b></td></tr>`).join(''),'lista')}<div class="lienzo"><canvas id="g1"></canvas></div><p class="nota" style="margin-top:12px">Desde agosto de 2026. <a href="${url('forward_carteras')}">Ver el detalle</a>.</p>`:''}
    ${m.resumen_vivo?`<h2>Cinco mineras</h2><p>Cada mes se eligen las cinco más baratas entre las que tienen poca deuda y generan caja. ${conclusion(m)}</p><div class="lienzo"><canvas id="g2"></canvas></div><p class="nota" style="margin-top:12px"><a href="${url('forward_mineras')}">Cuáles son y por qué</a>.</p>`:''}
    ${k.resumen_vivo?`<h2>Señales KONCORDE</h2><p>${N(k.resumen_vivo.operaciones,0)} compras apuntadas desde junio de 2026. ${conclusion(k)}</p><div class="lienzo"><canvas id="g3"></canvas></div><p class="nota" style="margin-top:12px"><a href="${url('koncorde')}">Ver las operaciones</a>.</p>`:''}`;
  [[c,'g1'],[m,'g2'],[k,'g3']].forEach(([e,id])=>{ if(e.curvas) lineas(id, e.curvas, {unidad:e.curva_unidad||'', base:1}); });
  muestra();
}

// ---------- Página de un experimento ----------
function tecnico(e, extra=''){
  const [gen,...resto] = (e.intro||'').split("<div class='vf-row'>");
  const t = [e.sin_datos&&!e.sin_datos_txt?'':gen.replace(/<b>Posición registrada.*$/s,''), e.nota_fdr, e.nota].filter(Boolean).map(x=>`<div class="texto">${x}</div>`).join('') + (resto.length?`<h3>La razón de cada una</h3>${resto.map(x=>"<div class='vf-row'>"+x.replace(/<b>(.*?)<\/b>/,(m,n)=>`<b>${limpia(n)}</b>`)).join('')}`:'') + extra
    + (e.tickers&&e.tickers.length?`<h3>Valores analizados</h3><p>${e.tickers.join(', ')}.</p>`:'');
  return t ? `<details class="tecnico"><summary>Cómo se ha medido</summary>${t}</details>` : '';
}
const siNo = (ok,lote) => ok ? 'sí' : lote ? 'no, se queda a las puertas' : 'no';
function loteHTML(e){
  const fs = e.figuras, fila = (n,m,v,u,lo,hi,p,ok,lo1,d) => `<tr><td>${n}</td><td>${m}</td><td>${N(v,d,true)}${u}</td><td class="est-obs">${IC(lo,hi,d)}</td><td>${N(p,4)}</td><td>${siNo(ok,lo1)}</td></tr>`;
  const pruebas = fs.flatMap(f=>{ const p=f.puntos[0], c=f.comp, n=limpia(f.nombre); return [
    fila(n,'Rentabilidad al mes',p.valor,'%',p.ic_lo,p.ic_hi,p.p,p.sig_fdr,p.lote,2), fila(n,'Sharpe',c.dsh,'',c.dsh_lo,c.dsh_hi,c.dsh_p,c.dsh_fdr,c.dsh_lote,2), fila(n,'Peor caída, puntos',c.ddd,'',c.ddd_lo,c.ddd_hi,c.ddd_p,c.ddd_fdr,c.ddd_lote,1)]; }).join('');
  return {html:tabla(CAB_EST, fs.map(f=>filaEstrategia(f)).join(''),'est'), extra:`<h3>Diferencia de Sharpe con su rival</h3><p>El punto es lo observado y la barra, lo que la suerte deja abierto. Si toca la línea del cero, puede no haber diferencia.</p>${bosque(fs.map(f=>({t:limpia(f.nombre), v:f.comp.dsh, lo:f.comp.dsh_lo, hi:f.comp.dsh_hi, firme:f.comp.dsh_fdr})))}<h3>Todas las pruebas</h3>${tabla(['Estrategia','Medida','Diferencia','Margen del 90%','p','Demostrado'],pruebas)}`};
}
function senalesHTML(e){
  const fs = e.figuras, cols = [...new Set(fs.flatMap(f=>f.puntos.map(p=>p.etiqueta)))];
  const filas = fs.map(f=>`<tr><td class="nom">${limpia(f.nombre)}<div class="sub">${N(f.n_eventos,0)} veces</div></td>${cols.map(c=>{ const p = f.puntos.find(x=>x.etiqueta===c);
      if(!p) return '<td>—</td>'; if(p.ic_lo===null) return `<td class="est-obs">muestra corta</td>`;
      return `<td title="${IC(p.ic_lo,p.ic_hi)}; p = ${N(p.p,4)}">${p.sig_fdr?marca(N(p.valor,1,true)+'%'):`<span class="est-obs">${N(p.valor,1,true)}%</span>`}</td>`; }).join('')}</tr>`).join('');
  const det = tabla(['Señal','Plazo','Ventaja','Margen del 90%','p','Demostrado'], fs.flatMap(f=>f.puntos.map(p=>`<tr><td>${limpia(f.nombre)}</td><td>${p.etiqueta}</td><td>${N(p.valor,2,true)}%</td><td class="est-obs">${IC(p.ic_lo,p.ic_hi)}</td><td>${N(p.p,4)}</td><td>${siNo(p.sig_fdr,p.lote)}</td></tr>`)).join(''));
  return {html:`<p class="nota">Cuánto más que de costumbre se movió el precio a favor de la señal. Lo subrayado no lo explica la suerte; lo demás, sí.</p>${tabla(['Señal',...cols],filas)}`, extra:`<h3>Todas las pruebas</h3>${det}`};
}
function opsHTML(e){
  if(!e.op_cols) return '';
  const cols = e.op_cols, ops = e.operaciones||[], par = e.id==='par_oro_plata', total = e.operaciones_total||ops.length;
  const celda = (o,c)=>{ const v = o[c.k]; if(v===null||v===undefined||v==='') return '<td>—</td>';
    if(c.k==='retorno'||c.k==='indice') return `<td class="${c.k==='retorno'?tono(+v):'est-obs'}">${N(v,1,true)}%</td>`; if(c.k==='fecha'||c.k==='fecha_salida') return `<td>${fechaES(v)}</td>`;
    return `<td${c.k==='ticker'?' class="titulo"':''}>${typeof v==='number'?N(v,2):String(v).toLowerCase()===v?v:c.k==='ticker'?v:may(v.toLowerCase())}${c.sufijo||''}</td>`; };
  return `<h2 id="operaciones">${par?'Veces que se han separado':'Últimas operaciones'}</h2><p class="nota">${par?'Se apunta cuando el precio relativo se aleja mucho de su media.':`Compra a la apertura siguiente a la señal y vende cuando el indicador gira. Las ${ops.length} últimas de ${N(total,0)}.`}</p>
    ${tabla(cols.map(c=>c.t), ops.length?ops.map(o=>`<tr>${cols.map(c=>celda(o,c)).join('')}</tr>`).join(''):`<tr><td colspan="${cols.length}" class="ops-empty">Todavía ninguna.</td></tr>`)}`;
}
const cifras = e => (e.cards||[]).length ? tabla(['',''], e.cards.map(c=>`<tr><td class="est-obs">${c.k}</td><td>${c.v}</td></tr>`).join('')).replace(/<thead>.*?<\/thead>/,'') : '';
function render(e){
  const app = document.getElementById('app'), t = TITULO[e.id]||e.etiqueta;
  document.title = `${t}. Neural Capital Research`;
  const vivo = e.modelo==='forward'||e.id==='koncorde', cab = `<a class="volver" href="${vivo?'vivo.html':'resumen.html'}">${vivo?'En vivo':'Qué funciona'}</a><h1>${t}</h1><p class="lead">${conclusion(e)}</p>`;
  if(e.panel){
    app.innerHTML = cab + `<h2>Lo que espera el modelo desde hoy</h2><p class="nota">Si la línea baja, el metal está agitado y se espera que se calme.</p><div class="lienzo"><canvas id="p1"></canvas></div>
      ${tabla(['Metal','Ahora','Lo normal en él'], e.metales.map(m=>`<tr><td><span class="punto" style="background:${suave(m.color)}"></span><a href="${url('garch_'+m.metal)}">${m.nombre}</a></td><td>${N(m.actual)}%</td><td class="est-obs">${N(m.largo_plazo)}%</td></tr>`).join(''))}<h2>Lo que se ha movido cada uno</h2><div class="lienzo"><canvas id="p2"></canvas></div>${tecnico(e)}`;
    new Chart(document.getElementById('p1'),{type:'line', data:{labels:e.plazos, datasets:e.metales.map(m=>({label:m.nombre, data:m.prev.map(p=>p.vol), borderColor:suave(m.color), backgroundColor:suave(m.color), borderWidth:2.4, pointRadius:3, tension:.25}))}, options:{responsive:true, maintainAspectRatio:false, interaction:{mode:'index',intersect:false}, plugins:{tooltip:{callbacks:{label:c=>`${c.dataset.label}: ${N(c.parsed.y)}%`}}}, scales:ejes({ticks:{maxRotation:0}},{ticks:{maxTicksLimit:6,callback:v=>v+'%'}})}});
    lineas('p2', e.metales.map(m=>({nombre:m.nombre, color:m.color, datos:m.hist||[], ancho:1.5})), {unidad:'%', dec:0}); return muestra();
  }
  if((e.figuras||[]).length){ const r = e.figuras[0].comp ? loteHTML(e) : senalesHTML(e); app.innerHTML = cab + `<div class="bloque">${r.html}</div>` + tecnico(e,r.extra); return muestra(); }
  const cs = e.curvas || (e.curva&&e.curva.length ? [{nombre:e.curva_nombre||(e.curva2?'Modelo':'Valor'), color:e.curva_color||e.color, datos:e.curva}, ...(e.curva2&&e.curva2.datos?[{nombre:e.curva2.nombre||'Referencia', color:'#8a97a6', datos:e.curva2.datos, ancho:1.6}]:[])] : null);
  const pv = e.prevision, hz = (e.horizonte||{}).puntos ? e.horizonte : null, pos = (e.intro||'').match(/<div class='ops-scroll'.*<\/div>/s);
  app.innerHTML = cab
    + (pos && e.id==='forward_carteras' ? '<h2>Este mes</h2>'+pos[0] : '')
    + (pv ? `<h2>Lo que espera desde hoy</h2><p>${pv.regimen}</p><div class="lienzo bajo"><canvas id="pv"></canvas></div><p class="nota" style="margin-top:10px">Volatilidad anual prevista para cada plazo, con el margen en que suele equivocarse.</p>` : '')
    + (cs ? `<h2>${vivo?'Cómo va':'Cómo fue'}</h2><div class="lienzo"><canvas id="eq"></canvas></div>${e.curva_sub&&!vivo&&!pv?`<p class="nota" style="margin-top:12px">${e.curva_sub}</p>`:''}` : '') + (e.tabla||'')
    + opsHTML(e) + (e.cards&&e.cards.length?`<h2>En cifras</h2>${cifras(e)}`:'')
    + tecnico(e, hz?`<h3>Según el plazo</h3><div class="lienzo bajo"><canvas id="hz"></canvas></div>${tabla(['Plazo','Media','Margen del 90%','p'], hz.puntos.map(p=>`<tr><td>${p.etiqueta}</td><td>${N(p.valor,2,true)}${hz.unidad||'%'}</td><td class="est-obs">${IC(p.ic_lo,p.ic_hi)}</td><td>${N(p.p,4)}</td></tr>`).join(''))}${hz.nota?`<p>${hz.nota}</p>`:''}`:'');
  if(cs) lineas('eq', cs, {unidad:e.curva_unidad||'×', base:e.curva_base===undefined?1:e.curva_base});
  if(pv) banda('pv', pv.puntos, {claves:['vol','lo','hi'], ref:pv.largo_plazo, dec:1, signo:false});
  if(hz){ const d = app.querySelector('.tecnico'); d.addEventListener('toggle',()=>{ if(d.open && !d.dataset.g){ d.dataset.g = 1; banda('hz', hz.puntos, {unidad:hz.unidad||'%'}); } }); }
  muestra();
}
async function initLab(){
  const viejos = {garch_vol:'garch_oro', figuras:'figuras_tecnicas'}, pide = new URLSearchParams(location.search).get('id')||'forward_carteras', id = viejos[pide]||pide;
  const doc = await cargaDoc(); if(!doc) return;
  const e = doc.experimentos.find(x=>x.id===id);
  if(!e){ document.getElementById('app').innerHTML = '<h1>Esta prueba no está disponible hoy</h1><p>Normalmente es porque no llegaron los datos. Vuelve a mirar mañana, o elige otra en <a href="resumen.html">Qué funciona</a>.</p>'; return; }
  render(e);
  if(location.hash==='#operaciones'){ const o = document.getElementById('operaciones'); if(o) o.scrollIntoView(); }
}

// ---------- Comparar estrategias ----------
async function initComparador(){
  const doc = await cargaDoc(); if(!doc) return;
  const todas = doc.experimentos.flatMap(e=>(e.figuras||[]).filter(f=>f.comp).map(f=>({f,e}))), app = document.getElementById('app');
  const vistas = {bolsa:['Frente a la bolsa', x=>/S&P 500/.test(x.f.comp.rival)], demo:['Con algo demostrado', x=>x.f.puntos[0].sig_fdr||x.f.comp.dsh_fdr||x.f.comp.ddd_fdr], todas:['Todas', ()=>true]};
  const orden = {sh:['Sharpe',c=>c.sh-c.sh_r], cagr:['rentabilidad',c=>c.cagr-c.cagr_r], dd:['caída',c=>c.dd-c.dd_r]}; let vista='bolsa', por='sh';
  app.innerHTML = `<a class="volver" href="resumen.html">Qué funciona</a><h1>Todas las estrategias</h1>
    <p class="lead">Cada punto es una estrategia. Cuanto más arriba, más rentable; cuanto más a la derecha, menos cayó. El punto dorado es comprar la bolsa y esperar.</p><div class="lienzo" style="height:360px"><canvas id="nube"></canvas></div>
    <div class="tira" id="vistas">${Object.entries(vistas).map(([k,[t]])=>`<button type="button" data-v="${k}">${t}</button>`).join('')}</div>
    <p class="nota" style="margin-top:14px">Ordenadas por ventaja en ${Object.entries(orden).map(([k,[t]])=>`<button type="button" class="orden" data-o="${k}">${t}</button>`).join(', ')}.</p><div id="lista"></div>`;
  const pinta = () => {
    document.querySelectorAll('#vistas button').forEach(b=>b.classList.toggle('aqui',b.dataset.v===vista)); document.querySelectorAll('.orden').forEach(b=>b.classList.toggle('aqui',b.dataset.o===por));
    const f = orden[por][1], d = document.getElementById('lista');
    d.innerHTML = tabla(CAB_EST, todas.filter(vistas[vista][1]).sort((a,b)=>f(b.f.comp)-f(a.f.comp)).map(x=>filaEstrategia(x.f,x.e)).join('')||'<tr><td colspan="5" class="ops-empty">Ninguna.</td></tr>','est'); castellano(d); acomoda(d);
  };
  app.addEventListener('click', ev=>{ const b = ev.target.closest('[data-v],[data-o]'); if(!b) return; if(b.dataset.v) vista = b.dataset.v; else por = b.dataset.o; pinta(); });
  pinta();
  const nube = todas.filter(vistas.bolsa[1]), cv = document.getElementById('nube');
  if(cv && window.Chart && nube.length){
    const ref = nube.reduce((a,b)=>b.f.comp.meses>a.f.comp.meses?b:a).f.comp, ok = ({f})=>[[f.puntos[0].sig_fdr,f.puntos[0].valor],[f.comp.dsh_fdr,f.comp.dsh],[f.comp.ddd_fdr,f.comp.ddd]].filter(x=>x[0]).map(x=>x[1]);
    new Chart(cv,{type:'scatter', data:{datasets:[{data:nube.map(x=>({x:x.f.comp.dd,y:x.f.comp.cagr,n:limpia(x.f.nombre)})), pointRadius:6, pointHoverRadius:8, backgroundColor:nube.map(x=>{ const v=ok(x); return !v.length?color('gris'):v.some(z=>z<0)?color('baja'):color('sube'); })},
        {data:[{x:ref.dd_r,y:ref.cagr_r,n:'Comprar la bolsa y esperar'}], pointRadius:9, pointHoverRadius:11, backgroundColor:color('oro')}]},
      options:{responsive:true, maintainAspectRatio:false, plugins:{legend:{display:false}, tooltip:{callbacks:{label:c=>`${c.raw.n}: ${N(c.raw.y)}% al año, peor caída ${N(c.raw.x)}%`}}},
        scales:ejes({title:{display:true,text:'Peor caída'}, ticks:{callback:v=>N(v,0)+'%'}},{title:{display:true,text:'Rentabilidad al año'}, ticks:{callback:v=>N(v,0)+'%'}})}});
  }
  muestra();
}

// ---------- Gráficos con figuras ----------
const V = {g:null, v:{}, tf:'diario', tk:null}, TFS = ['diario','intradia','mensual'];
async function initVisor(){
  const app = document.getElementById('app'); let res;
  try{ let sem; [V.g,sem,res] = await Promise.all([pideJSON('graficos.json'), pideJSON('graficos_semana.json').catch(()=>null), pideJSON('resultados.json').then(exige).catch(()=>null)]);
    V.g.diario = V.g.diario||{}; if(sem) for(const [t,v] of Object.entries(sem.valores)) V.g.diario[t] = {fechas:sem.fechas, ...v}; }      // materias primas, mineras y grandes valores
  catch(e){ app.innerHTML = '<h1>Los gráficos no están listos</h1><p>Vuelve a mirar dentro de unas horas.</p>'; return; }
  const ver = id => { const e = res && res.experimentos.find(x=>x.id===id); return Object.fromEntries(((e&&e.figuras)||[]).map(f=>[f.tipo,f.puntos.filter(p=>p.sig_fdr)])); };
  V.v = {diario:ver('figuras_tecnicas'), intradia:ver('figuras_intradia'), mensual:ver('figuras_mensual')};
  app.innerHTML = `<h1>Gráficos</h1><p class="lead">Lo que marcaría un analista con las reglas de los manuales: niveles donde el precio se ha girado varias veces, líneas con tres toques, dobles techos y suelos.</p>
    <select id="tk" aria-label="Elegir valor"></select><div class="tira" id="tf">${[['diario','Por días'],['intradia','Por horas'],['mensual','Por meses']].map(([k,t])=>`<button type="button" data-t="${k}">${t}</button>`).join('')}</div>
    <div class="lienzo" id="caja" style="height:auto"><canvas id="velas"></canvas></div><div id="leyenda"></div>`;
  document.getElementById('tf').addEventListener('click', e=>{ const b = e.target.closest('[data-t]'); if(b){ V.tf = b.dataset.t; pintaVisor(); } });
  document.getElementById('tk').addEventListener('change', e=>{ V.tk = e.target.value; pintaVisor(); });
  const nombre = t => { const d = TFS.map(k=>(V.g[k]||{})[t]).find(x=>x&&x.nombre&&x.nombre!==t); return d ? d.nombre : t; }, todos = [...new Set(TFS.flatMap(k=>Object.keys(V.g[k]||{})))];
  const grupos = ['Materias primas','Empresas','Mineras de oro y plata'], de = t => ((V.g.diario||{})[t]||{}).grupo||'Empresas';
  document.getElementById('tk').innerHTML = grupos.map(g=>{ const l = todos.filter(t=>de(t)===g).map(t=>[nombre(t),t]).sort((a,b)=>a[0].localeCompare(b[0],'es')); return l.length?`<optgroup label="${g}">${l.map(([n,t])=>`<option value="${t}">${n}${n!==t&&g!=='Materias primas'?` (${t})`:''}</option>`).join('')}</optgroup>`:''; }).join('');
  const q = (new URLSearchParams(location.search).get('v')||'').toUpperCase(); const algo = t => { const d = (V.g.diario||{})[t]; return d && (d.figuras||[]).length+(d.vigentes||[]).length; };
  V.tk = todos.includes(q) ? q : ['GLD','SLV','CPER','USO','AAPL'].find(algo)||todos[0]||null;
  pintaVisor(); let t; window.addEventListener('resize', ()=>{ clearTimeout(t); t = setTimeout(pintaVisor,150); });
}
function pintaVisor(){
  const hay = TFS.filter(k=>(V.g[k]||{})[V.tk]), ley = document.getElementById('leyenda'); if(!hay.includes(V.tf)) V.tf = hay[0]||'diario';
  const G = V.g[V.tf]||{}; document.getElementById('tk').value = V.tk;
  document.querySelectorAll('#tf button').forEach(b=>{ b.classList.toggle('aqui',b.dataset.t===V.tf); b.hidden = hay.length<2 || !hay.includes(b.dataset.t); });
  if(!G[V.tk]){ dibuja(null); ley.innerHTML = '<p class="nota">Hoy no han llegado los datos. Vuelve a mirar mañana.</p>'; return; }
  const d = ventana(G[V.tk]); dibuja(d);
  const ver = V.v[V.tf]||{}, prec = x => N(x, x<100?2:0)+' $';
  const medido = t => { const v = ver[t]; return !v ? '' : v.length ? ` Medido en 60 valores: ${v.map(p=>conUnidad(p.etiqueta,p.valor)).join(', ')}.` : ' Medido en 60 valores, no anticipa nada.'; };
  const hechas = (d.figuras||[]).slice().reverse().map(f=>{ const r = f.trazos.find(t=>t.k==='rompe'); return `<li><span class="punto" style="background:${suave(f.color)}"></span><b>${f.nombre}</b>, ${diaVela(d.fechas[f.break])}, a ${prec(r.y)}${f.toques>2?`, tras ${f.toques} toques`:''}.<span class="est-obs">${medido(f.tipo)}</span></li>`; });
  const vivas = (d.vigentes||[]).filter(v=>v.nivel).map(v=>`<li><b>${v.nombre}</b> en ${prec(v.nivel)}, con ${v.toques} toques.</li>`);
  const corta = d.velas.length<G[V.tk].velas.length, fondo = G[V.tk].grupo==='Materias primas' ? `Precio del fondo ${V.tk}, que invierte en ello. ` : '';
  ley.innerHTML = (fondo||corta?`<p class="nota" style="margin-top:10px">${fondo}${corta?'En una pantalla más ancha cabe el periodo entero.':''}</p>`:'')+(vivas.length?`<h2>Sigue en pie</h2><ul class="llana">${vivas.join('')}</ul>`:'') + (hechas.length?`<h2>Ya se ha roto</h2><ul class="llana">${hechas.join('')}</ul>`:'') + (!vivas.length&&!hechas.length?'<p class="nota" style="margin-top:20px">En este gráfico no hay ninguna figura que cumpla las reglas. Es lo normal.</p>':'');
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
  x.font = `${W<560?13:14.5}px "Alegreya Sans",sans-serif`; x.textBaseline = 'middle'; x.lineWidth = 1;
  const paso = (()=>{ const b=(hi-lo)/5, e=10**Math.floor(Math.log10(b)); return [1,2,2.5,5,10].map(k=>k*e).find(k=>k>=b); })();      // marcas redondas
  for(let p=Math.ceil(lo/paso)*paso; p<hi; p+=paso){ x.strokeStyle=K.linea; x.beginPath(); x.moveTo(0,Y(p)); x.lineTo(W-R,Y(p)); x.stroke(); x.fillStyle=K.suave; x.fillText(N(p,paso<1?2:0),W-R+8,Y(p)); }
  if(d.fechas){ x.textBaseline='alphabetic'; x.fillStyle=K.suave; const q = W<560?2:4, et = f=>/^\d{4}-\d\d/.test(f)?(V.tf==='intradia'?`${+f.slice(8,10)} ${MES[+f.slice(5,7)-1].slice(0,3)}`:W<560?`${MES[+f.slice(5,7)-1].slice(0,3)} ${f.slice(0,4)}`:mesDe(f.slice(0,7)+'-01')):f; for(let k=0;k<=q;k++){ const i=Math.round(k*(n-1)/q); x.textAlign=k===0?'left':k===q?'right':'center'; x.fillText(et(d.fechas[i]),k===0?0:k===q?W-R:X(i),H-5); } x.textAlign='left'; }
  const g = Math.max(1,Math.min(9,w*.62));
  vs.forEach((v,i)=>{ const [o,h,l,c]=v, k=c>=o?K.sube:K.baja, a=X(i); x.globalAlpha=.78; x.strokeStyle=k; x.fillStyle=k; x.beginPath(); x.moveTo(a,Y(h)); x.lineTo(a,Y(l)); x.stroke(); const y=Math.min(Y(o),Y(c)); x.fillRect(a-g/2,y,g,Math.max(1,Math.abs(Y(o)-Y(c)))); });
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

// ---------- Arranque ----------
document.addEventListener('DOMContentLoaded', ()=>{
  const p = document.body.dataset.page, ini = {index:initMirar, lab:initLab, resumen:initResumen, rentabilidades:initComparador, vivo:initVivo, visor:initVisor}[p];
  const vivo = p==='lab' && /^(forward_\w+|koncorde)$/.test(new URLSearchParams(location.search).get('id')||'forward_carteras');
  mountNav(vivo?'vivo':p==='lab'||p==='rentabilidades'?'resumen':p); preparaChart();
  // el lienzo no espera a la letra: se pinta cuando está cargada
  if(ini) (document.fonts && document.fonts.load ? Promise.race([document.fonts.load('15px "Alegreya Sans"'), new Promise(r=>setTimeout(r,1200))]) : Promise.resolve()).then(ini, ini);
});
