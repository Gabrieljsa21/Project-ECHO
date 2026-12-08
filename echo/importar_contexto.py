# -*- coding: utf-8 -*-
"""Preenche o contexto por hora (`core/contexto.py`) com o histórico do SIREN,
que guarda a hora de cada escuta (`data/historico_local.jsonl` dele).

    python -m echo.importar_contexto <historico_local.jsonl> --discord-user-id <id>

Refaz do zero as contagens dessa pessoa: rodar de novo não soma em dobro.
Escuta sem hora (`sem_hora`) e escuta com menos de 30 s ficam de fora; sem o
campo `segundos` (escutas antigas), conta como ouvida. O gênero vem do cache
do ECHO e, para artista novo, do MusicBrainz (1 pedido por segundo). Rodar com
o ECHO parado, porque o processo dele também grava `data/contexto.json`."""
import argparse
import json
import logging
from datetime import datetime

from echo.core import armazenamento
from echo.core import contexto as contexto_mod
from echo.providers import obter_provedor

log = logging.getLogger(__name__)

SEGUNDOS_MINIMOS = 30
LOTE_ARTISTAS = 50  # `resolver_generos` atende até 50 nomes por chamada


def ler_escutas(caminho):
    """`[(momento, artista)]` das escutas com hora e ouvidas."""
    escutas = []
    with open(caminho, encoding="utf-8") as arquivo:
        for linha in arquivo:
            linha = linha.strip()
            if not linha:
                continue
            try:
                entrada = json.loads(linha)
                momento = datetime.fromisoformat(entrada["tocado_em"])
            except (ValueError, KeyError, TypeError):
                continue
            segundos = entrada.get("segundos")
            if entrada.get("sem_hora") or not entrada.get("artista") or (segundos is not None and segundos < SEGUNDOS_MINIMOS):
                continue
            escutas.append((momento, entrada["artista"]))
    return escutas


def importar(caminho, discord_user_id, provedor):
    escutas = ler_escutas(caminho)
    artistas = list(dict.fromkeys(artista for _, artista in escutas))
    generos = {}
    for inicio in range(0, len(artistas), LOTE_ARTISTAS):
        generos.update(provedor.resolver_generos(artistas[inicio:inicio + LOTE_ARTISTAS]))
        log.info("Gêneros: %d de %d artistas", min(inicio + LOTE_ARTISTAS, len(artistas)), len(artistas))
    with armazenamento.LOCK:
        todos = armazenamento.carregar(contexto_mod.ARQUIVO_CONTEXTO, dict)
        todos.pop(str(discord_user_id), None)
        contexto_mod.somar_escutas(todos, discord_user_id,
                                   [(momento, generos.get(artista.strip().lower(), [])) for momento, artista in escutas])
        armazenamento.salvar(contexto_mod.ARQUIVO_CONTEXTO, todos)
    contadas = sum(c.get("_escutas", 0) for c in todos.get(str(discord_user_id), {}).values())
    log.info("Contexto importado: %d escutas com hora, %d com gênero", len(escutas), contadas)
    return {"escutas": len(escutas), "com_genero": contadas, "artistas": len(artistas)}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("caminho")
    parser.add_argument("--discord-user-id", required=True)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    print(importar(args.caminho, args.discord_user_id, obter_provedor()))


if __name__ == "__main__":
    main()
