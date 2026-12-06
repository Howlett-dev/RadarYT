"""Resumo em Markdown e dados em JSON, publicados junto com o painel para outras conversas com IA lerem pelo link."""
import json
import re
from datetime import datetime, timezone, timedelta
from statistics import median

from .analise import Analise, _norm

# Temas de título (regex sobre o título sem acento, minúsculo).
TEMAS = {
    "classe / tier list / build": r"classe|tier|build",
    "F2P / sem gastar": r"f2p|sem gastar|free to play",
    "zeny / farm / lucro": r"zeny|farm|lucro|\bkk\b|milh",
    "evento / update / booster": r"evento|update|atualiza|booster|patch|novidade",
    "episódio / conteúdo novo": r"episodio|\bep\.? ?\d",
    "gacha / sorte / drop": r"gacha|sorte|drop|roleta|caixa|\bbau|abri",
    "guia / iniciante": r"guia|iniciante|comecar|como ",
    "polêmica / opinião": r"parei|sai do|pior|verdade|vale a pena|morreu|crise",
    "dica / hack": r"dica|hack|sabia|truque",
}


def _n(x):
    return "—" if x is None else (f"{x:.1f}x".replace(".", ",") if isinstance(x, float) else str(x))


def _views(v):
    if v is None:
        return "—"
    return f"{v / 1e6:.1f}M" if v >= 1e6 else f"{v / 1e3:.1f}k" if v >= 1e3 else str(int(v))


def temas(linhas):
    base = [l for l in linhas if l["nota"] and l["formato"] != "live"]
    out = []
    for nome, rx in TEMAS.items():
        ls = [l for l in base if re.search(rx, _norm(l["titulo"]) + " ")]
        if len(ls) >= 3:
            out.append({"tema": nome, "videos": len(ls), "nota_mediana": round(median(l["nota"] for l in ls), 2),
                        "pct_outlier": round(100 * sum(l["nota"] >= 2 for l in ls) / len(ls))})
    geral = {"videos": len(base), "nota_mediana": round(median(l["nota"] for l in base), 2) if base else None,
             "pct_outlier": round(100 * sum(l["nota"] >= 2 for l in base) / len(base)) if base else None}
    return sorted(out, key=lambda t: -t["nota_mediana"]), geral


def _linha(l, canal=True):
    tit = l.get("titulo_pt") or l["titulo"]
    extra = f" (traduzido do {l['idioma']})" if l.get("titulo_pt") else ""
    c = f" — {l['canal']} ({_views(l['inscritos'])} insc.)" if canal else ""
    return (f"| {_n(l['nota'])} | {l['formato']} | {_views(l['views'])} | {_views(l['vel'])}/h | "
            f"{l['publicado']} | {tit.replace('|', '/')}{extra}{c} | https://youtu.be/{l['id']} |")


CAB = "| Nota | Formato | Views | Velocidade | Publicado | Título | Link |\n|---|---|---|---|---|---|---|"


def gerar(db, cfg, pasta, dados):
    a = Analise(db, cfg)
    agora = datetime.now(timezone(timedelta(hours=-3)))
    meu, conc, nicho = dados["meu"], dados["concorrentes"], dados["nicho"]
    br = [l for l in conc if not l["estrangeiro"]]
    estr = [l for l in conc if l["estrangeiro"]]
    trinta = (agora - timedelta(days=30)).strftime("%Y-%m-%d")
    eu = next((c for c in dados["canais"] if c["grupo"] == "meu"), None)
    tm, geral = temas(br + nicho)

    md = [f"# Radar YT — resumo para IA",
          f"Atualizado em {agora:%d/%m/%Y %H:%M} (Brasília). Fonte: YouTube Data API, coletado automaticamente 2x por dia.",
          "",
          "**Como ler:** *Nota* = views do vídeo ÷ views típicas (mediana) do PRÓPRIO canal no mesmo formato "
          "(longo, Short ou live). 2x = o dobro do normal daquele canal; 'novo' = menos de 48h. "
          "*Velocidade* = views por hora (entre as duas últimas coletas, ou média desde a publicação).",
          ""]
    if eu:
        md += [f"## Meu canal: {eu['titulo']} ({eu['handle']})",
               f"- Inscritos: {eu['inscritos']} · views totais: {_views(eu['views_total'])} · vídeos: {eu['videos_total']}",
               f"- Views típicas — longo: {_views(eu['mediana_longo'])} · Short: {_views(eu['mediana_short'])} · live: {_views(eu['mediana_live'])}",
               f"- Últimos 30 dias: {eu['longos_30d']} longos, {eu['shorts_30d']} Shorts, {eu['lives_30d']} lives",
               f"- Posta mais: {', '.join(d for d, _ in eu['dias_semana'])} · {', '.join(h for h, _ in eu['horas'])}",
               "", "### Meus vídeos por nota", CAB]
        md += [_linha(l, False) for l in sorted(meu, key=lambda l: -(l["nota"] or 0))]
        md.append("")

    md += ["## Concorrentes acompanhados",
           "| Canal | Inscritos | Típico longo | Típico Short | Longos/Shorts/Lives em 30d | Posta mais |",
           "|---|---|---|---|---|---|"]
    md += [f"| {c['titulo']} ({c['handle']}) | {_views(c['inscritos'])} | {_views(c['mediana_longo'])} | "
           f"{_views(c['mediana_short'])} | {c['longos_30d']}/{c['shorts_30d']}/{c['lives_30d']} | "
           f"{', '.join(d for d, _ in c['dias_semana'])} {', '.join(h for h, _ in c['horas'])} |"
           for c in dados["canais"] if c["grupo"] != "meu"]
    md += ["", "### Outliers dos concorrentes BR/LATAM (últimos 30 dias)", CAB]
    md += [_linha(l) for l in sorted([l for l in br if l["publicado"] >= trinta and l["nota"]],
                                     key=lambda l: -l["nota"])[:20]]
    md += ["", "### Acelerando agora (maior velocidade, publicados nos últimos 7 dias)", CAB]
    sete = (agora - timedelta(days=7)).strftime("%Y-%m-%d")
    md += [_linha(l) for l in sorted([l for l in br + meu if l["publicado"] >= sete], key=lambda l: -l["vel"])[:10]]
    if estr:
        md += ["", "### Canal estrangeiro (kRO, tendências que chegam depois ao LATAM) — títulos traduzidos automaticamente",
               CAB]
        md += [_linha(l) for l in sorted([l for l in estr if l["nota"]], key=lambda l: -l["nota"])[:12]]

    md += ["", "## Outliers do nicho (buscas dos últimos 30 dias, já sem bots, outros jogos e títulos em inglês)", CAB]
    md += [_linha(l) for l in sorted([l for l in nicho if l["nota"]], key=lambda l: -l["nota"])[:20]]

    md += ["", "## Temas que mais performam (concorrentes BR + nicho, sem lives)",
           f"Base: {geral['videos']} vídeos, nota mediana {_n(geral['nota_mediana'])}, {geral['pct_outlier']}% viraram outlier (≥2x).",
           "| Tema | Vídeos | Nota mediana | % outlier |", "|---|---|---|---|"]
    md += [f"| {t['tema']} | {t['videos']} | {_n(t['nota_mediana'])} | {t['pct_outlier']}% |" for t in tm]

    pad = dados["padroes_nicho"]
    md += ["", "## Palavras de título com maior taxa de estouro",
           ", ".join(f"{p['termo']} ({p['outliers']}/{p['total']})" for p in pad["titulo"][:25])]

    md += ["", "## Palavras-chave (autocomplete do YouTube — o que o público digita)"]
    sementes = {}
    for p in dados["palavras"]:
        sementes.setdefault(p["semente"], []).append(p)
    for s, ps in sementes.items():
        md.append(f"- **{s}:** " + ", ".join(p["sugestao"] for p in ps[:30]))
    md.append("")

    (pasta / "resumo.md").write_text("\n".join(md), encoding="utf-8")
    enxuto = dict(dados, temas=tm, temas_base=geral)
    for chave in ("meu", "concorrentes", "nicho"):
        enxuto[chave] = [{k: v for k, v in l.items() if k not in ("thumb", "tags")} for l in dados[chave]]
    (pasta / "dados.json").write_text(json.dumps(enxuto, ensure_ascii=False), encoding="utf-8")
