// ====== Analista del laboratorio ======
// Dos capas. 1) Un razonamiento por reglas sobre los datos publicados: calcula, compara y concluye; no puede
// inventar una cifra. 2) Opcional, un modelo de lenguaje pequeño que corre en el navegador y comenta ese
// informe; cada número que escriba se coteja con el informe y se marca si no aparece en él.
(function(){
'use strict';
const WEBLLM = 'https://cdn.jsdelivr.net/npm/@mlc-ai/web-llm@0.2.89/+esm';
const MODELO = 'Llama-3.2-1B-Instruct-q4f16_1-MLC', MODELO_32 = 'Llama-3.2-1B-Instruct-q4f32_1-MLC';      // el segundo, para tarjetas gráficas sin media precisión

const $ = id => document.getElementById(id);
const esc = s => { const d=document.createElement('div'); d.textContent=s==null?'':s; return d.innerHTML; };
const plano = h => { const d=document.createElement('div'); d.innerHTML=(h||'').replace(/<\/(tr|div|p|li)>/gi,' ').replace(/<\/(td|th)>/gi,' · ').replace(/<br\s*\/?>/gi,' '); return d.textContent.replace(/\s+/g,' ').trim(); };
const corto = s => limpia(s||'');
const norm = s => (s||'').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/[^a-z0-9/%&]+/g,' ').trim();
const P = x => N(x,1,true), pct = x => N(x,1)+'%';

/** CSV con campos entrecomillados (las posiciones llevan comas). */
function csv(txt){
  const filas=[]; let f=[], c='', q=false;
  for(let i=0;i<txt.length;i++){ const ch=txt[i];
    if(q){ if(ch==='"'){ if(txt[i+1]==='"'){ c+='"'; i++; } else q=false; } else c+=ch; }
    else if(ch==='"') q=true;
    else if(ch===','){ f.push(c); c=''; }
    else if(ch==='\n'){ f.push(c.replace(/\r$/,'')); filas.push(f); f=[]; c=''; }
    else c+=ch; }
  if(c||f.length){ f.push(c); filas.push(f); }
  const cab = filas.shift()||[];
  return filas.filter(r=>r.length>1).map(r=>Object.fromEntries(cab.map((k,i)=>[k,(r[i]||'').trim()])));
}

// ---------- Datos ----------
let DOC=null, EXP={}, EST=[], MINERAS=[], SENALES=[], FRAGS=[], RADAR=null, SEM=null;
async function cargar(){
  const texto = u => fetch(u,{cache:'no-cache'}).then(r=>r.ok?r.text():'').catch(()=> '');
  const [doc,m,s,rd,sem] = await Promise.all([pideJSON('resultados.json').then(exige), texto('forward_mineras.csv'), texto('senales_log.csv'), pideJSON('radar.json').catch(()=>null), pideJSON('graficos/diario.json').catch(()=>null)]);
  RADAR = rd; SEM = sem && sem.valores;
  DOC = doc; doc.experimentos.forEach(e=>{ EXP[e.id]=e; });
  EST = doc.experimentos.flatMap(e=>(e.figuras||[]).filter(f=>f.comp).map(f=>({f,e})));
  MINERAS = csv(m); SENALES = csv(s);
  doc.experimentos.forEach(e=>{
    plano([e.intro,e.nota_fdr,e.nota].join(' ')).split(/(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚ«¿])/).reduce((a,x)=>{
      if(a.length && (a[a.length-1]+x).length<340) a[a.length-1]+=' '+x; else a.push(x); return a; },[])
      .forEach(t=>{ if(t.length>40) FRAGS.push({t, e, n:norm(e.etiqueta+' '+t)}); });
  });
}

// ---------- Informes ----------
// Cada informe es {titulo, url, partes:[[encabezado, html]]}. `plano()` lo convierte en contexto para el modelo.
const enlace = (id,t) => `<a href="lab.html?id=${id}">${esc(t)}</a>`;
/** Años de datos para que la diferencia observada, de ser real, se demostrara al 90%. */
function anosParaDemostrar(d,lo,hi,meses){
  const se=(hi-lo)/3.29, t=Math.abs(d)/se; if(!(t>0.05)) return null;
  return meses/12*Math.pow(1.645/t,2);
}
/** «del S&P 500», «del mismo índice», «de V1f», «de las 9 clases…» */
const de = x => /^el /.test(x)?'del '+x.slice(3):/^(S&P|50\/50|60\/40)/.test(x)?'del '+x:'de '+x;
function informeEstrategia({f,e}){
  const c=f.comp, p=f.puntos[0], dR=c.cagr-c.cagr_r, dD=c.dd-c.dd_r, partes=[];
  if(f.razon) partes.push(['Hipótesis', esc(plano(f.razon))]);
  partes.push(['Resultado', `Del ${c.desde.slice(0,4)} a hoy (${c.meses} meses): <b>${pct(c.cagr)}</b> anual, frente al ${pct(c.cagr_r)} ${esc(de(c.rival))}. Caída máxima del <b>${pct(c.dd)}</b>, frente al ${pct(c.dd_r)}. Sharpe de <b>${N(c.sh,2)}</b>, frente a ${N(c.sh_r,2)}.`]);
  const dem=[], no=[];
  (p.sig_fdr?dem:no).push('rentabilidad'); (c.dsh_fdr?dem:no).push('Sharpe'); (c.ddd_fdr?dem:no).push('caída máxima');
  const junta = a => a.length<2?a.join(''):a.slice(0,-1).join(', ')+' y '+a[a.length-1];
  let t = dem.length ? `Diferencia significativa en ${junta(dem)}.${no.length?` No lo es en ${junta(no)}.`:''}` : 'Ninguna diferencia es significativa: ni en rentabilidad, ni en Sharpe, ni en caída máxima.';
  const a = anosParaDemostrar(c.dsh,c.dsh_lo,c.dsh_hi,c.meses);
  if(!c.dsh_fdr && a) t += a<=c.meses/12 ? ' La de Sharpe lo sería por separado, pero no tras corregir por el número de pruebas.' : a>150 ? ' La de Sharpe es demasiado pequeña para contrastarla con la historia disponible.'
    : ` De mantenerse, la de Sharpe necesitaría unos <b>${Math.ceil(a)} años</b> de datos; hay ${N(c.meses/12,0)}.`;
  partes.push(['Significación', t]);
  let l;
  if(f.alerta) l='Resultado con sesgo de supervivencia: la muestra solo incluye empresas que siguen hoy en el índice. No debe usarse para decidir.';
  else if(c.ddd_fdr && c.ddd>0 && dR<=0) l=`Reduce el riesgo a cambio de rentabilidad: ${N(-dR,1)} puntos menos al año y una caída máxima ${N(dD,0)} puntos menor.`;
  else if(c.ddd_fdr && c.ddd<0 && dR<=0) l=`Cae ${N(-dD,0)} puntos más que su referencia, sin mayor rentabilidad.`;
  else if(p.sig_fdr && p.valor<0) l='Rentabilidad significativamente inferior a la de su referencia.';
  else if(dR<=0 && dD>5) l=`Caída máxima ${N(dD,0)} puntos menor a cambio de ${N(-dR,1)} puntos al año. La mejora procede de una o dos crisis y no es significativa.`;
  else if(dR>0 && !p.sig_fdr) l='Mejor resultado en la muestra, sin significación estadística.';
  else if(p.sig_fdr && p.valor>0) l = c.dsh_fdr&&c.dsh>0 ? 'Mayor rentabilidad y mayor Sharpe. Pendiente de confirmar con datos posteriores.'
    : `Mayor rentabilidad por asumir más riesgo${dD<0?`: la caída máxima es ${N(-dD,0)} puntos mayor`:''} y el Sharpe apenas cambia.`;
  else l='Sin diferencias relevantes frente a su referencia.';
  partes.push(['Lectura', l]);
  const vivo = ((EXP.forward_carteras||{}).resumen_vivo||{}), k = {'V1 ·':'V1','1 · V':'V1','B3 ·':'B3','C4 ·':'C4'}[f.nombre.slice(0,4)];
  if(k && vivo.difs && vivo.difs[k]!==undefined) partes.push(['En vivo', `Lleva ${vivo.meses} meses de registro: ${P(vivo.difs[k])} puntos frente a la bolsa, muestra insuficiente. ${enlace('forward_carteras','Ver el registro')}.`]);
  return {titulo:limpia(f.nombre), url:'lab.html?id='+e.id, fuente:e.etiqueta, partes};
}
function informeSenales(e, soloTipo){
  const fs = e.figuras.filter(f=>!soloTipo||f.tipo===soloTipo), partes=[];
  const todas = fs.flatMap(f=>f.puntos.map(p=>({f,p}))), ok = todas.filter(x=>x.p.sig_fdr);
  partes.push(['Pruebas', `${todas.length} combinaciones de señal y plazo sobre ${N(fs.reduce((a,f)=>a+(f.n_eventos||0),0),0)} eventos. ${esc(plano((e.intro||'').split("<div class='vf-row'>")[0]).slice(0,330))}`]);
  partes.push(['Resultado', ok.length ? 'Significativas: '+ok.map(x=>`<b>${esc(corto(x.f.nombre))}</b> a ${esc(x.p.etiqueta)}, ${P(x.p.valor)}% (${x.p.valor>0?'a favor':'en contra'}${x.f.alerta?', con sesgo de supervivencia':''})`).join('; ')+'.'
    : 'Ninguna es significativa tras corregir por el número de pruebas.']);
  const fav = ok.filter(x=>x.p.valor>0&&!x.f.alerta), con = ok.filter(x=>x.p.valor<0);
  partes.push(['Lectura', fav.length?'Efecto a favor, de tamaño comparable a los costes de operar.'
    : con.length?'El efecto tiene el sentido contrario al de los manuales.'
    : ok.length?'El resultado a favor tiene sesgo de supervivencia y no es fiable.'
    : 'Sin base para operar con estas señales.']);
  return {titulo:soloTipo?corto(fs[0].nombre):TITULO[e.id]||e.etiqueta, url:'lab.html?id='+e.id, fuente:e.etiqueta, partes};
}
function informeGeneral(e){
  if(e.figuras && e.figuras.length) return e.figuras[0].comp ? informeLote(e) : informeSenales(e);
  const h=e.headline, s=e.significancia||{}, partes=[];
  if(e.sin_datos_txt) partes.push(['Estado', esc(e.sin_datos_txt)]);
  if(h){
    partes.push(['Resultado', `${esc(h.etiqueta)}: <b>${N(h.valor,h.decimales,h.sufijo!=='')}${esc(h.sufijo||'')}</b>.`+((e.cards||[]).length?' '+e.cards.slice(0,5).map(c=>`${esc(c.k)}: ${esc(c.v)}`).join(' · ')+'.':'')]);
    partes.push(['Significación', e.alerta ? `${s.p_valor<=0.10?'p = '+N(s.p_valor,3)+', pero c':'C'}on sesgo de supervivencia: la muestra solo incluye empresas que siguen hoy en el índice.` : s.p_valor==null ? esc(s.etiqueta||'Todavía no hay muestra para medirlo.')+(s.pendiente?'.':'')
      : s.p_valor<=0.10 ? `p = ${N(s.p_valor,4)}, significativo ${h.valor>0?'a favor':'<b>en contra</b>'} de la hipótesis.`
      : `p = ${N(s.p_valor,2)}, no significativo.`]);
  }
  if(e.prevision) partes.push(['Previsión actual', `${esc(e.prevision.regimen)} `+e.prevision.puntos.filter(p=>[1,21,63,252].includes(p.h)).map(p=>`${esc(p.etiqueta)}: ${pct(p.vol)} [${N(p.lo)}; ${N(p.hi)}]`).join(' · ')+'. Es la amplitud esperada de los movimientos, no su dirección.']);
  const n = plano(e.nota||'').split(/(?<=\.)\s/).slice(0,2).join(' ');
  if(n && !e.prevision) partes.push(['Nota', esc(n)]);
  return {titulo:TITULO[e.id]||e.etiqueta, url:'lab.html?id='+e.id, fuente:e.etiqueta, partes};
}
function informeLote(e){
  const fs=e.figuras, dem=fs.filter(f=>f.puntos[0].sig_fdr||f.comp.dsh_fdr||f.comp.ddd_fdr), buenas=dem.filter(f=>!f.alerta&&((f.comp.ddd_fdr&&f.comp.ddd>0)||(f.comp.dsh_fdr&&f.comp.dsh>0)||(f.puntos[0].sig_fdr&&f.puntos[0].valor>0)));
  const mejor=[...fs].sort((a,b)=>b.comp.dsh-a.comp.dsh)[0];
  return {titulo:TITULO[e.id]||e.etiqueta, url:'lab.html?id='+e.id, fuente:e.etiqueta, partes:[
    ['Pruebas', `${fs.length} estrategias con tres pruebas cada una (rentabilidad, Sharpe y caída máxima).`],
    ['Resultado', dem.length?dem.map(f=>`<b>${esc(limpia(f.nombre))}</b>: ${plano(chipsVeredicto(f))}`).join('. ')+'.':'Ninguna presenta una diferencia significativa.'],
    ['Lectura', (buenas.length?'Las diferencias a favor se concentran en la caída máxima, no en la rentabilidad. ':'')+`El mayor Sharpe de la muestra corresponde a <b>${esc(limpia(mejor.nombre))}</b> (Sharpe ${N(mejor.comp.sh,2)} frente a ${N(mejor.comp.sh_r,2)})${mejor.comp.dsh_fdr?'':', diferencia no significativa'}.`],
    ['Estrategias', fs.slice(0,8).map(f=>`<button class="enlace" data-q="${esc(f.nombre)}">${esc(limpia(f.nombre))}</button>`).join(', ')]]};
}
/** La lista de la semana. */
function informeRadar(tk){
  const it=(RADAR.items||[]).filter(x=>!tk||x.ticker===tk);
  return {titulo:'Movimientos de la semana', url:'resumen.html', fuente:'Resumen', partes: it.length ? [...it.map(x=>[x.nombre, esc(x.frase)]), ['','No es una recomendación de inversión.']] : [['','Sin variaciones inusuales esta semana.']]};
}
/** Cómo está un valor de los que se dibujan: precio, recorrido, niveles cercanos y si esta semana destaca. */
function partesValor(tk){
  const v=SEM[tk], c=v.velas.map(x=>x[3]), h=v.velas.map(x=>x[1]), l=v.velas.map(x=>x[2]), n=c.length, u=c[n-1], r=k=>n>k?(u/c[n-1-k]-1)*100:null, d=x=>`${N(x,x<100?2:0)} $`, dijo=k=>`${P(r(k),1)}%`;
  const alto=Math.max(...h), bajo=Math.min(...l), x=RADAR&&(RADAR.items||[]).find(i=>i.ticker===tk), partes=[];
  partes.push(['Precio', `${d(u)}${v.grupo==='Materias primas'?` (fondo ${tk})`:''}. En la última semana, ${dijo(5)}; en un mes, ${dijo(21)}; en seis meses, ${dijo(126)}. En el último año se ha movido entre ${d(bajo)} y ${d(alto)}: está ${N((1-u/alto)*100,0)>0?`un ${N((1-u/alto)*100,0)}% por debajo del máximo`:'en máximos'}.`]);
  partes.push(['Semana', x ? esc(x.frase) : 'Sin variaciones inusuales.']);
  const niv=(v.vigentes||[]).filter(z=>z.nivel);
  partes.push(['Niveles', (niv.length?niv.map(z=>`${esc(z.nombre)} en ${d(z.nivel)}, con ${z.toques} toques`).join('. ')+'.':'Ninguno próximo al precio.')+` <a href="visor.html?v=${tk}">Ver el gráfico</a>.`]);
  return partes;
}
function valorDe(q,n){
  if(!SEM) return null;
  const mayus=(q.match(/\b[A-Z]{1,5}(?:-[A-Z])?\b/g)||[]).find(t=>SEM[t]&&t.length>1); if(mayus) return mayus;
  const alias={gas:'UNG',petroleo:'USO',crudo:'USO',uranio:'URA'}, a=Object.keys(alias).find(k=>new RegExp('\\b'+k+'\\b').test(n)&&SEM[alias[k]]); if(a) return alias[a];
  return Object.keys(SEM).find(t=>{ const m=norm(SEM[t].nombre).trim(); return m.length>2 && new RegExp('\\b'+m.replace(/[^a-z0-9 ]/g,'.')+'\\b').test(n); })||null;
}
/** Qué carteras hay registradas este mes y cómo van. */
function informeCarteras(){
  const e=EXP.forward_carteras||{}, v=e.resumen_vivo, M=(EXP.forward_mineras||{}).resumen_vivo;
  if(!v||!v.posiciones) return informeGeneral(e);
  const T={V1:'Volatilidad objetivo',B3:'Defensivos + oro',C4:'Bolsa 60 / bonos 40'}, mes=MINERAS.reduce((a,r)=>r.mes>a?r.mes:a,'');
  return {titulo:'Carteras de '+new Date(v.mes+'-15').toLocaleDateString('es-ES',{month:'long',year:'numeric'}), url:'lab.html?id=forward_carteras', fuente:'Registro en vivo', partes:[
    ...Object.entries(v.posiciones).map(([k,x])=>[T[k]||k, `<b>${esc(x.posicion)}</b> (${esc(x.contexto)}). Lleva ${P(v.difs[k])} puntos frente a la bolsa.`]),
    ...(M?[['Mineras', `<b>${MINERAS.filter(r=>r.mes===mes).map(r=>r.ticker).join(', ')}</b>. La selección lleva ${P(M.difs.mineras)} puntos frente a GDX.`]]:[]),
    ['Lectura', `Posiciones simuladas, registradas antes de conocer el resultado. Con ${v.meses} meses la muestra es insuficiente.`]]};
}
function informeMinera(tk){
  const filas=MINERAS.filter(r=>r.ticker===tk), e=EXP.forward_mineras||{}, motivo=(e.descartadas||{})[tk], partes=[];
  const ultimo=MINERAS.reduce((a,r)=>r.mes>a?r.mes:a,''), dentro=filas.some(r=>r.mes===ultimo);
  partes.push(['Situación', dentro?`Está en la selección de ${ultimo}: ${esc(filas[filas.length-1].metrica_orden)}, a ${N(filas[filas.length-1].precio,2)} $ al registrarse.`
    : filas.length?`Estuvo en la selección (${filas.map(r=>r.mes).join(', ')}) y ya no está.`:'Nunca ha entrado en la selección.']);
  if(motivo && !dentro) partes.push(['Motivo de exclusión', esc(motivo)+'.']);
  if(tk==='HMY'||tk==='DRD') partes.push(['Corrección', 'Publica sus cuentas en rands y Yahoo las mezcla con una cotización en dólares. Entre septiembre y enero eso la dejó fuera por error. Se corrige desde febrero de 2027; lo ya registrado no se toca.']);
  if(filas.length>1){
    const a=+filas[0].acciones, b=+filas[filas.length-1].acciones;
    if(a&&b) partes.push(['Dilución', `De ${filas[0].mes} a ${filas[filas.length-1].mes}, sus acciones emitidas variaron un ${P((b/a-1)*100)}%. ${b<=a?'Sin dilución.':'Con dilución.'}`]);
  }
  if(e.resumen_vivo) partes.push(['Selección', `El conjunto lleva ${P(e.resumen_vivo.difs.mineras)} puntos frente a GDX en ${e.resumen_vivo.meses} meses. Muestra insuficiente.`]);
  return {titulo:tk, url:'lab.html?id=forward_mineras', fuente:'Registro de mineras', partes};
}
function informeTicker(tk){
  const s=SENALES.filter(r=>r.ticker===tk), ops=((EXP.koncorde||{}).operaciones||[]).filter(o=>o.ticker===tk), k=EXP.koncorde||{};
  const partes=[['Señales registradas', `KONCORDE ha dado ${s.length} ${s.length===1?'señal':'señales'} de compra en ${tk}: ${s.slice(-6).map(r=>`${fechaES(r.fecha)} a ${N(r.precio,2)} $`).join(', ')}.`]];
  const c=ops.filter(o=>o.retorno!=null);
  if(c.length) partes.push(['Resultado', c.map(o=>`La del ${fechaES(o.fecha)} (${esc(o.estado)}): ${P(o.retorno)}%, con el S&P 500 en ${P(o.indice)}%`).join('. ')+'.']);
  if(k.resumen_vivo) partes.push(['Lectura', `El registro completo lleva ${P(k.resumen_vivo.difs.koncorde)}% frente al S&P 500 en ${N(k.resumen_vivo.operaciones,0)} señales.`]);
  return {titulo:tk, url:'lab.html?id=koncorde#operaciones', fuente:'Registro KONCORDE', partes};
}
function informeGlobal(){
  const g=DOC.global, fav=g.supervivientes.filter(x=>x.favor), lim=fav.filter(x=>!x.alerta), vol=lim.filter(x=>/^garch_/.test(x.id)), otr=lim.filter(x=>!/^garch_/.test(x.id)), con=g.supervivientes.filter(x=>!x.favor);
  const lista = a => { const m=new Map(); a.forEach(x=>{ if(!m.has(x.nombre)) m.set(x.nombre,[]); m.get(x.nombre).push(conUnidad(x.medida,x.valor)); });
    return [...m].map(([n,v])=>`<b>${esc(corto(n))}</b>: ${v.join(', ')}`).join('.<br>'); };
  return {titulo:'Resultados significativos', url:'resumen.html', fuente:'Resumen', partes:[
    ['Pruebas', `${N(g.pruebas,0)}, con corrección por comparaciones múltiples: ${fav.length} a favor y ${con.length} en contra.`],
    ['A favor', (vol.length?'En el S&P 500, el GARCH prevé la volatilidad mejor que la media exponencial. ':'')+(otr.length?'<br>'+lista(otr)+'.':'Ninguna otra sin sesgos conocidos.')],
    ['En contra', con.length?lista(con)+'.':'Ninguno.'],
    ['Lectura', 'Ninguna estrategia mejora de forma significativa la rentabilidad ajustada al riesgo de comprar y mantener.']]};
}
function informeComparar(a,b){
  const ca=a.f.comp, cb=b.f.comp, fila=(t,x,y,u,d)=>`<tr><td>${t}</td><td class="${x>y?'pos':''}">${N(x,d)}${u}</td><td class="${y>x?'pos':''}">${N(y,d)}${u}</td></tr>`;
  const mismo = Math.abs(ca.meses-cb.meses)<12;
  const g = ca.sh===cb.sh?null:(ca.sh>cb.sh?a:b), r = ca.dd===cb.dd?null:(ca.dd>cb.dd?a:b);
  return {titulo:`${limpia(a.f.nombre)} frente a ${limpia(b.f.nombre)}`, url:'rentabilidades.html', fuente:'Comparador', partes:[
    ['Cifras', tabla(['',esc(limpia(a.f.nombre)),esc(limpia(b.f.nombre))], fila('Rentabilidad anual',ca.cagr,cb.cagr,'%',1)+fila('Caída máxima',ca.dd,cb.dd,'%',1)+fila('Sharpe',ca.sh,cb.sh,'',2)+`<tr><td>Significación</td><td>${chipsVeredicto(a.f)}</td><td>${chipsVeredicto(b.f)}</td></tr>`)],
    ['Lectura', (g?`Mayor Sharpe: <b>${esc(limpia(g.f.nombre))}</b>`:'Mismo Sharpe')+(r&&g?(r===g?', con menor caída máxima.':`. La otra tuvo menor caída máxima.`):'.')+(mismo?'':' No cubren los mismos meses: la comparación es orientativa.')+' La diferencia entre ambas no se ha contrastado: cada una se mide frente a su propia referencia.']]};
}
function informeRanking(k,t){
  const b=EST.filter(x=>/S&P 500/.test(x.f.comp.rival)&&!x.f.alerta), v={cae:x=>x.f.comp.dd, sh:x=>x.f.comp.sh, rend:x=>x.f.comp.cagr}[k], u=k==='sh'?'':'%', d=k==='sh'?2:1, vistos=new Set();
  const top=b.sort((x,y)=>v(y)-v(x)).filter(x=>{ const c=v(x)+'|'+x.f.comp.cagr; if(vistos.has(c)) return false; vistos.add(c); return true; }).slice(0,6);
  return {titulo:t, url:'rentabilidades.html', fuente:'Comparador', partes:[
    ['Clasificación', tabla(['Estrategia',{cae:'Caída máx.',sh:'Sharpe',rend:'Rentab. anual'}[k],'Bolsa','Significación'], top.map(x=>`<tr><td class="nom"><button class="enlace" data-q="${esc(x.f.nombre)}">${esc(limpia(x.f.nombre))}</button></td><td>${N(v(x),d)}${u}</td><td class="est-obs">${N({cae:x.f.comp.dd_r,sh:x.f.comp.sh_r,rend:x.f.comp.cagr_r}[k],d)}${u}</td><td class="ver">${chipsVeredicto(x.f)}</td></tr>`).join(''))],
    ['Lectura', 'Una clasificación a posteriori sobrestima a las primeras; la última columna indica si la diferencia es significativa.']]};
}
const GLOSARIO = [
  [/sharpe/, 'Sharpe','Rentabilidad por encima del tipo sin riesgo, dividida por su volatilidad. La bolsa estadounidense ronda 0,6 en 20 años.'],
  [/\bfdr\b|benjamini|pruebas multiples/, 'FDR (pruebas múltiples)','Al hacer muchas pruebas, algunas resultan favorables por azar. El procedimiento de Benjamini-Hochberg limita al 10% la proporción esperada de falsos positivos entre los resultados aceptados. Aquí se aplica por lote y a todo el laboratorio a la vez.'],
  [/p valor|p-valor|valor p|significa/, 'p-valor','Probabilidad de ver un resultado al menos así de extremo si no hubiera ningún efecto.'],
  [/control negativo/, 'Control negativo','Estrategia con las fechas permutadas al azar. Si resultara significativa, el método de medida sería defectuoso.'],
  [/supervivencia/, 'Sesgo de supervivencia','Aparece al probar una estrategia solo con empresas que siguen hoy en el índice. Las que quebraron no están en la muestra y la rentabilidad queda inflada.'],
  [/bootstrap|bloque/, 'Bootstrap de bloques','Remuestreo de la serie en bloques de varios meses para estimar la incertidumbre del resultado sin romper su autocorrelación.'],
  [/garch/, 'GARCH','Modelo de volatilidad condicional: aprovecha que los días de mucho movimiento se agrupan. Prevé la amplitud, no la dirección.'],
  [/drawdown|caida maxima/, 'Caída máxima','Mayor pérdida acumulada desde un máximo hasta el mínimo posterior.'],
];

// ---------- Entender la pregunta ----------
const VACIAS = new Set('de la el los las un una y o que en a al del por para con sin es son fue como cual se lo le mi tu su hay este esta esto eso mas menos muy me dime cuentame sobre frente entre tal va van esta estan hizo dio da resultado resultados estrategia metodo laboratorio'.split(' '));
const tokens = q => norm(q).split(' ').filter(t=>t.length>1 && !VACIAS.has(t));
const ALIAS = [
  [/60 ?\/ ?40|sesenta cuarenta/, x=>/^C4/.test(x.f.nombre)],
  [/volatilidad objetivo|vol objetivo|\bv1\b/, x=>/^V1 ·/.test(x.f.nombre)],
  [/defensivos? (y|\+|con) oro|\bb3\b/, x=>/^B3/.test(x.f.nombre)],
  [/cartera permanente/, x=>/^R2/.test(x.f.nombre)],
  [/paridad de riesgo/, x=>/^C2/.test(x.f.nombre)],
  [/curva de tipos/, x=>/^R3/.test(x.f.nombre)],
  [/baja volatilidad/, x=>/^H5/.test(x.f.nombre)],
];
const EXP_ALIAS = [
  [/koncorde/, 'koncorde'],[/machine learning|\bml\b|inteligencia artificial/, 'ml_forward'],[/mineras?/, 'forward_mineras'],
  [/oro.{0,4}plata|plata.{0,4}oro/, 'par_oro_plata'],[/platino.{0,4}paladio/, 'par_platino_paladio'],[/vix|sentimiento|miedo|euforia/, 'sentimiento_vix'],
  [/intradia|1 hora/, 'figuras_intradia'],[/figuras?.*semanal|semanales/, 'figuras_semanal'],[/figuras?.*mensual|mensuales/, 'figuras_mensual'],[/figuras?|chartis|analisis tecnico/, 'figuras_tecnicas'],[/momentum/, 'momentum_tsm'],[/primas? de riesgo/, 'primas_riesgo'],
  [/pauta|techo/, 'pauta_techo'],[/sectores|sectorial/, 'pares_sectores'],[/implicita/, 'vol_implicita_sp500'],[/estacional|septiembre|agosto|navidad|enero/, 'hipotesis_clasicas'],[/en vivo|forward|carteras?/, 'forward_carteras']];
function estrategiasDe(q){
  const n=norm(q), out=[];
  ALIAS.forEach(([r,f])=>{ if(r.test(n)){ const x=EST.find(f); if(x&&!out.includes(x)) out.push(x); } });
  const exacta=EST.find(x=>norm(x.f.nombre)===n); if(exacta) return [exacta];
  (n.match(/\b[a-z]\d{1,2}\b/g)||[]).forEach(c=>{ const x=EST.find(y=>norm(y.f.nombre).split(' ')[0]===c); if(x&&!out.includes(x)) out.push(x); });
  if(out.length) return out;
  const tk=tokens(q); if(!tk.length) return [];
  const pun=EST.map(x=>{ const m=norm(x.f.nombre).split(' '); return [x, tk.filter(t=>m.some(w=>w===t||(t.length>4&&w.startsWith(t)))).length/tk.length]; }).sort((a,b)=>b[1]-a[1]);
  return pun.length && pun[0][1]>=0.6 ? [pun[0][0]] : [];
}
/** Señales de los estudios de eventos (figuras, hipótesis clásicas, VIX) por parecido de nombre. */
function senalDe(q){
  const tk=tokens(q); if(!tk.length) return null; let mejor=null, pm=0;
  for(const e of DOC.experimentos) for(const f of (e.figuras||[])) if(!f.comp){
    const m=norm(f.nombre).split(' '), p=tk.filter(t=>m.some(w=>w===t||(t.length>4&&w.slice(0,5)===t.slice(0,5)))).length/tk.length;
    if(p>pm+(mejor?0.001:0)){ pm=p; mejor={e,f}; } }
  return pm>=0.6?mejor:null;
}
/** Activo con previsión de volatilidad propia. */
function metalDe(n){ return /\bs ?& ?p|\bsp ?500|\bbolsa\b|\bindice\b/.test(n) && /volatil/.test(n) ? 'sp500' : ['oro','plata','platino','paladio','cobre'].find(m=>new RegExp('\\b'+m+'\\b').test(n)); }
function responderInforme(q){
  const n=norm(q), ests=estrategiasDe(q);
  const mayus=(q.match(/\b[A-Z]{1,5}(?:-[A-Z])?\b/g)||[]).filter(t=>!['VIX','ML','FDR','GARCH','SP','IA','KONCORDE','ETF','EEUU','Y','A','O','E','PER'].includes(t)&&!/^[A-Z]\d/.test(t));
  const universo=new Set([...MINERAS.map(r=>r.ticker),...Object.keys((EXP.forward_mineras||{}).descartadas||{})]);
  if(/noticia|titular|prensa/.test(n)){ const t=mayus.find(x=>universo.has(x)), i=t?informeMinera(t):{titulo:'Noticias',partes:[]};
    i.partes.unshift(['Noticias','El laboratorio no sigue noticias: solo precios, cuentas publicadas y sus propios registros.']); return i; }
  const val=valorDe(q,n), suelto=val && tokens(q).length<=tokens(SEM[val].nombre).length+1 && !/volatil|mover|mueve|garch|estrateg|cartera|media de|\bpar\b|comprar|subir|bajar|compar|frente a|funciona|invertir/.test(n) && !(/\boro\b/.test(n)&&/\bplata\b/.test(n));
  for(const t of [...mayus,val]) if(t && universo.has(t)){ const i=informeMinera(t); if(SEM&&SEM[t]){ i.titulo=`${SEM[t].nombre} (${t})`; i.partes.unshift(...partesValor(t)); } return i; }
  for(const t of mayus) if(SENALES.some(r=>r.ticker===t)){ const i=informeTicker(t); if(SEM&&SEM[t]){ i.titulo=`${SEM[t].nombre} (${t})`; i.partes.unshift(...partesValor(t)); } return i; }
  if(suelto){ const partes=partesValor(val), e=EXP['garch_'+metalDe(n)], p=e&&e.prevision&&e.prevision.puntos.find(x=>x.h===21);
    if(p) partes.push(['Volatilidad prevista', `${pct(p.vol)} anualizada en el próximo mes; la media de largo plazo es del ${pct(e.prevision.largo_plazo)}. ${enlace(e.id,'Previsión completa')}.`]);
    return {titulo:SEM[val].nombre, url:'visor.html?v='+val, fuente:'Gráficos', partes}; }
  if(/garch/.test(n)) return informeGeneral(EXP['garch_'+(metalDe(n+' volatilidad')||'sp500')]);
  if(/compar|frente a| vs |versus|mejor .* o /.test(' '+n+' ') && ests.length>1) return informeComparar(ests[0],ests[1]);
  if(/\b(canal|telegram|avis\w*)\b/.test(n)) return {titulo:'Canal de Telegram', url:'metodologia.html#mirar', fuente:'Metodología', partes:[['','Un mensaje los sábados con las variaciones inusuales de la semana, seis como máximo. Sin variaciones, no hay mensaje.']]};
  if(/(comprar|compra|rebot\w*|recuper\w*).*(caid|cae|baj|desplom)/.test(n)){ const e=EXP.hipotesis_clasicas, f=e&&(e.figuras||[]).find(x=>/^H2/.test(x.nombre)); if(f) return informeSenales(e,f.tipo); }
  if(RADAR && /\b(que|donde|cuales?) (miro|mirar|hay que mirar|destaca)|esta semana|de la semana/.test(n)) return informeRadar();
  if(/este mes|(que|cuales) carteras?|carteras? (del mes|hay|en vivo|registrad)|van las carteras|posicion(es)? actual/.test(n)) return informeCarteras();
  if(/(cuanto|como de).*(mover|mueve|oscil|agitad|nervios)/.test(n)) return informeGeneral(EXP['garch_'+(metalDe(n+' volatilidad')||'sp500')]);
  if(/volatilidad/.test(n) && !/objetivo|implicita|baja/.test(n)){ const m=metalDe(n); return informeGeneral(EXP['garch_'+(m||'sp500')]); }
  if(/subira|bajara|va a subir|va a bajar|predi|pronost|cuanto valdra|precio objetivo|comprar(ia)? ahora|deberia comprar/.test(n)) return {titulo:'Predicción de precios', partes:[['', 'Ninguna de las señales de dirección probadas aporta una ventaja significativa. La volatilidad sí se puede prever en parte.'],['Consultas relacionadas', enlace('panel_metales','Volatilidad de los metales')+' y '+`<a href="resumen.html">resultados significativos</a>.`]]};
  const ali=EXP_ALIAS.find(([x,id])=>x.test(n)&&EXP[id]);
  if(ali && ali[1]==='forward_carteras' && !ests.length) return informeCarteras();
  if(/estacional|septiembre|agosto|navidad|\benero\b/.test(n) && tokens(q).length<=2 && EXP.hipotesis_clasicas) return informeSenales(EXP.hipotesis_clasicas,'estacionalidad');
  if(ali && (tokens(q).length<=1 || (!ests.length && /invertir|merece|vale la pena|recomiend|funciona|sirve|fiar|como va/.test(n)))) return informeGeneral(EXP[ali[1]]);
  if(ests.length && /invertir|merece|vale la pena|recomiend/.test(n)) return informeEstrategia(ests[0]);
  if(/sobrevive|en pie|demostrad|resultados? significativ|que funciona|funciona algo|algo funciona|mejores? (metodos?|ideas?)|conclusion|merece la pena|resumen/.test(n)) return informeGlobal();
  if(/(cae|caen|caida|riesgo|protege|segur).*(menos|menor|mas)?/.test(n) && /(que|cual|cuales|ranking|estrategia|menor caida|caen? menos)/.test(n) && !ests.length) return informeRanking('cae','Menor caída máxima');
  if(/sharpe/.test(n) && /(mejor|mayor|ranking|cual)/.test(n)) return informeRanking('sh','Mayor Sharpe');
  if(/(mas|mayor|mejor).*(rentab|rend|rind|gana)|(rentab|rend|rind|gana)\w* (mas|mejor)/.test(n) && !ests.length) return informeRanking('rend','Mayor rentabilidad');
  const g=GLOSARIO.find(([r])=>r.test(n)); if(g && (/que es|significa|explica|defin/.test(n)||tokens(q).length<=2) && !ests.length) return {titulo:g[1], url:'metodologia.html', fuente:'Metodología', partes:[['',g[2]]]};
  if(ests.length) return informeEstrategia(ests[0]);
  const sen=senalDe(q); if(sen) return informeSenales(sen.e,sen.f.tipo);
  if(ali) return informeGeneral(EXP[ali[1]]);
  const m=metalDe(n); if(m && EXP['garch_'+m]) return informeGeneral(EXP['garch_'+m]);
  const tk=tokens(q), todo=tk.join('').length, hits=FRAGS.map(f=>[f,tk.reduce((s,t)=>s+(f.n.includes(t)?t.length:0),0)]).filter(x=>x[1]>=0.7*todo).sort((x,y)=>y[1]-x[1]).slice(0,3);
  if(hits.length && tk.length) return {titulo:'Resultados relacionados', partes:hits.map(([f])=>[f.e.etiqueta, esc(f.t)+' '+enlace(f.e.id,'Abrir')])};
  return null;
}

// ---------- Conversación ----------
function burbuja(cls,html,quieta){ const d=document.createElement('div'); d.className='msg '+cls; d.innerHTML=html; $('hist').appendChild(d); castellano(d); acomoda(d); if(!quieta) d.scrollIntoView({behavior:'smooth',block:'start'}); return d; }
const pintaInforme = i => `<h3>${i.url?`<a href="${i.url}">${esc(i.titulo)}</a>`:esc(i.titulo)}</h3>`+i.partes.map(([t,h])=>`<div class="parte">${t?`<div class="pt">${t}</div>`:''}<div>${h}</div></div>`).join('');
const SALUDO=/^\s*(hola|buenas|buenos dias|buenas tardes|buenas noches|hey|que tal|hola que tal|gracias|ok|vale)[\s!.,?]*$/;
let ocupado=false;
async function responder(q){
  if(ocupado) return; burbuja('tu',esc(q));
  if(!DOC){ burbuja('lab','Los datos se están cargando.'); return; }
  if(SALUDO.test(norm(q))){ burbuja('lab', /gracias|ok|vale/.test(norm(q))?'De nada.':'Hola. Escriba el nombre de una materia prima, una empresa o una estrategia.'); return; }
  const inf=responderInforme(q);
  if(!inf){ burbuja('lab','Sin datos sobre esa consulta. Admite materias primas (cobre, gas), mineras (BTG, HMY), empresas grandes y estrategias (60/40).'); return; }
  const d=burbuja('lab informe',pintaInforme(inf));
  if(MOTOR) await comentar(q,inf,d);
}

// ---------- Modelo de lenguaje en el navegador (opcional) ----------
let MOTOR=null, CARGANDO=false;
const SISTEMA='Eres el analista de un laboratorio cuantitativo escéptico. Recibes un INFORME ya calculado y una PREGUNTA. Responde en español, en 2 a 4 frases, tuteando: contesta a la pregunta y di qué haría un inversor prudente con esa evidencia. Usa solo cifras que estén en el informe. No predigas precios, no recomiendes comprar ni vender y no repitas el informe entero.';
const estado=t=>{ $('cerebro-estado').textContent=t; };
async function crearMotor(){
  const w=await import(WEBLLM), g=await navigator.gpu.requestAdapter();
  if(!g) throw new Error('el navegador no da acceso a la tarjeta gráfica');
  return w.CreateMLCEngine(g.features.has('shader-f16')?MODELO:MODELO_32,{appConfig:{...w.prebuiltAppConfig,cacheBackend:'indexeddb'}, initProgressCallback:p=>{ const m=/(\d+)%/.exec((p&&p.text)||''); estado(m?`Descargando el modelo: ${m[1]}%`:'Preparando el modelo…'); }});
}
async function activar(){
  if(MOTOR||CARGANDO) return; const b=$('cerebro-btn');
  if(!navigator.gpu){ estado('Este navegador no tiene WebGPU. Las respuestas funcionan igual; el comentario necesita Chrome o Edge actualizados.'); return; }
  CARGANDO=true; b.disabled=true; estado('Preparando…');
  try{ MOTOR=await crearMotor(); b.hidden=true; estado('Comentario activado.'); try{ localStorage.setItem('nc_analista_activo','1'); }catch(_){} }
  catch(e){ b.disabled=false; const m=String(e&&e.message||e); estado('No se ha podido activar: '+(/failed to fetch|quota/i.test(m)?'el navegador no tiene sitio para guardar el modelo. Pasa en las ventanas privadas.':m.slice(0,80)+'.')+' Las respuestas funcionan igual.'); }
  CARGANDO=false;
}
const cifras=t=>(t.match(/\d+(?:[.,]\d+)*/g)||[]).map(x=>x.replace(/\./g,'').replace(',','.')).map(Number);
/** Marca los números que no están en el informe: el modelo puede inventarlos. */
function cotejar(texto,contexto){
  const hay=new Set(cifras(contexto));
  return esc(texto).replace(/\d+(?:[.,]\d+)*/g,m=>{ const v=cifras(m)[0]; return v<=12&&Number.isInteger(v)||hay.has(v)||[...hay].some(h=>Math.abs(h-v)<0.051&&v%1!==0||Math.round(h)===v)?m:`<mark title="Esta cifra no está en el informe">${m}</mark>`; }).replace(/\n+/g,'<br>');
}
async function comentar(q,inf,d){
  ocupado=true;
  const ctx=inf.titulo+'. '+inf.partes.map(([t,h])=>(t?t+': ':'')+plano(h)).join(' ');
  const c=document.createElement('div'); c.className='comentario'; c.innerHTML='<div class="pt">Comentario del modelo</div><div>pensando…</div>'; d.appendChild(c); const out=c.lastElementChild;
  const genera=async()=>{ let t=''; const s=await MOTOR.chat.completions.create({messages:[{role:'system',content:SISTEMA},{role:'user',content:`INFORME:\n${ctx.slice(0,2600)}\n\nPREGUNTA: ${q}`}],temperature:0.2,max_tokens:220,stream:true});
    for await(const x of s){ t+=(x.choices[0]&&x.choices[0].delta.content)||''; out.textContent=t; } return t; };
  try{
    let t; try{ t=await genera(); }
    catch(e){ estado('El motor se ha detenido; reiniciando…'); MOTOR=await crearMotor(); estado('Comentario activado.'); t=await genera(); }
    out.innerHTML=cotejar(t.trim(),ctx)+(/<mark/.test(cotejar(t,ctx))?'<div class="sub">Lo subrayado no consta en el informe: no te fíes de esa cifra.</div>':'');
  }catch(e){ out.textContent='El modelo no ha podido responder; el informe de arriba es completo.'; MOTOR=null; const b=$('cerebro-btn'); b.hidden=false; b.disabled=false; estado('Comentario desactivado: el motor gráfico falló.'); }
  ocupado=false;
}

document.addEventListener('DOMContentLoaded', ()=>{
  if(!$('hist')) return;
  $('chips').innerHTML = ['Movimientos de la semana','Cobre','Resultados significativos','Menor caída máxima'].map(t=>`<button type="button" data-q="${t}">${t}</button>`).join('');
  $('form').addEventListener('submit',e=>{ e.preventDefault(); const q=$('preg').value.trim(); if(q){ $('preg').value=''; responder(q); } });
  document.addEventListener('click',e=>{ const b=e.target.closest('[data-q]'); if(b) responder(b.dataset.q); });
  $('cerebro-btn').addEventListener('click',activar);
  cargar().then(()=>{ const q=new URLSearchParams(location.search).get('q'); if(q) responder(q);
    try{ if(localStorage.getItem('nc_analista_activo')==='1'&&navigator.gpu) activar(); }catch(_){} })
    .catch(()=>burbuja('lab','No se han podido cargar los datos. Recarga la página dentro de unos minutos.'));
});
window.ANALISTA={responderInforme, pintaInforme, plano, cotejar, listo:()=>!!DOC};
})();
