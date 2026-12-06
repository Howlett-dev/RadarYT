"""Radar YT — versão própria das funções principais do vidIQ.

Uso:
  python radar.py tudo                       coleta canais + nicho e abre o painel
  python radar.py coletar                    atualiza seu canal e os concorrentes (~3 unidades por canal)
  python radar.py nicho ["termo" ...]        busca outliers do nicho (~100 unidades por termo + 2 por canal novo)
  python radar.py palavras "semente" [--analisar N]
                                             ideias de palavra-chave pelo autocomplete (grátis);
                                             --analisar N mede demanda x concorrência das N melhores (~102 cada)
  python radar.py tags <url ou id>           tags, descrição e números de um vídeo (1 unidade)
  python radar.py painel                     só gera e abre o painel
  python radar.py cota                       mostra a cota usada hoje
"""
import json
import os
import sys
import webbrowser
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ))

from radar import coleta, relatorio  # noqa: E402
from radar.api import YouTube, ErroAPI, id_video  # noqa: E402
from radar.db import Banco  # noqa: E402

COTA_DIA = 10_000


def carregar_cfg():
    with open(RAIZ / "config.json", encoding="utf-8") as f:
        return json.load(f)


def chave():
    k = os.environ.get("YOUTUBE_API_KEY")
    arq = RAIZ / "chave.txt"
    if not k and arq.exists():
        k = arq.read_text(encoding="utf-8").strip()
    return k


def estimar_nicho(cfg, n_termos):
    # 100 por busca + 1 de vídeos + até ~2 por canal novo (estimativa: 25 canais novos por busca na 1ª vez)
    return n_termos * (101 + 2 * 25)


def main(argv):
    if not argv or argv[0] in ("-h", "--help", "ajuda"):
        print(__doc__)
        return 0
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    cmd, args = argv[0], [a for a in argv[1:] if a != "--sem-abrir"]
    cfg = carregar_cfg()
    (RAIZ / "dados").mkdir(exist_ok=True)
    db = Banco(RAIZ / "dados" / "radar.db")
    painel = RAIZ / "dados" / "painel.html"

    def yt():
        return YouTube(chave(), db.gastar)

    try:
        if cmd == "cota":
            print(f"Cota usada hoje: {db.cota_hoje()} de {COTA_DIA} unidades.")
        elif cmd in ("coletar", "tudo"):
            print("Atualizando canais...")
            coleta.coletar(yt(), db, cfg)
            if cmd == "tudo":
                termos = cfg.get("termos_nicho", [])
                est = estimar_nicho(cfg, len(termos))
                if db.cota_hoje() + est > COTA_DIA:
                    print(f"Pulando o nicho: precisaria de ~{est} unidades e já foram usadas {db.cota_hoje()} hoje.")
                else:
                    print("Buscando o nicho...")
                    coleta.nicho(yt(), db, cfg, termos)
        elif cmd == "nicho":
            termos = args or cfg.get("termos_nicho", [])
            print(f"Buscando o nicho (~{estimar_nicho(cfg, len(termos))} unidades no máximo)...")
            coleta.nicho(yt(), db, cfg, termos)
        elif cmd == "palavras":
            analisar = 0
            if "--analisar" in args:
                i = args.index("--analisar")
                prox = args[i + 1] if i + 1 < len(args) else ""
                analisar = int(prox) if prox.isdigit() else 0
                args = args[:i] + args[i + 2:]
            sementes = args or cfg.get("sementes_palavras", [])
            for s in sementes:
                print(f"Expandindo \"{s}\"...")
                ranking = coleta.expandir_palavras(s, cfg)
                coleta.salvar_palavras(db, s, ranking)
                for sug, pts in ranking[:15]:
                    print(f"  {pts:5.0f}  {sug}")
                if analisar:
                    y = yt()
                    for sug, _ in ranking[:analisar]:
                        coleta.analisar_palavra(y, db, cfg, sug)
                        print(f"  analisada: {sug}")
        elif cmd == "tags":
            if not args:
                print("Uso: python radar.py tags <url ou id do vídeo>")
                return 1
            v = yt().videos([id_video(args[0])])
            if not v:
                print("Vídeo não encontrado.")
                return 1
            sn, st = v[0]["snippet"], v[0].get("statistics", {})
            print(f"\n{sn['title']}\n{sn['channelTitle']} · {int(st.get('viewCount', 0)):,} views".replace(",", "."))
            print("\nTAGS:", ", ".join(sn.get("tags", [])) or "(nenhuma tag pública)")
            print("\nDESCRIÇÃO (início):\n" + sn.get("description", "")[:600])
            return 0
        elif cmd != "painel":
            print(f"Comando desconhecido: {cmd}\n{__doc__}")
            return 1

        if cmd in ("tudo", "painel", "coletar", "nicho", "palavras"):
            relatorio.gerar(db, cfg, painel)
            print(f"\nPainel: {painel}   (cota usada hoje: {db.cota_hoje()}/{COTA_DIA})")
            if "--sem-abrir" not in argv:
                webbrowser.open(painel.as_uri())
    except ErroAPI as e:
        print(f"\nERRO: {e}")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
