# -*- coding: utf-8 -*-
"""Descobertas da semana (seção 11 do ECHO_SPEC, 0.9.0): uma lista de faixas de
artistas que a pessoa ainda não conhece, montada uma vez por semana ISO e
guardada até a semana virar. O ECHO só devolve a lista; quem a salva e mostra
como playlist é o cliente (o SIREN a põe em "Seus mixes").

Artista conhecido é qualquer um que já apareceu para a pessoa por escolha dela:
favorito, rejeitado, com voto (`artistas.json`) ou com escuta registrada
(`eventos_escuta.json`). As fontes são os parecidos com os artistas de que ela
gosta e as faixas dos gêneros preferidos; o ranking é o mesmo do Radar
(`recomendador.ranquear`), com no máximo uma faixa por artista.

As faixas escolhidas entram no histórico de recomendações (categoria
`descobertas`), o que as tira do Radar e das próximas semanas pelo dedup de 90
dias. Faixa que levou voto durante a semana sai da lista na leitura seguinte."""
import logging
import threading
from datetime import date

from echo.core import armazenamento
from echo.core import artistas as artistas_mod
from echo.core import historico as historico_mod
from echo.core import perfil as perfil_mod
from echo.core import pool as pool_mod
from echo.core import recomendador as recomendador_mod
from echo.core import versoes as versoes_mod
from echo.providers import ProvedorIndisponivel

log = logging.getLogger(__name__)

ARQUIVO_DESCOBERTAS = "data/descobertas.json"

QUANTIDADE = 30
MAXIMO_SEMENTES = 15
SIMILARES_POR_SEMENTE = 4
FAIXAS_POR_ARTISTA_NOVO = 3
MAXIMO_GENEROS = 6
FAIXAS_POR_GENERO = 15
SCORE_MINIMO = 0.05


def semana_atual(hoje=None):
    """"AAAA-Wnn" pela semana ISO (segunda a domingo)."""
    ano, semana, _ = (hoje or date.today()).isocalendar()
    return f"{ano}-W{semana:02d}"


def _carregar_todos():
    return armazenamento.carregar(ARQUIVO_DESCOBERTAS, dict)


def _artistas_conhecidos(discord_user_id, perfil):
    conhecidos = {a["nome"].strip().lower() for a in perfil["favorite_artists"] + perfil["disliked_artists"]}
    conhecidos |= set(artistas_mod.carregar(discord_user_id))
    conhecidos |= historico_mod.artistas_ouvidos(discord_user_id)
    conhecidos |= {e["artista"].strip().lower() for e in historico_mod.obter_aprovadas(discord_user_id)}
    return conhecidos


def _sementes(discord_user_id, perfil):
    nomes = [a["nome"] for a in perfil["favorite_artists"]] + pool_mod._sementes_das_aprovadas(discord_user_id)
    return list(dict.fromkeys(n.strip() for n in nomes if n.strip()))[:MAXIMO_SEMENTES]


def coletar_candidatos(discord_user_id, provedor, perfil, conhecidos):
    """Faixas de artistas fora de `conhecidos`: as mais tocadas dos parecidos
    com as sementes e as dos gêneros preferidos. Para cada fonte, a primeira
    falha do provedor encerra aquela fonte e segue com o que já veio."""
    candidatos = []
    vistos = set(conhecidos)
    try:
        for semente in _sementes(discord_user_id, perfil):
            for similar in provedor.obter_artistas_similares(semente, limite=SIMILARES_POR_SEMENTE):
                chave = similar.strip().lower()
                if chave in vistos:
                    continue
                vistos.add(chave)
                candidatos.extend(provedor.obter_faixas_do_artista(similar, limite=FAIXAS_POR_ARTISTA_NOVO))
    except ProvedorIndisponivel as e:
        log.warning("Descobertas: parecidos interrompidos (%s)", e)
    generos = sorted(perfil["preferred_genres"].items(), key=lambda kv: kv[1], reverse=True)
    try:
        for genero, _peso in generos[:MAXIMO_GENEROS]:
            candidatos.extend(provedor.obter_faixas_por_tag(genero, limite=FAIXAS_POR_GENERO))
    except ProvedorIndisponivel as e:
        log.warning("Descobertas: gêneros interrompidos (%s)", e)
    return [
        c for c in candidatos
        if c["artista"].strip().lower() not in conhecidos and not versoes_mod.eh_derivada(c["artista"], c["titulo"])
    ]


def selecionar(discord_user_id, candidatos, perfil, quantidade=QUANTIDADE):
    """Puro sobre os dados já carregados: ranqueia e fica com a melhor faixa
    de cada artista, até `quantidade`."""
    escolhidas, artistas_usados = [], set()
    for candidato in recomendador_mod.ranquear(discord_user_id, candidatos, perfil):
        artista = candidato["artista"].strip().lower()
        if candidato["_score"] < SCORE_MINIMO or artista in artistas_usados:
            continue
        artistas_usados.add(artista)
        escolhidas.append({k: v for k, v in candidato.items() if not k.startswith("_")} | {"categoria": candidato["_categoria"]})
        if len(escolhidas) >= quantidade:
            break
    return escolhidas


def _sem_votadas(discord_user_id, faixas):
    votadas = historico_mod.chaves_frouxas_votadas(discord_user_id)
    return [f for f in faixas if historico_mod.chave_frouxa(f["titulo"], f["artista"]) not in votadas]


def obter_descobertas(discord_user_id, provedor, forcar=False, hoje=None):
    """`{"semana", "faixas", "nova"}`. Reaproveita a lista da semana; gera uma
    nova quando a semana virou, quando não há lista ou com `forcar`. Se o
    provedor falhar sem nenhuma faixa, a lista da semana anterior volta com
    `"vencida": True` (nunca inventa faixa); sem lista anterior, a exceção sobe."""
    discord_user_id = str(discord_user_id)
    semana = semana_atual(hoje)
    guardada = _carregar_todos().get(discord_user_id)
    if guardada and guardada.get("semana") == semana and not forcar:
        return {"semana": semana, "faixas": _sem_votadas(discord_user_id, guardada["faixas"]), "nova": False}

    perfil = perfil_mod.carregar_perfil(discord_user_id)
    conhecidos = _artistas_conhecidos(discord_user_id, perfil)
    try:
        candidatos = coletar_candidatos(discord_user_id, provedor, perfil, conhecidos)
    except ProvedorIndisponivel:
        candidatos = []
    faixas = selecionar(discord_user_id, candidatos, perfil)
    if not faixas:
        if guardada:
            return {"semana": guardada.get("semana"), "faixas": _sem_votadas(discord_user_id, guardada["faixas"]),
                    "nova": False, "vencida": True}
        raise ProvedorIndisponivel("Descobertas: o provedor não trouxe nenhuma faixa nova")

    for faixa in faixas:
        historico_mod.registrar_recomendacao(discord_user_id, faixa["titulo"], faixa["artista"],
                                             reason="descobertas", category="descobertas")
    with armazenamento.LOCK:
        todos = _carregar_todos()
        todos[discord_user_id] = {"semana": semana, "gerada_em": date.today().isoformat(), "faixas": faixas}
        armazenamento.salvar(ARQUIVO_DESCOBERTAS, todos)
    log.info("Descobertas da semana %s: %d faixas de %d candidatos", semana, len(faixas), len(candidatos))
    return {"semana": semana, "faixas": faixas, "nova": True}


_gerando = set()  # discord_user_id com geração em andamento
_trava_gerando = threading.Lock()


def _gerar_em_segundo_plano(discord_user_id, obter_provedor, forcar):
    try:
        obter_descobertas(discord_user_id, obter_provedor(), forcar)
    except ProvedorIndisponivel as e:
        log.warning("Descobertas: geração falhou (%s)", e)
    except Exception:
        log.exception("Descobertas: erro na geração")
    finally:
        with _trava_gerando:
            _gerando.discard(discord_user_id)


def pedir_descobertas(discord_user_id, obter_provedor, forcar=False, hoje=None):
    """Para a rota HTTP: a geração leva uns 3 minutos (gênero de artista novo
    no MusicBrainz, 1 pedido por segundo), então roda numa thread e a resposta
    sai na hora com o que já existe, `"gerando": True` e, se for a lista de
    uma semana anterior, `"vencida": True`. O cliente pergunta de novo depois."""
    discord_user_id = str(discord_user_id)
    semana = semana_atual(hoje)
    guardada = _carregar_todos().get(discord_user_id)
    if guardada and guardada.get("semana") == semana and not forcar:
        return {"semana": semana, "faixas": _sem_votadas(discord_user_id, guardada["faixas"]), "nova": False}
    with _trava_gerando:
        if discord_user_id not in _gerando:
            _gerando.add(discord_user_id)
            threading.Thread(target=_gerar_em_segundo_plano, args=(discord_user_id, obter_provedor, forcar),
                             daemon=True, name="descobertas").start()
    resposta = {"semana": guardada.get("semana") if guardada else semana, "nova": False, "gerando": True,
                "faixas": _sem_votadas(discord_user_id, guardada["faixas"]) if guardada else []}
    if guardada and guardada.get("semana") != semana:
        resposta["vencida"] = True
    return resposta
