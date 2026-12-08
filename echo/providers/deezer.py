# -*- coding: utf-8 -*-
"""Provedor musical sem chave (0.7.0), no lugar do Last.fm, que passou a
recusar a chave grátis em 2026-12 (erro 33, "Pro Required").

Cada dado vem da fonte aberta que melhor o cobre:
- Deezer (`api.deezer.com`): busca, top faixas do artista, artistas
  parecidos, chart global (playlist "Top Mundo") e álbum/duração. O `rank`
  da faixa vira a popularidade (0 a 100).
- MusicBrainz: gêneros do artista (tags da comunidade filtradas pela lista
  oficial de gêneros do MusicBrainz, mesmo estilo das tags do Last.fm:
  "alternative rock", "post-grunge"). Limite de 1 pedido por segundo.
- ListenBrainz: faixas por gênero (rádio por tag, que devolve só IDs do
  MusicBrainz, e depois os nomes em lote) e, com `LISTENBRAINZ_USERNAME` no
  `.env`, o histórico real de escuta da pessoa (0.7.2): artistas e faixas
  mais ouvidos e escutas recentes, públicos e sem chave. Sem o usuário, os
  métodos `obter_*_usuario` e `obter_reproduzidas_recentemente` levantam
  `ProvedorIndisponivel`."""
import logging
import os
import re
import threading
import time
import unicodedata

import requests

from echo.core import armazenamento
from echo.providers import ProvedorIndisponivel, ProvedorMusical

log = logging.getLogger(__name__)

_DEEZER = "https://api.deezer.com"
_MUSICBRAINZ = "https://musicbrainz.org/ws/2"
_LISTENBRAINZ = "https://api.listenbrainz.org/1"
# MusicBrainz e ListenBrainz pedem um User-Agent que identifique o programa.
_CABECALHOS = {"User-Agent": "ECHO-recomendador/0.7 (projeto pessoal)"}
_TIMEOUT = 10

PLAYLIST_TOP_MUNDO = 3155776842  # "Top Mundo" do Deezer, chart global atualizado todo dia
_RANK_TETO = 1_000_000  # rank do Deezer das faixas mais tocadas; vira popularidade 100

_TTL_CHART_SEGUNDOS = 600
_TTL_GENERO_SEGUNDOS = 90 * 24 * 3600  # gênero de artista quase não muda
_TTL_INFO_FAIXA_SEGUNDOS = 30 * 24 * 3600
_TTL_LISTA_GENEROS_SEGUNDOS = 30 * 24 * 3600
_MAX_ARTISTAS_PARA_RESOLVER_GENERO = 50
# Artistas sem gênero em cache resolvidos por chamada interna (busca, chart):
# cada um custa 1 s no MusicBrainz. Os outros ficam para a próxima chamada.
_MAX_GENEROS_NOVOS_POR_CHAMADA = 5

# Caches em nível de módulo: `obter_provedor()` cria uma instância por pedido.
ARQUIVO_CACHE_GENEROS = "data/cache_generos.json"
# Cache do provedor antigo, lido uma vez como ponto de partida (mesmo formato).
ARQUIVO_CACHE_GENEROS_LEGADO = "data/cache_generos_lastfm.json"
ARQUIVO_LISTA_GENEROS = "data/generos_musicbrainz.json"
_cache_generos = {}  # nome em minúsculas -> (generos, timestamp)
_cache_generos_carregado_de = None
_cache_chart = {}  # limite -> (faixas, timestamp)
_cache_info_faixa = {}  # "artista::titulo" -> (info, timestamp)
_cache_id_artista = {}  # nome normalizado -> id do Deezer (ou None)
_lista_generos = None



class _Ritmo:
    """Espaça os pedidos a uma fonte, entre todas as threads."""

    def __init__(self, intervalo):
        self.intervalo = intervalo
        self._trava = threading.Lock()
        self._ultimo = 0.0

    def esperar(self):
        with self._trava:
            espera = self._ultimo + self.intervalo - time.monotonic()
            if espera > 0:
                time.sleep(espera)
            self._ultimo = time.monotonic()


_ritmo_musicbrainz = _Ritmo(1.1)  # o MusicBrainz aceita 1 pedido por segundo
_ritmo_deezer = _Ritmo(0.12)  # o Deezer aceita 50 pedidos a cada 5 s


def _normalizar(texto):
    texto = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "", texto)


def _limpar_titulo(titulo):
    """Tira parênteses/colchetes e o trecho depois de " - " ("Ao Vivo",
    "Remastered"); usado na 2ª tentativa de `obter_info_faixa`."""
    titulo = re.sub(r"[\(\[].*?[\)\]]", " ", titulo)
    titulo = titulo.split(" - ")[0]
    return re.sub(r"\s+", " ", titulo).strip()


def _popularidade(rank):
    try:
        rank = int(rank)
    except (TypeError, ValueError):
        return None
    if rank <= 0:
        return None
    return round(min(100.0, rank / _RANK_TETO * 100))


def _pedir(url, params, fonte):
    try:
        resposta = requests.get(url, params=params, headers=_CABECALHOS, timeout=_TIMEOUT)
        resposta.raise_for_status()
        dados = resposta.json()
    except Exception as e:
        raise ProvedorIndisponivel(f"falha na chamada ao {fonte}: {e}")
    if isinstance(dados, dict) and isinstance(dados.get("error"), dict):
        raise ProvedorIndisponivel(f"{fonte} respondeu erro: {dados['error'].get('message', dados['error'])}")
    return dados


def _deezer(caminho, **params):
    _ritmo_deezer.esperar()
    return _pedir(_DEEZER + caminho, params, "Deezer")


def _musicbrainz(caminho, **params):
    _ritmo_musicbrainz.esperar()
    return _pedir(_MUSICBRAINZ + caminho, {**params, "fmt": "json"}, "MusicBrainz")


def _listenbrainz(caminho, **params):
    return _pedir(_LISTENBRAINZ + caminho, params, "ListenBrainz")


# ------------------------------------------------------------------ gêneros

def _carregar_cache_generos():
    """Lê o disco uma vez por arquivo (o legado do Last.fm primeiro, como
    ponto de partida); o que já está em memória e é mais novo continua."""
    global _cache_generos_carregado_de
    if _cache_generos_carregado_de == ARQUIVO_CACHE_GENEROS:
        return
    _cache_generos_carregado_de = ARQUIVO_CACHE_GENEROS
    for arquivo in (ARQUIVO_CACHE_GENEROS_LEGADO, ARQUIVO_CACHE_GENEROS):
        try:
            gravado = armazenamento.carregar(arquivo, dict)
            for chave, (generos, momento) in gravado.items():
                atual = _cache_generos.get(chave)
                if atual is None or atual[1] < momento:
                    _cache_generos[chave] = (generos, momento)
        except Exception as e:
            log.warning("Cache de gêneros em disco ignorado (%s): %s", arquivo, e)


def _salvar_cache_generos():
    try:
        armazenamento.salvar(ARQUIVO_CACHE_GENEROS, {chave: list(valor) for chave, valor in _cache_generos.items()})
    except Exception as e:
        log.error("Não consegui gravar o cache de gêneros: %s", e)


def _generos_conhecidos():
    """Lista oficial de gêneros do MusicBrainz (~2.200 nomes), guardada em
    disco por 30 dias. Separa gênero ("post-grunge") de tag solta
    ("american", "seen live")."""
    global _lista_generos
    if _lista_generos is not None:
        return _lista_generos
    gravado = armazenamento.carregar(ARQUIVO_LISTA_GENEROS, dict)
    if gravado.get("generos") and time.time() - gravado.get("em", 0) < _TTL_LISTA_GENEROS_SEGUNDOS:
        _lista_generos = set(gravado["generos"])
        return _lista_generos
    _ritmo_musicbrainz.esperar()
    try:
        resposta = requests.get(_MUSICBRAINZ + "/genre/all", params={"fmt": "txt"}, headers=_CABECALHOS, timeout=_TIMEOUT)
        resposta.raise_for_status()
        nomes = sorted({linha.strip().lower() for linha in resposta.text.splitlines() if linha.strip()})
    except Exception as e:
        if gravado.get("generos"):
            _lista_generos = set(gravado["generos"])  # vencida, mas melhor que nada
            return _lista_generos
        raise ProvedorIndisponivel(f"falha ao baixar a lista de gêneros do MusicBrainz: {e}")
    armazenamento.salvar(ARQUIVO_LISTA_GENEROS, {"em": time.time(), "generos": nomes})
    _lista_generos = set(nomes)
    return _lista_generos


def _buscar_generos_musicbrainz(nome):
    """Até 5 gêneros do artista, do mais votado ao menos votado."""
    conhecidos = _generos_conhecidos()
    dados = _musicbrainz("/artist", query=f'artist:"{nome}"', limit=3)
    alvo = _normalizar(nome)
    for artista in dados.get("artists", []):
        if int(artista.get("score", 0)) < 90:
            continue
        nomes = {_normalizar(artista.get("name"))} | {_normalizar(a.get("name")) for a in artista.get("aliases", [])}
        if alvo not in nomes:
            continue
        tags = sorted(artista.get("tags", []), key=lambda t: -int(t.get("count", 0)))
        return [t["name"].lower() for t in tags if t.get("name", "").lower() in conhecidos][:5]
    return []


def resolver_generos(nomes_artistas, maximo_novos=_MAX_ARTISTAS_PARA_RESOLVER_GENERO, prazo=None, faltaram=None):
    """`{nome.lower(): [generos]}`. Cache em disco; falha de rede não entra
    no cache e, havendo gênero antigo, usa ele (0.6.1). `maximo_novos`:
    quantos artistas sem cache válido podem ir ao MusicBrainz nesta chamada
    (1 s cada); os que passarem disso voltam sem gênero desta vez. `prazo`
    (segundos): depois dele, nenhum artista novo vai ao MusicBrainz; os nomes
    que ficaram de fora entram na lista `faltaram`, se ela for passada."""
    nomes_unicos = list(dict.fromkeys(n for n in nomes_artistas if n))[:_MAX_ARTISTAS_PARA_RESOLVER_GENERO]
    _carregar_cache_generos()
    agora = time.time()
    limite_tempo = time.monotonic() + prazo if prazo is not None else None
    generos = {}
    novos = 0
    resolveu_algum = False
    for nome in nomes_unicos:
        chave = nome.lower()
        em_cache = _cache_generos.get(chave)
        if em_cache is not None and (agora - em_cache[1]) < _TTL_GENERO_SEGUNDOS:
            generos[chave] = em_cache[0]
            continue
        if novos >= maximo_novos or (limite_tempo is not None and time.monotonic() >= limite_tempo):
            generos[chave] = em_cache[0] if em_cache is not None else []
            if faltaram is not None:
                faltaram.append(nome)
            continue
        novos += 1
        try:
            lista = _buscar_generos_musicbrainz(nome)
        except ProvedorIndisponivel:
            generos[chave] = em_cache[0] if em_cache is not None else []
            continue
        generos[chave] = lista
        _cache_generos[chave] = (lista, agora)
        resolveu_algum = True
    if resolveu_algum:
        _salvar_cache_generos()
    return generos


_em_segundo_plano = set()  # artistas (minúsculas) já numa thread de fundo
_trava_segundo_plano = threading.Lock()


def resolver_generos_em_segundo_plano(nomes_artistas):
    """Resolve numa thread o que ficou de fora do prazo, para a próxima
    chamada já achar no cache. Artista já em andamento não entra de novo."""
    with _trava_segundo_plano:
        pendentes = [n for n in dict.fromkeys(nomes_artistas) if n and n.lower() not in _em_segundo_plano]
        _em_segundo_plano.update(n.lower() for n in pendentes)
    if not pendentes:
        return

    def trabalho():
        try:
            resolver_generos(pendentes)
        except Exception:
            log.exception("Gêneros em segundo plano falharam")
        finally:
            with _trava_segundo_plano:
                _em_segundo_plano.difference_update(n.lower() for n in pendentes)

    threading.Thread(target=trabalho, name="generos-fundo", daemon=True).start()


# ------------------------------------------------------------------ histórico (ListenBrainz)

# Período do Last.fm (nome mantido na interface) -> `range` do ListenBrainz.
_PERIODOS_LISTENBRAINZ = {
    "7day": "week", "1month": "month", "3month": "quarter", "6month": "half_yearly",
    "12month": "year", "overall": "all_time",
}


def _usuario_listenbrainz():
    return (os.environ.get("LISTENBRAINZ_USERNAME") or "").strip()


def _estatistica_listenbrainz(tipo, limite, periodo):
    """`payload` de `/stats/user/<usuario>/<tipo>`. Sem usuário, conta
    privada ou estatística ainda não calculada (204) vira
    `ProvedorIndisponivel` com o motivo."""
    usuario = _usuario_listenbrainz()
    if not usuario:
        raise ProvedorIndisponivel("histórico de escuta indisponível: falta LISTENBRAINZ_USERNAME no .env do ECHO")
    try:
        resposta = requests.get(
            f"{_LISTENBRAINZ}/stats/user/{usuario}/{tipo}",
            params={"count": limite, "range": _PERIODOS_LISTENBRAINZ.get(periodo, "year")},
            headers=_CABECALHOS, timeout=_TIMEOUT,
        )
    except Exception as e:
        raise ProvedorIndisponivel(f"falha na chamada ao ListenBrainz: {e}")
    if resposta.status_code == 204:
        raise ProvedorIndisponivel("o ListenBrainz ainda não calculou as estatísticas desse usuário")
    if resposta.status_code == 404:
        raise ProvedorIndisponivel(f"usuário '{usuario}' não existe no ListenBrainz")
    try:
        resposta.raise_for_status()
        return resposta.json().get("payload") or {}
    except Exception as e:
        raise ProvedorIndisponivel(f"falha na chamada ao ListenBrainz: {e}")


def _faixa_listenbrainz(titulo, artista, album, fonte):
    return {
        "titulo": titulo, "artista": artista, "album": album, "duracao": None, "data_lancamento": None,
        "popularidade": None, "generos": [], "url": None, "fonte": fonte,
    }


# ------------------------------------------------------------------ provedor

class ProvedorDeezer(ProvedorMusical):
    def esta_configurado(self):
        return True  # nenhuma das três fontes pede chave

    def tem_username_vinculado(self):
        return bool(_usuario_listenbrainz())

    @staticmethod
    def _normalizar_faixa(faixa, generos_por_artista, fonte):
        artista = (faixa.get("artist") or {}).get("name") or "Desconhecido"
        return {
            "titulo": faixa.get("title") or "?",
            "artista": artista,
            "album": (faixa.get("album") or {}).get("title"),
            "duracao": faixa.get("duration") or None,
            "data_lancamento": None,
            "popularidade": _popularidade(faixa.get("rank")),
            "generos": generos_por_artista.get(artista.lower(), []),
            "url": faixa.get("link"),
            "fonte": fonte,
        }

    def _normalizar_lista(self, faixas, fonte, resolver=True):
        nomes = [(f.get("artist") or {}).get("name") for f in faixas]
        generos = resolver_generos(nomes, _MAX_GENEROS_NOVOS_POR_CHAMADA) if resolver else {}
        return [self._normalizar_faixa(f, generos, fonte) for f in faixas]

    def _id_artista(self, nome):
        chave = _normalizar(nome)
        if chave in _cache_id_artista:
            return _cache_id_artista[chave]
        resultados = _deezer("/search/artist", q=nome, limit=5).get("data", [])
        escolhido = next((a for a in resultados if _normalizar(a.get("name")) == chave), None)
        _cache_id_artista[chave] = escolhido["id"] if escolhido else None
        return _cache_id_artista[chave]

    def buscar_faixa(self, query, resolver_generos=True):
        """`resolver_generos=False` pula o MusicBrainz (busca da versão
        oficial em `core/versoes.py`, que só usa 1 resultado)."""
        faixas = _deezer("/search", q=query, limit=20).get("data", [])
        return self._normalizar_lista(faixas, "busca", resolver_generos)

    def obter_faixas_do_artista(self, nome, limite=10):
        id_artista = self._id_artista(nome)
        if not id_artista:
            return []
        faixas = _deezer(f"/artist/{id_artista}/top", limit=limite).get("data", [])
        return self._normalizar_lista(faixas, "artista_favorito")

    def obter_artistas_similares(self, nome, limite=10):
        """Artistas relacionados do Deezer, mais parecido primeiro."""
        id_artista = self._id_artista(nome)
        if not id_artista:
            return []
        relacionados = _deezer(f"/artist/{id_artista}/related", limit=limite).get("data", [])
        return [a["name"] for a in relacionados if a.get("name")][:limite]

    def obter_faixas_por_tag(self, tag, limite=10):
        """Rádio por tag do ListenBrainz (faixas de popularidade média a
        alta com essa tag) e os nomes em lote. O gênero é a própria tag."""
        sorteio = _listenbrainz("/lb-radio/tags", tag=tag, operator="or", pop_begin=30, pop_end=100, count=limite * 2)
        mbids = [item["recording_mbid"] for item in sorteio if isinstance(item, dict) and item.get("recording_mbid")]
        if not mbids:
            return []
        metadados = _listenbrainz("/metadata/recording/", recording_mbids=",".join(mbids), inc="artist")
        resultado = []
        for mbid in mbids:
            dados = metadados.get(mbid) or {}
            titulo = (dados.get("recording") or {}).get("name")
            artista = (dados.get("artist") or {}).get("name")
            if not titulo or not artista:
                continue
            resultado.append({
                "titulo": titulo, "artista": artista, "album": None, "duracao": None, "data_lancamento": None,
                "popularidade": None, "generos": [tag.lower()],
                "url": f"https://musicbrainz.org/recording/{mbid}", "fonte": "tag",
            })
            if len(resultado) >= limite:
                break
        return resultado

    def obter_lancamentos_novos(self, limite=20):
        """Chart global: a playlist "Top Mundo" do Deezer, atualizada todo
        dia. Aproximação de "relevância atual", como era o chart do Last.fm."""
        agora = time.time()
        em_cache = _cache_chart.get(limite)
        if em_cache is not None and (agora - em_cache[1]) < _TTL_CHART_SEGUNDOS:
            return em_cache[0]
        faixas = _deezer(f"/playlist/{PLAYLIST_TOP_MUNDO}/tracks", limit=min(limite, 50)).get("data", [])
        resultado = self._normalizar_lista(faixas, "em_alta")
        _cache_chart[limite] = (resultado, agora)
        return resultado

    def obter_faixas_em_alta(self, limite=20):
        raise ProvedorIndisponivel("use obter_lancamentos_novos (mesma fonte, o chart global do Deezer)")

    def obter_reproduzidas_recentemente(self, limite=20):
        usuario = _usuario_listenbrainz()
        if not usuario:
            raise ProvedorIndisponivel("histórico de escuta indisponível: falta LISTENBRAINZ_USERNAME no .env do ECHO")
        escutas = (_listenbrainz(f"/user/{usuario}/listens", count=limite).get("payload") or {}).get("listens", [])
        faixas = []
        for escuta in escutas:
            meta = escuta.get("track_metadata") or {}
            if meta.get("track_name") and meta.get("artist_name"):
                faixas.append(_faixa_listenbrainz(meta["track_name"], meta["artist_name"], meta.get("release_name"),
                                                  "historico"))
        return faixas

    def obter_top_faixas_usuario(self, limite=20, periodo="12month"):
        gravacoes = _estatistica_listenbrainz("recordings", limite, periodo).get("recordings", [])
        return [_faixa_listenbrainz(g["track_name"], g["artist_name"], g.get("release_name"), "historico")
                for g in gravacoes if g.get("track_name") and g.get("artist_name")]

    def obter_top_artistas_usuario(self, limite=20, periodo="12month"):
        """`{"nome", "rank", "generos"}`, mais ouvido primeiro (formato de
        `perfil.importar_favoritos_do_historico`)."""
        nomes = [a["artist_name"] for a in _estatistica_listenbrainz("artists", limite, periodo).get("artists", [])
                 if a.get("artist_name")]
        generos = resolver_generos(nomes)
        return [{"nome": nome, "rank": posicao, "generos": generos.get(nome.lower(), [])}
                for posicao, nome in enumerate(nomes, start=1)]

    def criar_playlist(self, nome, descricao=""):
        raise ProvedorIndisponivel("o provedor não gerencia playlists")

    def adicionar_faixa_playlist(self, playlist_id, track_id):
        raise ProvedorIndisponivel("o provedor não gerencia playlists")

    def tocar_faixa(self, track_id):
        raise ProvedorIndisponivel("o provedor não toca música (quem toca é o ERIS ou o SIREN)")

    def resolver_generos(self, nomes_artistas, prazo=None, faltaram=None):
        return resolver_generos(nomes_artistas, prazo=prazo, faltaram=faltaram)

    def _buscar_info(self, artista, titulo):
        """Busca avançada primeiro; ela às vezes não acha faixa conhecida
        ("Staind - Outside"), então tenta a busca livre, que exige também o
        título batendo."""
        alvo = _normalizar(artista)
        alvo_titulo = _normalizar(titulo)

        def mesmo_artista(faixa):
            nome = _normalizar((faixa.get("artist") or {}).get("name"))
            return bool(nome) and (nome == alvo or alvo in nome or nome in alvo)

        resultados = _deezer("/search", q=f'artist:"{artista}" track:"{titulo}"', limit=5).get("data", [])
        faixa = next((f for f in resultados if mesmo_artista(f)), None)
        if faixa is not None or not alvo_titulo:
            return faixa
        resultados = _deezer("/search", q=f"{artista} {titulo}", limit=10).get("data", [])
        return next((f for f in resultados
                     if mesmo_artista(f) and _normalizar(_limpar_titulo(f.get("title") or "")) == alvo_titulo), None)

    def obter_info_faixa(self, artista, titulo):
        """Álbum e duração (segundos) da faixa, com 2ª tentativa pelo título
        limpo. Cache em memória de 30 dias, inclusive quando não acha."""
        chave = f"{artista.strip().lower()}::{titulo.strip().lower()}"
        agora = time.time()
        em_cache = _cache_info_faixa.get(chave)
        if em_cache is not None and (agora - em_cache[1]) < _TTL_INFO_FAIXA_SEGUNDOS:
            return em_cache[0]
        faixa = self._buscar_info(artista, titulo)
        titulo_limpo = _limpar_titulo(titulo)
        if faixa is None and titulo_limpo and titulo_limpo.lower() != titulo.strip().lower():
            faixa = self._buscar_info(artista, titulo_limpo)
        info = {
            "album": ((faixa or {}).get("album") or {}).get("title"),
            "duracao": (faixa or {}).get("duration") or None,
        }
        _cache_info_faixa[chave] = (info, agora)
        return info
