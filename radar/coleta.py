"""Coleta: atualiza canais acompanhados, busca o nicho e expande palavras-chave."""
from datetime import datetime, timezone, timedelta
from statistics import median

from concurrent.futures import ThreadPoolExecutor

from .api import sugestoes, e_short, precisa_traduzir, traduzir
from .db import agora


def traduzir_titulos(db, destino="pt", tradutor=None, log=print):
    """Traduz títulos em coreano/japonês/etc. Guarda no banco: cada título só é traduzido uma vez."""
    tradutor = tradutor or traduzir
    pend = [(r["id"], r["titulo"]) for r in db.sem_traducao() if precisa_traduzir(r["titulo"])]
    if not pend:
        return
    with ThreadPoolExecutor(4) as ex:
        for (vid, tit), (trad, idioma) in zip(pend, ex.map(lambda p: tradutor(p[1], destino), pend)):
            if trad:
                db.con.execute("INSERT OR REPLACE INTO traducoes VALUES (?,?,?,?)", (vid, tit, trad, idioma))
    db.commit()
    log(f"  {len(pend)} títulos estrangeiros traduzidos")


def classificar_formatos(db, checar=None, log=print):
    """Confere no YouTube quais vídeos curtos são Shorts de verdade (vídeo normal de 1 min existe).
    Só checa uma vez por vídeo; se a checagem falhar, tenta de novo na próxima coleta."""
    checar = checar or e_short
    pend = db.sem_formato()
    if not pend:
        return
    durs = {r["id"]: r["duracao_s"] for r in db.con.execute(
        f"SELECT id, duracao_s FROM videos WHERE id IN ({','.join('?' * len(pend))})", pend)}
    checar_ids = [v for v in pend if durs.get(v, 0) <= 180]
    for v in pend:
        if durs.get(v, 0) > 180:
            db.definir_formato(v, "longo")
    with ThreadPoolExecutor(8) as ex:
        for v, r in zip(checar_ids, ex.map(checar, checar_ids)):
            if r is not None:
                db.definir_formato(v, "short" if r else "longo")
    db.commit()
    if checar_ids:
        log(f"  formato conferido em {len(checar_ids)} vídeos curtos")

EXPANSOES_PREFIXO = ["como", "melhor", "guia", "qual"]
EXPANSOES_SUFIXO = list("abcdefghijklmnopqrstuvwxyz") + ["como", "vale a pena", "iniciante", "build", "guia", "farm"]


def atualizar_canal(yt, db, item, grupo, maximo):
    db.salvar_canal(item, grupo)
    pl = item.get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads")
    if pl:
        ids = yt.uploads(pl, maximo)
        for v in yt.videos(ids):
            db.salvar_video(v)
    db.marcar_videos_atualizados(item["id"])
    db.commit()


def coletar(yt, db, cfg, log=print):
    alvos = []
    if cfg.get("meu_canal"):
        alvos.append((cfg["meu_canal"], "meu"))
    alvos += [(c, "concorrente") for c in cfg.get("concorrentes", [])]
    if not alvos:
        log("Nenhum canal no config.json (meu_canal / concorrentes).")
    for entrada, grupo in alvos:
        try:
            item = yt.resolver_canal(entrada)
        except Exception as e:
            log(f"  ! {entrada}: {e}")
            continue
        atualizar_canal(yt, db, item, grupo, cfg.get("videos_por_canal", 50))
        log(f"  ok {item['snippet']['title']} ({grupo})")
    classificar_formatos(db, log=log)
    traduzir_titulos(db, cfg.get("traduzir_para", "pt"), log=log)


def nicho(yt, db, cfg, termos, log=print):
    dias = cfg.get("dias_nicho", 30)
    desde = (datetime.now(timezone.utc) - timedelta(days=dias)).strftime("%Y-%m-%dT%H:%M:%SZ")
    canais = set()
    for termo in termos:
        ids, _ = yt.buscar(termo, desde, cfg.get("resultados_por_busca", 50), cfg.get("regiao", "BR"),
                           cfg.get("idioma", "pt"), "viewCount")
        for v in yt.videos(ids):
            db.salvar_video(v)
            canais.add(v["snippet"]["channelId"])
            db.con.execute("INSERT OR REPLACE INTO nicho VALUES (?,?,?)", (termo, v["id"], agora()))
        db.commit()
        log(f"  ok \"{termo}\": {len(ids)} vídeos")

    # Base de comparação: últimos uploads de cada canal encontrado (pula quem foi atualizado há < 3 dias).
    limite = (datetime.now(timezone.utc) - timedelta(days=3)).isoformat()
    faltam = [c for c in canais if not ((r := db.canal(c)) and r["videos_atualizados"] and r["videos_atualizados"] > limite)]
    if faltam:
        log(f"  medindo a média de {len(faltam)} canais do nicho...")
        for item in yt.canais(faltam):
            atualizar_canal(yt, db, item, "nicho", cfg.get("videos_base_nicho", 30))
    classificar_formatos(db, log=log)
    traduzir_titulos(db, cfg.get("traduzir_para", "pt"), log=log)


def expandir_palavras(semente, cfg, log=print, buscar=sugestoes):
    """Junta as sugestões do autocomplete com variações da semente. Pontua pela posição e repetição."""
    idioma, regiao = cfg.get("idioma_autocomplete", "pt-BR"), cfg.get("regiao", "BR").lower()
    consultas = [semente] + [f"{semente} {s}" for s in EXPANSOES_SUFIXO] + [f"{p} {semente}" for p in EXPANSOES_PREFIXO]
    pontos = {}
    for q in consultas:
        for pos, s in enumerate(buscar(q, idioma, regiao)):
            s = s.strip().lower()
            pontos[s] = pontos.get(s, 0) + (10 - min(pos, 9))
    log(f"  {len(consultas)} consultas ao autocomplete, {len(pontos)} sugestões")
    return sorted(pontos.items(), key=lambda kv: -kv[1])


def salvar_palavras(db, semente, ranking):
    db.con.execute("DELETE FROM palavras WHERE semente = ?", (semente,))
    db.con.executemany("INSERT INTO palavras VALUES (?,?,?,?)", [(semente, s, p, agora()) for s, p in ranking])
    db.commit()


def analisar_palavra(yt, db, cfg, palavra):
    """Olha os 20 primeiros resultados da busca: demanda (views) x concorrência (tamanho dos canais).
    Custa ~102 unidades de cota."""
    ids, total = yt.buscar(palavra, None, 20, cfg.get("regiao", "BR"), cfg.get("idioma", "pt"), "relevance")
    vids = yt.videos(ids)
    canais = {c["id"]: int(c.get("statistics", {}).get("subscriberCount", 0) or 0)
              for c in yt.canais(list({v["snippet"]["channelId"] for v in vids}))}
    views = [int(v.get("statistics", {}).get("viewCount", 0) or 0) for v in vids]
    insc = [canais.get(v["snippet"]["channelId"], 0) for v in vids]
    # "Forte de canal pequeno": vídeo com mais views que o canal tem de inscritos.
    fortes = sum(1 for vw, i in zip(views, insc) if vw > max(i, 1000))
    noventa = (datetime.now(timezone.utc) - timedelta(days=90)).isoformat()
    recentes = sum(1 for v in vids if v["snippet"]["publishedAt"] > noventa)
    db.con.execute("INSERT OR REPLACE INTO palavras_analise VALUES (?,?,?,?,?,?,?)",
                   (palavra, agora(), total, int(median(views)) if views else 0,
                    int(median(insc)) if insc else 0, fortes, recentes))
    db.commit()
