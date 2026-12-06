"""Acesso à YouTube Data API v3 e ao autocomplete do YouTube (só biblioteca padrão)."""
import json
import re
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://www.googleapis.com/youtube/v3/"
SUGEST = "https://suggestqueries.google.com/complete/search"
# Custo em unidades de cota por chamada (a cota grátis é 10.000/dia, zera à meia-noite do Pacífico).
CUSTO = {"search": 100, "videos": 1, "channels": 1, "playlistItems": 1}


class ErroAPI(Exception):
    pass


def _baixar(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 RadarYT"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8")


class YouTube:
    def __init__(self, chave, ao_gastar=None):
        if not chave:
            raise ErroAPI("Sem chave da API. Rode configurar-chave.bat (veja o LEIA-ME).")
        self.chave = chave
        self.ao_gastar = ao_gastar or (lambda unidades: None)

    def _get(self, recurso, **params):
        params = {k: v for k, v in params.items() if v is not None}
        params["key"] = self.chave
        url = BASE + recurso + "?" + urllib.parse.urlencode(params)
        try:
            dados = json.loads(_baixar(url))
        except urllib.error.HTTPError as e:
            motivo = str(e)
            try:
                err = json.loads(e.read().decode("utf-8"))["error"]
                motivo = err["errors"][0].get("reason", "") + ": " + err.get("message", "")
            except Exception:
                pass
            if "quotaExceeded" in motivo:
                raise ErroAPI("Cota diária da API esgotada. Ela zera à meia-noite no horário do Pacífico (~5h em Brasília).")
            if "keyInvalid" in motivo or "API key not valid" in motivo:
                raise ErroAPI("Chave da API inválida. Rode configurar-chave.bat de novo.")
            raise ErroAPI(f"{recurso}: {motivo}")
        finally:
            self.ao_gastar(CUSTO.get(recurso, 1))
        return dados

    # ---- canais ----
    def canais(self, ids):
        itens = []
        for i in range(0, len(ids), 50):
            lote = ids[i:i + 50]
            d = self._get("channels", part="snippet,statistics,contentDetails", id=",".join(lote), maxResults=50)
            itens += d.get("items", [])
        return itens

    def resolver_canal(self, entrada):
        """Aceita @handle, ID UC..., ou URL do canal. Devolve o item do canal."""
        e = entrada.strip()
        m = re.search(r"youtube\.com/(?:channel/)(UC[\w-]{22})", e)
        if m:
            e = m.group(1)
        m = re.search(r"youtube\.com/(@[\w.\-]+)", e)
        if m:
            e = m.group(1)
        if re.fullmatch(r"UC[\w-]{22}", e):
            d = self._get("channels", part="snippet,statistics,contentDetails", id=e)
        else:
            handle = e if e.startswith("@") else "@" + e
            d = self._get("channels", part="snippet,statistics,contentDetails", forHandle=handle)
        itens = d.get("items", [])
        if not itens:
            raise ErroAPI(f"Canal não encontrado: {entrada}")
        return itens[0]

    def uploads(self, playlist_id, maximo=50):
        ids, token = [], None
        while len(ids) < maximo:
            d = self._get("playlistItems", part="contentDetails", playlistId=playlist_id,
                          maxResults=min(50, maximo - len(ids)), pageToken=token)
            ids += [it["contentDetails"]["videoId"] for it in d.get("items", [])]
            token = d.get("nextPageToken")
            if not token:
                break
        return ids

    # ---- vídeos ----
    def videos(self, ids):
        itens = []
        for i in range(0, len(ids), 50):
            d = self._get("videos", part="snippet,statistics,contentDetails,liveStreamingDetails",
                          id=",".join(ids[i:i + 50]), maxResults=50)
            itens += d.get("items", [])
        return itens

    def buscar(self, termo, desde_iso=None, maximo=50, regiao="BR", idioma="pt", ordem="viewCount"):
        """search.list custa 100 unidades por página de até 50 resultados."""
        d = self._get("search", part="id", q=termo, type="video", maxResults=min(50, maximo),
                      order=ordem, publishedAfter=desde_iso, regionCode=regiao,
                      relevanceLanguage=idioma)
        return [it["id"]["videoId"] for it in d.get("items", []) if it.get("id", {}).get("videoId")], \
            d.get("pageInfo", {}).get("totalResults", 0)


def sugestoes(termo, idioma="pt-BR", regiao="br"):
    """Autocomplete do YouTube. Grátis, sem chave e sem cota."""
    q = urllib.parse.urlencode({"client": "firefox", "ds": "yt", "hl": idioma, "gl": regiao, "q": termo})
    try:
        dados = json.loads(_baixar(SUGEST + "?" + q, timeout=15))
        return [s for s in dados[1] if isinstance(s, str)]
    except Exception:
        return []


_LATINO = re.compile(r"[A-Za-zÀ-ɏḀ-ỿ]")


def precisa_traduzir(texto):
    """Título com letras fora do alfabeto latino (coreano, japonês, chinês, russo, tailandês...).
    Espanhol e inglês ficam como estão."""
    letras = [c for c in texto or "" if c.isalpha()]
    return bool(letras) and sum(1 for c in letras if not _LATINO.match(c)) >= len(letras) * 0.3


def traduzir(texto, destino="pt"):
    """Tradução pelo endpoint público do Google Tradutor (o mesmo da extensão do navegador). Grátis, sem chave.
    Devolve (tradução, idioma de origem) ou (None, None) se falhar."""
    q = urllib.parse.urlencode({"client": "gtx", "sl": "auto", "tl": destino, "dt": "t", "q": texto})
    try:
        d = json.loads(_baixar("https://translate.googleapis.com/translate_a/single?" + q, timeout=15))
        return "".join(s[0] for s in d[0] if s and s[0]).strip(), d[2]
    except Exception:
        return None, None


class _SemRedirecionar(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


_abridor = urllib.request.build_opener(_SemRedirecionar)


def e_short(video_id):
    """O endereço /shorts/ID só abre direto (200) se o vídeo for Short; senão redireciona (303).
    Grátis, sem cota. Devolve True/False, ou None se não deu para saber."""
    req = urllib.request.Request("https://www.youtube.com/shorts/" + video_id, method="HEAD",
                                 headers={"User-Agent": "Mozilla/5.0"})
    try:
        return _abridor.open(req, timeout=15).status == 200
    except urllib.error.HTTPError as e:
        # Só conta como "não é Short" se o redirecionamento for para a página normal do vídeo.
        # Servidores (ex.: GitHub Actions) às vezes são mandados para a tela de cookies: aí não dá para saber.
        destino = e.headers.get("Location", "") if e.code in (301, 302, 303, 307, 308) else ""
        return False if "/watch" in destino and video_id in destino else None
    except Exception:
        return None


def duracao_s(iso):
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    if not m:
        return 0
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s


def id_video(entrada):
    m = re.search(r"(?:v=|youtu\.be/|shorts/|live/)([\w-]{11})", entrada)
    return m.group(1) if m else entrada.strip()
