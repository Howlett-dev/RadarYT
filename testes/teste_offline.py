"""Teste sem internet nem chave: uma API falsa com canais e vídeos simulados percorre todo o fluxo."""
import random
import sys
import tempfile
from datetime import datetime, timezone, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from radar import coleta, relatorio  # noqa: E402
from radar.analise import Analise  # noqa: E402
from radar.db import Banco  # noqa: E402

random.seed(7)
AGORA = datetime.now(timezone.utc)


def iso(dias):
    return (AGORA - timedelta(days=dias)).strftime("%Y-%m-%dT%H:%M:%SZ")


class YTFalso:
    def __init__(self):
        self.gasto = 0
        self.canais_ = {}
        self.videos_ = {}
        for c, (nome, insc, base) in enumerate([("Meu Canal", 400, 150), ("Rival A", 20000, 3000),
                                                 ("Rival B", 5000, 800), ("Canal Pequeno", 300, 100)]):
            cid = f"UC{c:022d}"
            self.canais_[cid] = {"id": cid, "snippet": {"title": nome, "customUrl": "@" + nome.replace(" ", "").lower(),
                                                        "thumbnails": {}},
                                 "statistics": {"subscriberCount": str(insc), "videoCount": "40", "viewCount": "1"},
                                 "contentDetails": {"relatedPlaylists": {"uploads": "PL" + cid}}}
            for i in range(40):
                vid = f"{c}{i:010d}"
                short = i % 3 == 0
                views = int(base * (0.3 if short else 1) * random.uniform(0.5, 1.5))
                titulo = f"Ragnarok latam build {i}" if i % 2 else f"Farm de zeny dia {i}"
                if i == 5:  # outlier plantado
                    views *= 8
                    titulo = "Ragnarok latam FARM ABSURDO de zeny"
                self.videos_[vid] = {"id": vid, "snippet": {
                    "channelId": cid, "title": titulo, "publishedAt": iso(1 + i * 3),
                    "tags": ["ragnarok", "farm" if i == 5 else "build"], "thumbnails": {}},
                    "statistics": {"viewCount": str(views), "likeCount": str(views // 20), "commentCount": "3"},
                    "contentDetails": {"duration": "PT45S" if short else "PT14M3S"}}
                if i == 7:  # vídeo normal de 1 min (não é Short) e uma live
                    self.videos_[vid]["contentDetails"]["duration"] = "PT1M10S"
                if c == 2 and i == 3:  # título coreano
                    self.videos_[vid]["snippet"]["title"] = "라그나로크 아크비숍 가이드"
                if i == 8:
                    self.videos_[vid]["liveStreamingDetails"] = {"actualStartTime": iso(25)}
                    self.videos_[vid]["contentDetails"]["duration"] = "PT2H"

    def _gastar(self, n):
        self.gasto += n

    def resolver_canal(self, e):
        self._gastar(1)
        return next(c for c in self.canais_.values() if c["snippet"]["customUrl"] == e)

    def canais(self, ids):
        self._gastar(1)
        return [self.canais_[i] for i in ids]

    def uploads(self, pl, maximo):
        self._gastar(1)
        cid = pl[2:]
        return [v for v, x in self.videos_.items() if x["snippet"]["channelId"] == cid][:maximo]

    def videos(self, ids):
        self._gastar(1)
        return [self.videos_[i] for i in ids if i in self.videos_]

    def buscar(self, termo, desde, maximo, *a):
        self._gastar(100)
        ids = [v for v, x in self.videos_.items() if x["snippet"]["publishedAt"] >= (desde or "")][:maximo]
        return ids, 1234


def main():
    tmp = Path(tempfile.mkdtemp())
    db = Banco(tmp / "t.db")
    cfg = {"meu_canal": "@meucanal", "concorrentes": ["@rivala", "@rivalb"], "dias_nicho": 30}
    yt = YTFalso()
    coleta.traduzir = lambda t, d: ("Guia do Arcebispo de Ragnarok", "ko")
    coleta.e_short = lambda vid: vid[-1] != "7" and int(vid[-2:]) % 3 == 0  # simula o /shorts/
    coleta.coletar(yt, db, cfg, log=lambda *_: None)
    coleta.nicho(yt, db, cfg, ["ragnarok latam"], log=lambda *_: None)

    sug = {"ragnarok latam": ["ragnarok latam", "ragnarok latam shura", "ragnarok latam rk"],
           "ragnarok latam a": ["ragnarok latam arcebispo", "ragnarok latam shura"]}
    rk = coleta.expandir_palavras("ragnarok latam", {}, log=lambda *_: None, buscar=lambda q, *a: sug.get(q, []))
    coleta.salvar_palavras(db, "ragnarok latam", rk)
    assert rk[0][0] == "ragnarok latam shura", rk  # aparece 2x -> sobe ao topo
    coleta.analisar_palavra(yt, db, cfg, "ragnarok latam shura")

    a = Analise(db, cfg)
    meu = a.videos_grupo("meu")
    assert len(meu) == 40
    plantado = next(l for l in meu if "ABSURDO" in l["titulo"])
    assert plantado["nota"] and plantado["nota"] > 4, plantado["nota"]
    normais = [l["nota"] for l in meu if l["nota"] and "ABSURDO" not in l["titulo"]]
    assert 0.3 < sorted(normais)[len(normais) // 2] < 1.7
    assert all(l["nota"] is None for l in meu if l["idade_d"] < 2)  # vídeo novo sem nota
    # O "Canal Pequeno" só veio pela busca -> grupo nicho; o meu canal não pode virar nicho.
    assert db.canal("UC" + "0" * 22)["grupo"] == "meu"
    assert db.canal("UC" + "0" * 21 + "3")["grupo"] == "nicho"

    fmts = {l["id"][-2:]: l["formato"] for l in meu}
    assert fmts["07"] == "longo" and fmts["08"] == "live" and fmts["09"] == "short" and fmts["10"] == "longo", fmts
    assert a.medianas("UC" + "0" * 22)["live"] is None  # só 1 live -> sem mediana própria

    conc = a.videos_grupo("concorrente")
    kr = [l for l in conc if l["estrangeiro"]]
    assert len(kr) == 1 and kr[0]["titulo_pt"] == "Guia do Arcebispo de Ragnarok" and kr[0]["idioma"] == "ko", kr
    assert not any(l["titulo_pt"] for l in conc if not l["estrangeiro"])
    assert a.padroes(conc)["n_total"] == len(conc) - 1

    pad = a.padroes(a.videos_nicho())
    assert any(p["termo"] == "absurdo" for p in pad["titulo"]), pad["titulo"][:5]

    dados = relatorio.gerar(db, cfg, tmp / "painel.html")
    html = (tmp / "painel.html").read_text(encoding="utf-8")
    assert "/*DADOS*/null" not in html and "Radar YT" in html
    md = (tmp / "resumo.md").read_text(encoding="utf-8")
    assert "## Meu canal" in md and "ABSURDO" in md and "Guia do Arcebispo" in md, md[:500]
    import json as _j
    assert _j.loads((tmp / "dados.json").read_text(encoding="utf-8"))["temas_base"]["videos"] > 0
    print(f"OK — {len(dados['meu'])} meus, {len(dados['concorrentes'])} concorrentes, "
          f"{len(dados['nicho'])} nicho, {len(dados['canais'])} canais, cota simulada {yt.gasto}")
    print(f"Outlier plantado: nota {plantado['nota']}x | painel: {tmp / 'painel.html'}")


if __name__ == "__main__":
    main()
