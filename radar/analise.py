"""Métricas: nota de outlier, velocidade de views, ritmo dos canais e padrões dos vídeos que estouram."""
import json
import re
import unicodedata
from collections import Counter
from datetime import datetime, timezone, timedelta
from statistics import median

from .api import precisa_traduzir

STOPWORDS = set("""a o as os um uma uns umas de do da dos das no na nos nas em e ou que pra para por com sem se
seu sua meu minha eu voce você vc ele ela isso esse essa este esta ao aos à às é foi ser ter tem mais menos muito
como qual quais quando onde porque por que já nao não sim the of to and in on for is it vs x ep parte part
""".split())

IDADE_MIN_H = 48  # vídeos mais novos que isso ainda não têm nota de outlier


def _dt(iso):
    return datetime.fromisoformat(iso.replace("Z", "+00:00"))


DIAS = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]


def _brt(iso):
    return _dt(iso).astimezone(timezone(timedelta(hours=-3)))


def _norm(txt):
    txt = unicodedata.normalize("NFKD", txt.lower())
    return "".join(c for c in txt if not unicodedata.combining(c))


_PT_ES = set("de do da dos das que nao com para pra uma um os as no na em e como mais vale pena voce meu minha "
             "del la el los las con es por tu mi muy pero esto esta nuevo nueva mejor melhor guia".split())
_EN = set("the and to of how for with your you is my this what best tips beginner fast new top all from "
          "farming leveling settings server setup update event week".split())


def idioma_titulo(titulo):
    """Palpite barato: 'en' quando o título tem claramente mais palavras de inglês que de português/espanhol."""
    pal = re.findall(r"[a-z]+", _norm(titulo))
    en, pt = sum(p in _EN for p in pal), sum(p in _PT_ES for p in pal)
    return "en" if en >= 2 and en > pt else "pt/es"


class Analise:
    def __init__(self, db, cfg):
        self.db = db
        self.lim_short = cfg.get("limite_shorts_s", 180)
        self.outlier_min = cfg.get("outlier_min", 2.0)
        self.min_inscritos = cfg.get("nicho_min_inscritos", 200)
        self.min_views = cfg.get("nicho_min_views", 500)
        self.excluir = cfg.get("nicho_excluir", [])
        self.nicho_ocultos = Counter()
        self.agora = datetime.now(timezone.utc)
        self._medianas = {}

    def formato(self, v):
        """'short' | 'longo' | 'live'. Usa o formato conferido no YouTube; sem ele, cai na regra da duração."""
        if v["formato"]:
            return v["formato"]
        return "short" if 0 < v["duracao_s"] <= self.lim_short else "longo"

    def pendente(self, v):
        """Live agendada ou ainda no ar: views não comparáveis."""
        return v["estado"] in ("upcoming", "live")

    def idade_h(self, v):
        return max((self.agora - _dt(v["publicado"])).total_seconds() / 3600, 0.01)

    def medianas(self, canal_id):
        """Mediana de views do canal por formato, só com vídeos já 'maduros' (> 48h)."""
        if canal_id not in self._medianas:
            por = {"short": [], "longo": [], "live": [], "todos": []}
            for v in self.db.videos_do_canal(canal_id):
                if self.idade_h(v) < IDADE_MIN_H or self.pendente(v):
                    continue
                f = self.formato(v)
                por[f].append(v["views"])
                if f != "live":
                    por["todos"].append(v["views"])
            self._medianas[canal_id] = {k: (median(x) if len(x) >= 3 else None) for k, x in por.items()}
        return self._medianas[canal_id]

    def nota(self, v):
        if self.idade_h(v) < IDADE_MIN_H or self.pendente(v):
            return None
        m = self.medianas(v["canal_id"])
        f = self.formato(v)
        base = m[f] or (m["longo"] if f == "live" else None) or m["todos"]
        return round(v["views"] / base, 2) if base else None

    def velocidade(self, v):
        """Views por hora: entre as duas últimas coletas se houver; senão, média desde a publicação."""
        s = self.db.dois_ultimos_snapshots(v["id"])
        if len(s) == 2:
            horas = (_dt(s[0]["ts"]) - _dt(s[1]["ts"])).total_seconds() / 3600
            if horas >= 1:
                return round((s[0]["views"] - s[1]["views"]) / horas, 1), "recente"
        return round(v["views"] / self.idade_h(v), 1), "média"

    def linha(self, v):
        c = self.db.canal(v["canal_id"])
        vel, fonte = self.velocidade(v)
        t = self.db.traducao(v["id"])
        trad = t if t and precisa_traduzir(v["titulo"]) else None
        return {
            "id": v["id"], "titulo": v["titulo"],
            "titulo_pt": trad["traducao"] if trad else None, "idioma": trad["idioma"] if trad else None,
            "estrangeiro": precisa_traduzir(v["titulo"]), "thumb": v["thumb"], "publicado": v["publicado"][:10],
            "idade_d": round(self.idade_h(v) / 24, 1), "formato": self.formato(v), "estado": v["estado"],
            "duracao": v["duracao_s"], "views": v["views"], "likes": v["likes"], "comentarios": v["comentarios"],
            "engaj": round(100 * (v["likes"] + v["comentarios"]) / v["views"], 2) if v["views"] else 0,
            "nota": self.nota(v), "vel": vel, "vel_fonte": fonte,
            "canal": c["titulo"] if c else "?", "canal_id": v["canal_id"],
            "inscritos": c["inscritos"] if c else None,
            "tags": json.loads(v["tags"] or "[]"),
        }

    # ---- conjuntos para o relatório ----
    def videos_grupo(self, grupo, dias=None):
        sql = "SELECT v.* FROM videos v JOIN canais c ON c.id = v.canal_id WHERE c.grupo = ?"
        params = [grupo]
        if dias:
            sql += " AND v.publicado >= ?"
            params.append((self.agora - timedelta(days=dias)).strftime("%Y-%m-%dT%H:%M:%SZ"))
        return [self.linha(v) for v in self.db.con.execute(sql + " ORDER BY v.publicado DESC", params)]

    def videos_nicho(self):
        """Vídeos das buscas, já sem o ruído: canais minúsculos (média de 5 views = nota 100x falsa),
        vídeos em inglês ou outro alfabeto e outros jogos (Ragnarok Origin, X, Zero Global...)."""
        sql = """SELECT v.*, GROUP_CONCAT(n.termo, ' | ') AS termos FROM nicho n JOIN videos v ON v.id = n.video_id
                 GROUP BY v.id ORDER BY v.views DESC"""
        linhas, self.nicho_ocultos = [], Counter()
        for v in self.db.con.execute(sql):
            l = self.linha(v)
            l["termos"] = v["termos"]
            motivo = self.motivo_ocultar(l)
            if motivo:
                self.nicho_ocultos[motivo] += 1
            else:
                linhas.append(l)
        return linhas

    def motivo_ocultar(self, l):
        t = _norm(l["titulo"])
        if any(re.search(r"\b" + re.escape(_norm(x)) + r"\b", t) for x in self.excluir):
            return "outro jogo"
        if l["estrangeiro"] or idioma_titulo(l["titulo"]) == "en":
            return "outro idioma"
        if (l["inscritos"] or 0) < self.min_inscritos or l["views"] < self.min_views:
            return "canal ou vídeo pequeno demais"
        return None

    def canais(self):
        trinta = (self.agora - timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
        out = []
        for c in self.db.con.execute("SELECT * FROM canais WHERE grupo IN ('meu','concorrente') ORDER BY inscritos DESC"):
            vids = self.db.videos_do_canal(c["id"])
            m = self.medianas(c["id"])
            rec = [v for v in vids if v["publicado"] >= trinta]
            out.append({
                "id": c["id"], "titulo": c["titulo"], "handle": c["handle"], "thumb": c["thumb"], "grupo": c["grupo"],
                "inscritos": c["inscritos"], "views_total": c["views_total"], "videos_total": c["videos_total"],
                "mediana_longo": m["longo"], "mediana_short": m["short"], "mediana_live": m["live"],
                "longos_30d": sum(1 for v in rec if self.formato(v) == "longo"),
                "shorts_30d": sum(1 for v in rec if self.formato(v) == "short"),
                "lives_30d": sum(1 for v in rec if self.formato(v) == "live"),
                "ultimo": vids[0]["publicado"][:10] if vids else None,
                "dias_semana": Counter(DIAS[_brt(v["publicado"]).weekday()] for v in vids[:30]).most_common(2),
                "horas": Counter(f"{_brt(v['publicado']).hour}h" for v in vids[:30]).most_common(2),
            })
        return out

    def padroes(self, linhas):
        """Tags e palavras de título que mais aparecem nos outliers, comparadas com o resto."""
        # Títulos em outro alfabeto (ex.: o canal coreano) ficam de fora: aqui interessa o padrão do público BR/LATAM.
        linhas = [l for l in linhas if not l["estrangeiro"]]
        fortes = [l for l in linhas if (l["nota"] or 0) >= self.outlier_min]
        def contar(ls, chave):
            c = Counter()
            for l in ls:
                if chave == "tags":
                    itens = {_norm(t) for t in l["tags"]}
                else:
                    pal = [p for p in re.findall(r"[\wÀ-ÿ]+", _norm(l["titulo"])) if len(p) > 2 and p not in STOPWORDS and not p.isdigit()]
                    itens = set(pal) | {f"{a} {b}" for a, b in zip(pal, pal[1:])}
                c.update(itens)
            return c
        res = {}
        for chave in ("tags", "titulo"):
            cf, ct = contar(fortes, chave), contar(linhas, chave)
            itens = [{"termo": t, "outliers": n, "total": ct[t], "taxa": round(100 * n / ct[t])}
                     for t, n in cf.items() if n >= 2]
            # Termos que separam os outliers do resto primeiro (taxa alta), depois os mais frequentes.
            res[chave] = sorted(itens, key=lambda r: (-r["taxa"], -r["outliers"]))[:40]
        res["n_outliers"], res["n_total"] = len(fortes), len(linhas)
        return res

    def palavras(self):
        sql = """SELECT p.semente, p.sugestao, p.pontos, a.resultados, a.views_mediana, a.inscritos_mediana,
                        a.fortes_pequenos, a.recentes
                 FROM palavras p LEFT JOIN palavras_analise a ON a.sugestao = p.sugestao
                 ORDER BY p.semente, p.pontos DESC"""
        out = []
        for r in self.db.con.execute(sql):
            d = dict(r)
            d["oportunidade"] = classificar(d)
            out.append(d)
        return out


def classificar(d):
    if d.get("views_mediana") is None:
        return None
    vm, im, fp = d["views_mediana"], d["inscritos_mediana"] or 0, d["fortes_pequenos"] or 0
    if vm < 300:
        return "pouca busca"
    if fp >= 5 or vm > 2 * max(im, 1000):
        return "boa"
    if im > 5 * vm:
        return "difícil"
    return "média"
