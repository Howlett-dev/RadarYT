"""Banco SQLite local: canais, vídeos, histórico de views e uso de cota."""
import json
import sqlite3
from datetime import datetime, timezone, timedelta

from .api import duracao_s

ESQUEMA = """
CREATE TABLE IF NOT EXISTS canais (
  id TEXT PRIMARY KEY, titulo TEXT, handle TEXT, thumb TEXT,
  inscritos INTEGER, videos_total INTEGER, views_total INTEGER,
  uploads_pl TEXT, grupo TEXT, atualizado TEXT, videos_atualizados TEXT
);
CREATE TABLE IF NOT EXISTS videos (
  id TEXT PRIMARY KEY, canal_id TEXT, titulo TEXT, publicado TEXT,
  duracao_s INTEGER, tags TEXT, thumb TEXT,
  views INTEGER, likes INTEGER, comentarios INTEGER, atualizado TEXT
);
CREATE TABLE IF NOT EXISTS snapshots (
  video_id TEXT, ts TEXT, views INTEGER, likes INTEGER, comentarios INTEGER,
  PRIMARY KEY (video_id, ts)
);
CREATE TABLE IF NOT EXISTS nicho (
  termo TEXT, video_id TEXT, ts TEXT, PRIMARY KEY (termo, video_id)
);
CREATE TABLE IF NOT EXISTS palavras (
  semente TEXT, sugestao TEXT, pontos REAL, ts TEXT, PRIMARY KEY (semente, sugestao)
);
CREATE TABLE IF NOT EXISTS palavras_analise (
  sugestao TEXT PRIMARY KEY, ts TEXT, resultados INTEGER,
  views_mediana INTEGER, inscritos_mediana INTEGER, fortes_pequenos INTEGER, recentes INTEGER
);
CREATE TABLE IF NOT EXISTS cota (dia TEXT PRIMARY KEY, unidades INTEGER);
CREATE TABLE IF NOT EXISTS traducoes (
  video_id TEXT PRIMARY KEY, original TEXT, traducao TEXT, idioma TEXT
);
"""

# Prioridade do grupo: um canal "meu" nunca vira "nicho" porque apareceu numa busca.
PRIORIDADE = {"meu": 3, "concorrente": 2, "nicho": 1}


def agora():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def dia_cota():
    # A cota da API zera à meia-noite no horário do Pacífico (UTC-8; -7 no horário de verão).
    return (datetime.now(timezone.utc) - timedelta(hours=8)).strftime("%Y-%m-%d")


class Banco:
    def __init__(self, caminho):
        self.con = sqlite3.connect(caminho)
        self.con.row_factory = sqlite3.Row
        self.con.executescript(ESQUEMA)
        cols = {r["name"] for r in self.con.execute("PRAGMA table_info(videos)")}
        # formato: 'short' | 'longo' | 'live' (NULL = ainda não conferido); estado: none | live | upcoming
        for nome in ("formato", "estado"):
            if nome not in cols:
                self.con.execute(f"ALTER TABLE videos ADD COLUMN {nome} TEXT")
        self.con.commit()

    def commit(self):
        self.con.commit()

    # ---- cota ----
    def gastar(self, unidades):
        self.con.execute("INSERT INTO cota VALUES (?, ?) ON CONFLICT(dia) DO UPDATE SET unidades = unidades + ?",
                         (dia_cota(), unidades, unidades))
        self.con.commit()

    def cota_hoje(self):
        r = self.con.execute("SELECT unidades FROM cota WHERE dia = ?", (dia_cota(),)).fetchone()
        return r["unidades"] if r else 0

    # ---- canais ----
    def salvar_canal(self, item, grupo):
        sn, st = item["snippet"], item.get("statistics", {})
        atual = self.con.execute("SELECT grupo FROM canais WHERE id = ?", (item["id"],)).fetchone()
        if atual and PRIORIDADE.get(atual["grupo"], 0) > PRIORIDADE[grupo]:
            grupo = atual["grupo"]
        self.con.execute("""
            INSERT INTO canais (id, titulo, handle, thumb, inscritos, videos_total, views_total, uploads_pl, grupo, atualizado)
            VALUES (?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(id) DO UPDATE SET titulo=excluded.titulo, handle=excluded.handle, thumb=excluded.thumb,
              inscritos=excluded.inscritos, videos_total=excluded.videos_total, views_total=excluded.views_total,
              uploads_pl=excluded.uploads_pl, grupo=excluded.grupo, atualizado=excluded.atualizado""",
            (item["id"], sn.get("title"), sn.get("customUrl"),
             sn.get("thumbnails", {}).get("default", {}).get("url"),
             int(st.get("subscriberCount", 0) or 0), int(st.get("videoCount", 0) or 0),
             int(st.get("viewCount", 0) or 0),
             item.get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads"), grupo, agora()))

    def marcar_videos_atualizados(self, canal_id):
        self.con.execute("UPDATE canais SET videos_atualizados = ? WHERE id = ?", (agora(), canal_id))

    def canal(self, canal_id):
        return self.con.execute("SELECT * FROM canais WHERE id = ?", (canal_id,)).fetchone()

    # ---- vídeos ----
    def salvar_video(self, item):
        sn, st = item["snippet"], item.get("statistics", {})
        ts = agora()
        views = int(st.get("viewCount", 0) or 0)
        likes = int(st.get("likeCount", 0) or 0)
        coms = int(st.get("commentCount", 0) or 0)
        thumbs = sn.get("thumbnails", {})
        thumb = (thumbs.get("medium") or thumbs.get("default") or {}).get("url")
        dur = duracao_s(item.get("contentDetails", {}).get("duration"))
        # Live (ou live que virou vídeo) traz liveStreamingDetails. Vídeo com mais de 3 min nunca é Short.
        formato = "live" if "liveStreamingDetails" in item else ("longo" if dur > 180 else None)
        self.con.execute("""
            INSERT INTO videos (id, canal_id, titulo, publicado, duracao_s, tags, thumb, views, likes, comentarios,
                                atualizado, formato, estado)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(id) DO UPDATE SET titulo=excluded.titulo, tags=excluded.tags, thumb=excluded.thumb,
              views=excluded.views, likes=excluded.likes, comentarios=excluded.comentarios,
              duracao_s=excluded.duracao_s, atualizado=excluded.atualizado, estado=excluded.estado,
              formato=COALESCE(excluded.formato, videos.formato)""",
            (item["id"], sn.get("channelId"), sn.get("title"), sn.get("publishedAt"), dur,
             json.dumps(sn.get("tags", []), ensure_ascii=False), thumb, views, likes, coms, ts,
             formato, sn.get("liveBroadcastContent", "none")))
        self.con.execute("INSERT OR REPLACE INTO snapshots VALUES (?,?,?,?,?)", (item["id"], ts, views, likes, coms))

    def videos_do_canal(self, canal_id):
        return self.con.execute("SELECT * FROM videos WHERE canal_id = ? ORDER BY publicado DESC", (canal_id,)).fetchall()

    def sem_traducao(self):
        """Vídeos cujo título atual ainda não tem tradução guardada (ou mudou desde a última)."""
        return self.con.execute("""SELECT v.id, v.titulo FROM videos v LEFT JOIN traducoes t ON t.video_id = v.id
                                   WHERE t.video_id IS NULL OR t.original <> v.titulo""").fetchall()

    def traducao(self, video_id):
        return self.con.execute("SELECT traducao, idioma FROM traducoes WHERE video_id = ?", (video_id,)).fetchone()

    def sem_formato(self):
        return [r["id"] for r in self.con.execute("SELECT id FROM videos WHERE formato IS NULL")]

    def definir_formato(self, video_id, formato):
        self.con.execute("UPDATE videos SET formato = ? WHERE id = ?", (formato, video_id))

    def dois_ultimos_snapshots(self, video_id):
        return self.con.execute("SELECT ts, views FROM snapshots WHERE video_id = ? ORDER BY ts DESC LIMIT 2",
                                (video_id,)).fetchall()
