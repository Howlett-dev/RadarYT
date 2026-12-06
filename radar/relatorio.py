"""Gera o painel HTML (um arquivo só, abre no navegador)."""
import json
from datetime import datetime, timezone, timedelta

from .analise import Analise


def gerar(db, cfg, caminho):
    a = Analise(db, cfg)
    nicho = a.videos_nicho()
    conc = a.videos_grupo("concorrente", cfg.get("dias_concorrentes", 90))
    dados = {
        "gerado": datetime.now(timezone(timedelta(hours=-3))).strftime("%d/%m/%Y %H:%M"),
        "cota": db.cota_hoje(),
        "outlier_min": a.outlier_min,
        "meu": a.videos_grupo("meu"),
        "concorrentes": conc,
        "canais": a.canais(),
        "nicho": nicho,
        "nicho_ocultos": dict(a.nicho_ocultos),
        "palavras": a.palavras(),
        "padroes_nicho": a.padroes(list({l["id"]: l for l in nicho + conc}.values())),
    }
    js = json.dumps(dados, ensure_ascii=False).replace("</", "<\\/")
    with open(caminho, "w", encoding="utf-8") as f:
        f.write(MODELO.replace("/*DADOS*/null", js))
    from . import resumo
    resumo.gerar(db, cfg, caminho.parent, dados)  # resumo.md + dados.json ao lado do painel
    return dados


MODELO = r"""<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow">
<title>Radar YT</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Bebas+Neue&family=Inter:wght@400;600;700&display=swap" rel="stylesheet">
<style>
:root{--bg:#0b1f22;--painel:#102b2f;--linha:#1b3d42;--txt:#e7efee;--fraco:#8fa9a7;--ouro:#d9a441;--quente:#ff7a45;--verde:#4fc39a;--frio:#5b7c80}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--txt);font:14px/1.45 Inter,system-ui,sans-serif}
header{padding:20px 24px 0;display:flex;flex-wrap:wrap;align-items:flex-end;gap:16px;justify-content:space-between}
h1{font:400 40px/1 'Bebas Neue',Impact,sans-serif;letter-spacing:1px;margin:0;color:var(--ouro)}
.sub{color:var(--fraco);font-size:13px}
nav{display:flex;gap:4px;padding:16px 24px 0;flex-wrap:wrap;border-bottom:1px solid var(--linha)}
nav button{background:none;border:0;color:var(--fraco);font:600 14px Inter,sans-serif;padding:10px 14px;cursor:pointer;border-bottom:2px solid transparent}
nav button.on{color:var(--txt);border-color:var(--ouro)}
main{padding:20px 24px 60px}
.ctl{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:14px;align-items:center}
.ctl input,.ctl select{background:var(--painel);border:1px solid var(--linha);color:var(--txt);padding:7px 10px;border-radius:6px;font:inherit}
.ctl label{color:var(--fraco);display:flex;gap:6px;align-items:center}
.dica{color:var(--fraco);font-size:13px;margin:0 0 14px;max-width:900px}
.tab{width:100%;border-collapse:collapse;background:var(--painel);border-radius:8px;overflow:hidden}
.wrap{overflow-x:auto}
th{font-weight:600;color:var(--fraco);text-align:left;padding:9px 10px;border-bottom:1px solid var(--linha);cursor:pointer;white-space:nowrap;user-select:none}
th.num,td.num{text-align:right}
td{padding:8px 10px;border-bottom:1px solid var(--linha);vertical-align:middle}
tr:hover td{background:#143338}
img.th{width:120px;aspect-ratio:16/9;object-fit:cover;border-radius:4px;display:block}
a{color:var(--txt);text-decoration:none}a:hover{color:var(--ouro)}
.tit{font-weight:600;max-width:420px}
.orig{color:var(--fraco);font-size:12px;max-width:420px;margin-top:2px}.trad{display:inline-block;background:#2a2f4a;color:#a9b4ff;border-radius:4px;padding:0 5px;font-size:10px;font-weight:700;text-transform:uppercase;margin-right:4px}.canal{color:var(--fraco);font-size:12px}
.nota{display:inline-block;min-width:52px;text-align:center;padding:3px 8px;border-radius:999px;font-weight:700;font-variant-numeric:tabular-nums}
.n0{background:#1b3d42;color:var(--frio)}.n1{background:#1b3d42;color:var(--txt)}.n2{background:#4a3a14;color:var(--ouro)}.n3{background:#5a2a14;color:var(--quente)}
.tag{display:inline-block;background:#1b3d42;color:var(--fraco);border-radius:4px;padding:1px 6px;margin:1px;font-size:11px}
.fmt{display:inline-block;font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:.5px;padding:2px 7px;border-radius:4px}
.f-longo{background:#17424a;color:#8fd3dc}.f-short{background:#4a1f3a;color:#ff8fc8}.f-live{background:#4a1a1a;color:#ff6b6b}
.seg{display:inline-flex;background:var(--painel);border:1px solid var(--linha);border-radius:8px;overflow:hidden}
.seg button{background:none;border:0;color:var(--fraco);font:600 13px Inter,sans-serif;padding:7px 12px;cursor:pointer}
.seg button.on{background:var(--ouro);color:#1a1408}
.seg button small{opacity:.75;font-weight:400;margin-left:4px}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:12px;margin-bottom:20px}
.card{background:var(--painel);border-radius:8px;padding:14px}.card b{display:block;font:400 30px 'Bebas Neue',sans-serif;color:var(--ouro)}
.vazio{padding:30px;text-align:center;color:var(--fraco);background:var(--painel);border-radius:8px}
.op-boa{color:var(--verde);font-weight:700}.op-média{color:var(--ouro)}.op-difícil{color:var(--quente)}.op-pouca{color:var(--frio)}
.duas{display:grid;grid-template-columns:repeat(auto-fit,minmax(340px,1fr));gap:20px}
h2{font:400 24px 'Bebas Neue',sans-serif;letter-spacing:.5px;margin:0 0 8px;color:var(--txt)}
@media (max-width:640px){header,nav,main{padding-left:16px;padding-right:16px}img.th{width:84px}.tit{max-width:220px}}
</style></head><body>
<header><div><h1>Radar YT</h1><div class="sub" id="sub"></div></div></header>
<nav id="nav"></nav><main id="main"></main>
<script>
const D=/*DADOS*/null;
const fmtN=n=>n==null?'—':n>=1e6?(n/1e6).toFixed(1).replace('.',',')+'M':n>=1e4?Math.round(n/1e3)+'k':n>=1e3?(n/1e3).toFixed(1).replace('.',',')+'k':String(Math.round(n));
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const dur=s=>{s=s||0;const h=Math.floor(s/3600),m=Math.floor(s%3600/60),x=s%60;return(h?h+':'+String(m).padStart(2,'0'):m)+':'+String(x).padStart(2,'0')};
const IDI={ko:'coreano',ja:'japonês','zh-CN':'chinês','zh-TW':'chinês',th:'tailandês',ru:'russo',vi:'vietnamita'};
const FMT={longo:'Longo',short:'Short',live:'Live'};
const badge=l=>`<span class="fmt f-${l.formato}">${FMT[l.formato]}</span>`;
const nota=(n,l)=>{if(l&&l.estado==='upcoming')return'<span class="nota n0">agendada</span>';if(l&&l.estado==='live')return'<span class="nota n3">ao vivo</span>';
  if(n==null)return'<span class="nota n0" title="Vídeo com menos de 48h ou canal com poucos vídeos">novo</span>';
  const c=n>=5?'n3':n>=D.outlier_min?'n2':n>=1?'n1':'n0';return`<span class="nota ${c}">${n.toFixed(1).replace('.',',')}x</span>`};
document.getElementById('sub').textContent=`Atualizado em ${D.gerado} · cota usada hoje: ${D.cota.toLocaleString('pt-BR')} de 10.000`;

const ABAS=[
 ['meu','Meu canal'],['concorrentes','Concorrentes'],['canais','Canais'],['nicho','Outliers do nicho'],['palavras','Palavras-chave'],['padroes','O que estoura']
];
let aba=(()=>{try{return localStorage.getItem('radar-aba')||'meu'}catch(e){return'meu'}})();
const nav=document.getElementById('nav'),main=document.getElementById('main');
function desenharNav(){nav.innerHTML=ABAS.map(([k,t])=>`<button class="${k===aba?'on':''}" data-k="${k}">${t}</button>`).join('');
 nav.querySelectorAll('button').forEach(b=>b.onclick=()=>{aba=b.dataset.k;try{localStorage.setItem('radar-aba',aba)}catch(e){};desenhar()})}

// Tabela genérica com ordenação
function tabela(el,cols,linhas,ordem){
 let [chave,desc]=ordem;
 function pintar(){
  const ls=[...linhas].sort((a,b)=>{const x=a[chave],y=b[chave];if(x==null&&y==null)return 0;if(x==null)return 1;if(y==null)return -1;return(x<y?-1:x>y?1:0)*(desc?-1:1)});
  el.innerHTML=ls.length?`<div class="wrap"><table class="tab"><thead><tr>${cols.map(c=>`<th class="${c.num?'num':''}" data-k="${c.k||''}">${c.t}${c.k===chave?(desc?' ▾':' ▴'):''}</th>`).join('')}</tr></thead><tbody>${
   ls.map(l=>`<tr>${cols.map(c=>`<td class="${c.num?'num':''}">${c.f(l)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`:'<div class="vazio">Nada aqui ainda.</div>';
  el.querySelectorAll('th[data-k]').forEach(th=>{if(!th.dataset.k)return;th.onclick=()=>{if(chave===th.dataset.k)desc=!desc;else{chave=th.dataset.k;desc=true}pintar()}})
 }
 pintar();
}
const colVideo=[
 {t:'',f:l=>`<a href="https://youtu.be/${l.id}" target="_blank"><img class="th" loading="lazy" src="${esc(l.thumb)}" alt=""></a>`},
 {t:'Vídeo',k:'titulo',f:l=>`<a class="tit" href="https://youtu.be/${l.id}" target="_blank">${esc(l.titulo_pt||l.titulo)}</a>${l.titulo_pt?`<div class="orig"><span class="trad">traduzido do ${IDI[l.idioma]||l.idioma}</span> ${esc(l.titulo)}</div>`:''}<div class="canal">${esc(l.canal)} · ${fmtN(l.inscritos)} inscritos</div>`},
 {t:'Nota',k:'nota',num:1,f:l=>nota(l.nota,l)},
 {t:'Views',k:'views',num:1,f:l=>fmtN(l.views)},
 {t:'Views/h',k:'vel',num:1,f:l=>`<span title="${l.vel_fonte==='recente'?'Entre as duas últimas coletas':'Média desde a publicação'}">${fmtN(l.vel)}${l.vel_fonte==='recente'?' ⚡':''}</span>`},
 {t:'Engaj.',k:'engaj',num:1,f:l=>l.engaj.toFixed(1).replace('.',',')+'%'},
 {t:'Formato',k:'formato',f:l=>`${badge(l)}<div class="canal">${dur(l.duracao)}</div>`},
 {t:'Publicado',k:'publicado',f:l=>`${l.publicado.split('-').reverse().join('/')}<div class="canal">${String(l.idade_d).replace('.',',')} dias</div>`},
];
let fmtSel=(()=>{try{return localStorage.getItem('radar-fmt')||''}catch(e){return''}})();
function filtros(el,linhas,cb,extra=''){
 const cont=k=>linhas.filter(l=>!k||l.formato===k).length;
 const opts=[['','Todos'],['longo','Longos'],['short','Shorts'],['live','Lives']].filter(([k])=>!k||cont(k));
 if(!opts.some(([k])=>k===fmtSel))fmtSel='';
 el.innerHTML=`<div class="ctl"><div class="seg" id="f">${opts.map(([k,t])=>`<button data-k="${k}" class="${k===fmtSel?'on':''}">${t}<small>${cont(k)}</small></button>`).join('')}</div><input type="search" placeholder="Filtrar por título ou canal" id="q"><label><input type="checkbox" id="o"> só outliers (≥ ${String(D.outlier_min).replace('.',',')}x)</label>${extra}</div><div id="t"></div>`;
 const q=el.querySelector('#q'),o=el.querySelector('#o');
 const ap=()=>{const s=q.value.toLowerCase();cb(el.querySelector('#t'),linhas.filter(l=>(!fmtSel||l.formato===fmtSel)&&(!o.checked||(l.nota||0)>=D.outlier_min)&&(!s||(l.titulo+' '+(l.titulo_pt||'')+' '+l.canal+' '+(l.termos||'')).toLowerCase().includes(s))))};
 el.querySelectorAll('#f button').forEach(b=>b.onclick=()=>{fmtSel=b.dataset.k;try{localStorage.setItem('radar-fmt',fmtSel)}catch(e){};
  el.querySelectorAll('#f button').forEach(x=>x.classList.toggle('on',x===b));ap()});
 q.oninput=o.onchange=ap;ap();
}
function resumoMeu(){
 const v=D.meu;if(!v.length)return'';
 const c=D.canais.find(c=>c.grupo==='meu')||{};
 const card=(f,med,n30)=>{const vs=v.filter(x=>x.formato===f);if(!vs.length)return'';
  const best=vs.filter(x=>x.nota!=null).sort((a,b)=>b.nota-a.nota)[0];
  return`<div class="card"><span class="fmt f-${f}">${FMT[f]}s</span><b>${fmtN(med)}</b>views típicas · ${vs.length} vídeos · ${n30} em 30d${best?`<div class="canal" style="margin-top:6px">Melhor: ${nota(best.nota)} ${esc(best.titulo).slice(0,50)}</div>`:''}</div>`};
 return`<div class="cards"><div class="card"><b>${fmtN(c.inscritos)}</b>inscritos</div>${card('longo',c.mediana_longo,c.longos_30d)}${card('short',c.mediana_short,c.shorts_30d)}${card('live',c.mediana_live,c.lives_30d)}</div>`;
}
function desenhar(){
 desenharNav();
 if(aba==='meu'){main.innerHTML=`<p class="dica">Nota = views do vídeo ÷ views típicas (mediana) do canal no mesmo formato. 2x = o dobro do normal. ⚡ = velocidade medida entre as duas últimas coletas.</p>${resumoMeu()}<div id="x"></div>`;
  filtros(main.querySelector('#x'),D.meu,(el,ls)=>tabela(el,colVideo,ls,['publicado',true]))}
 if(aba==='concorrentes'){main.innerHTML=`<p class="dica">Vídeos dos concorrentes nos últimos 90 dias. Ordene por nota para ver o que funcionou acima do normal para cada canal.</p><div id="x"></div>`;
  filtros(main.querySelector('#x'),D.concorrentes,(el,ls)=>tabela(el,colVideo,ls,['nota',true]))}
 if(aba==='nicho'){main.innerHTML=`<p class="dica">Vídeos achados nas buscas do nicho, comparados com a média do próprio canal. Nota alta em canal pequeno = tema que o público quer, não fama do canal.${Object.keys(D.nicho_ocultos||{}).length?` <br>Ocultos: ${Object.entries(D.nicho_ocultos).map(([k,n])=>n+' '+k).join(' · ')} (ajuste em nicho_excluir / nicho_min_* no config.json).`:''}</p><div id="x"></div>`;
  const cols=[...colVideo];cols.splice(2,0,{t:'Busca',k:'termos',f:l=>`<span class="canal">${esc(l.termos)}</span>`});
  filtros(main.querySelector('#x'),D.nicho,(el,ls)=>tabela(el,cols,ls,['nota',true]))}
 if(aba==='canais'){main.innerHTML=`<p class="dica">Ritmo e tamanho dos canais acompanhados. Mediana = views que um vídeo típico do canal faz.</p><div id="t"></div>`;
  tabela(main.querySelector('#t'),[
   {t:'',f:c=>c.thumb?`<img src="${esc(c.thumb)}" style="width:40px;height:40px;border-radius:50%" alt="">`:''},
   {t:'Canal',k:'titulo',f:c=>`<a class="tit" target="_blank" href="https://youtube.com/channel/${c.id}">${esc(c.titulo)}</a><div class="canal">${esc(c.handle||'')}${c.grupo==='meu'?' · você':''}</div>`},
   {t:'Inscritos',k:'inscritos',num:1,f:c=>fmtN(c.inscritos)},
   {t:'Mediana longo',k:'mediana_longo',num:1,f:c=>fmtN(c.mediana_longo)},
   {t:'Mediana Short',k:'mediana_short',num:1,f:c=>fmtN(c.mediana_short)},
   {t:'Longos 30d',k:'longos_30d',num:1,f:c=>c.longos_30d},
   {t:'Shorts 30d',k:'shorts_30d',num:1,f:c=>c.shorts_30d},
   {t:'Mediana live',k:'mediana_live',num:1,f:c=>fmtN(c.mediana_live)},
   {t:'Lives 30d',k:'lives_30d',num:1,f:c=>c.lives_30d},
   {t:'Posta mais',f:c=>c.dias_semana.map(d=>d[0]).join(', ')+' · '+c.horas.map(h=>h[0]).join(', ')},
   {t:'Último vídeo',k:'ultimo',f:c=>c.ultimo?c.ultimo.split('-').reverse().join('/'):'—'},
  ],D.canais,['inscritos',true])}
 if(aba==='palavras'){
  const sem=[...new Set(D.palavras.map(p=>p.semente))];
  main.innerHTML=`<p class="dica">Sugestões do autocomplete do YouTube (o que as pessoas realmente digitam). Pontos = quantas vezes e quão no topo a sugestão apareceu. As analisadas mostram demanda (views típicas do top 20) x concorrência (inscritos típicos de quem ranqueia). “Fortes pequenos” = vídeos com mais views que o canal tem de inscritos — sinal de brecha.</p>
  <div class="ctl"><select id="s">${sem.map(s=>`<option>${esc(s)}</option>`).join('')}</select><label><input type="checkbox" id="a"> só analisadas</label></div><div id="t"></div>`;
  const s=main.querySelector('#s'),ca=main.querySelector('#a');
  const ap=()=>tabela(main.querySelector('#t'),[
   {t:'Busca',k:'sugestao',f:p=>`<a target="_blank" href="https://www.youtube.com/results?search_query=${encodeURIComponent(p.sugestao)}">${esc(p.sugestao)}</a>`},
   {t:'Pontos',k:'pontos',num:1,f:p=>Math.round(p.pontos)},
   {t:'Views típicas',k:'views_mediana',num:1,f:p=>fmtN(p.views_mediana)},
   {t:'Inscritos típicos',k:'inscritos_mediana',num:1,f:p=>fmtN(p.inscritos_mediana)},
   {t:'Fortes pequenos',k:'fortes_pequenos',num:1,f:p=>p.fortes_pequenos==null?'—':p.fortes_pequenos+'/20'},
   {t:'Recentes (90d)',k:'recentes',num:1,f:p=>p.recentes==null?'—':p.recentes+'/20'},
   {t:'Oportunidade',k:'oportunidade',f:p=>p.oportunidade?`<span class="op-${p.oportunidade.split(' ')[0]}">${p.oportunidade}</span>`:'<span class="canal">não analisada</span>'},
  ],D.palavras.filter(p=>p.semente===s.value&&(!ca.checked||p.oportunidade)),['pontos',true]);
  s.onchange=ca.onchange=ap;if(sem.length)ap();else main.querySelector('#t').innerHTML='<div class="vazio">Rode: radar palavras "ragnarok latam"</div>'}
 if(aba==='padroes'){const P=D.padroes_nicho;
  const t=(arr)=>arr.length?`<div class="wrap"><table class="tab"><thead><tr><th>Termo</th><th class="num">Nos outliers</th><th class="num">No total</th><th class="num">Taxa de estouro</th></tr></thead><tbody>${arr.map(r=>`<tr><td>${esc(r.termo)}</td><td class="num">${r.outliers}</td><td class="num">${r.total}</td><td class="num">${r.taxa}%</td></tr>`).join('')}</tbody></table></div>`:'<div class="vazio">Poucos outliers ainda para achar padrões.</div>';
  main.innerHTML=`<p class="dica">Entre ${P.n_total} vídeos do nicho e dos concorrentes (sem os canais estrangeiros), ${P.n_outliers} fizeram ${String(D.outlier_min).replace('.',',')}x ou mais que o normal do canal. Estas são as palavras e tags que mais se repetem neles. Taxa de estouro = dos vídeos que usam o termo, quantos % viraram outlier.</p>
  <div class="duas"><div><h2>Palavras no título</h2>${t(P.titulo)}</div><div><h2>Tags</h2>${t(P.tags)}</div></div>`}
}
desenhar();
</script></body></html>"""
