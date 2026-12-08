# -*- coding: utf-8 -*-
"""Recomendação por contexto (seção 10 do ECHO_SPEC, 0.10.0): o horário das
escutas diz quais gêneros a pessoa ouve em cada período, e o ranking puxa para
eles. Contexto aqui é hora e dia da semana (decisão do usuário em 2026-12-08);
nenhum sinal externo entra.

Oito períodos: madrugada (0h a 5h), manhã (6h a 11h), tarde (12h a 17h) e
noite (18h a 23h), cada um em dia útil ou fim de semana. Cada escuta ouvida
(`/radar/feedback_passivo` sem pulo, ou com metade da faixa ou mais) soma 1 a
até três gêneros do artista no período da hora em que chegou. O ajuste de um
gênero é quanto ele pesa mais (ou menos) no período atual do que no total:
`participação no período / participação geral - 1`, limitado a [-1, 1]. A
participação no período começa com `ESCUTAS_PRIOR` escutas fictícias na
proporção geral, o que puxa gênero de pouca escuta para perto de 0 (sem isso,
com os dados reais, metade dos gêneros batia em +1 ou -1). Só vale com
`MINIMO_ESCUTAS_PERIODO` escutas no período e `MINIMO_ESCUTAS_GENERO` do
gênero no total.

As contagens ficam em `data/contexto.json`, `{discord_user_id: {período:
{"_escutas": n, gênero: contagem}}}`. `echo.importar_contexto` preenche a
partir do histórico do SIREN, que tem a hora de cada escuta."""
from datetime import datetime

from echo.core import armazenamento

ARQUIVO_CONTEXTO = "data/contexto.json"

GENEROS_POR_ESCUTA = 3
MINIMO_ESCUTAS_PERIODO = 30
MINIMO_ESCUTAS_GENERO = 20
ESCUTAS_PRIOR = 40
FRACAO_OUVIDA = 0.5

FAIXAS_DO_DIA = ((6, "madrugada"), (12, "manha"), (18, "tarde"), (24, "noite"))
_ESCUTAS = "_escutas"


def periodo(momento=None):
    """"manha_util", "noite_fds"... para `momento` (agora, se omitido)."""
    momento = momento or datetime.now()
    parte = next(nome for limite, nome in FAIXAS_DO_DIA if momento.hour < limite)
    return f"{parte}_{'fds' if momento.weekday() >= 5 else 'util'}"


def conta_como_ouvida(fracao_tocada, pulado):
    return not pulado or (fracao_tocada is not None and fracao_tocada >= FRACAO_OUVIDA)


def _carregar_todos():
    return armazenamento.carregar(ARQUIVO_CONTEXTO, dict, cache=True)


def somar_escutas(todos, discord_user_id, escutas):
    """Soma `escutas` (`[(momento, [gêneros])]`) em `todos`, sem gravar."""
    usuario = todos.setdefault(str(discord_user_id), {})
    for momento, generos in escutas:
        generos = [g.strip().lower() for g in generos if g and g.strip()][:GENEROS_POR_ESCUTA]
        if not generos:
            continue
        contagem = usuario.setdefault(periodo(momento), {})
        contagem[_ESCUTAS] = contagem.get(_ESCUTAS, 0) + 1
        for genero in generos:
            contagem[genero] = contagem.get(genero, 0) + 1


def registrar_escuta(discord_user_id, generos, momento=None):
    with armazenamento.LOCK:
        todos = _carregar_todos()
        somar_escutas(todos, discord_user_id, [(momento or datetime.now(), generos)])
        armazenamento.salvar(ARQUIVO_CONTEXTO, todos, cache=True)


def ajustes(discord_user_id, momento=None):
    """`{gênero: ajuste de -1 a 1}` do período de `momento`; `{}` enquanto
    houver poucas escutas nele."""
    with armazenamento.LOCK:
        usuario = _carregar_todos().get(str(discord_user_id), {})
        atual = usuario.get(periodo(momento), {})
        escutas_periodo = atual.get(_ESCUTAS, 0)
        if escutas_periodo < MINIMO_ESCUTAS_PERIODO:
            return {}
        total = {}
        for contagem in usuario.values():
            for genero, n in contagem.items():
                total[genero] = total.get(genero, 0) + n
    escutas_total = total.pop(_ESCUTAS, 0)
    resultado = {}
    for genero, n_total in total.items():
        if n_total < MINIMO_ESCUTAS_GENERO:
            continue
        no_geral = n_total / escutas_total
        no_periodo = (atual.get(genero, 0) + ESCUTAS_PRIOR * no_geral) / (escutas_periodo + ESCUTAS_PRIOR)
        resultado[genero] = max(-1.0, min(1.0, no_periodo / no_geral - 1))
    return resultado


def ajuste_da_faixa(candidato, ajustes_periodo):
    """O maior ajuste positivo entre os gêneros da faixa; sem nenhum positivo,
    o mais negativo. 0 se a faixa não tem gênero conhecido no contexto."""
    if not ajustes_periodo:
        return 0.0
    valores = [ajustes_periodo[g.lower()] for g in candidato.get("generos", []) if g.lower() in ajustes_periodo]
    if not valores:
        return 0.0
    return max(valores) if max(valores) > 0 else min(valores)
