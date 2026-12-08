# -*- coding: utf-8 -*-
""""Que música é essa?" (2026-12-04): grava alguns segundos do que está
tocando no PC e identifica a faixa pelo Shazam.

- Captura: loopback WASAPI das saídas de som (`soundcard`), nunca o
  microfone. Todas as saídas são gravadas ao mesmo tempo e vale a mais alta,
  porque a saída padrão nem sempre é a que toca (no PC do usuário a padrão é
  o VB-Cable, repassado ao fone).
- Identificação: `shazamio` (API não oficial do Shazam, sem chave). Testado
  em 2026-12-04 com trilha de jogo: acertou com volume baixo e ruído, em 1 s.
  AcoustID ficou de fora por precisar de trechos longos e limpos; AudD é pago.
- Sem trecho reconhecido, grava de novo uma vez (a música continua tocando e
  o trecho seguinte costuma ter mais melodia).

Bibliotecas importadas só na hora do uso: o ECHO sobe e os testes rodam
mesmo sem placa de som."""
import logging
import asyncio
import io
import threading
import warnings
import wave

log = logging.getLogger(__name__)

SEGUNDOS_PADRAO = 10
SEGUNDOS_MAXIMO = 20
TENTATIVAS = 2
TAXA_AMOSTRAGEM = 44100
LIMIAR_SILENCIO = 0.002  # RMS abaixo disso: nada tocando
TEMPO_LIMITE_SHAZAM = 20  # o shazamio repete sozinho e já levou 105 s num teste


def _iniciar_com():
    """O `soundcard` só inicia o COM na thread que o importou; cada pedido
    HTTP roda numa thread nova e falhava com 0x800401f0 a partir do segundo."""
    import ctypes

    ctypes.windll.ole32.CoInitializeEx(None, 0)  # COINIT_MULTITHREADED


def _gravar_saidas(segundos):
    """Grava o loopback de todas as saídas em paralelo e devolve
    `[(nome, amostras), ...]`. Saída que falhar (em uso exclusivo, sumiu)
    fica de fora."""
    import soundcard  # importar antes: a importação inicia o COM e falha se já estiver iniciado

    _iniciar_com()
    # Aviso normal do loopback quando a saída fica sem som por um instante; só enchia o log.
    warnings.filterwarnings("ignore", message="data discontinuity in recording")
    saidas = [m for m in soundcard.all_microphones(include_loopback=True) if m.isloopback]
    gravacoes = {}

    def gravar(saida):
        _iniciar_com()
        try:
            gravacoes[saida.name] = saida.record(samplerate=TAXA_AMOSTRAGEM, numframes=TAXA_AMOSTRAGEM * segundos)
        except Exception as erro:
            log.warning(f"Loopback de '{saida.name}' falhou: {erro}")

    threads = [threading.Thread(target=gravar, args=(s,), daemon=True) for s in saidas]
    for t in threads:
        t.start()
    for t in threads:
        t.join(segundos + 10)
    return list(gravacoes.items())


def _rms(amostras):
    import numpy

    return float(numpy.sqrt(numpy.mean(numpy.square(amostras)))) if len(amostras) else 0.0


def capturar(segundos=SEGUNDOS_PADRAO):
    """Devolve `(amostras_mono, nome_da_saida, rms)` da saída mais alta, ou
    `(None, None, 0.0)` sem nenhuma saída gravada."""
    gravacoes = _gravar_saidas(segundos)
    if not gravacoes:
        return None, None, 0.0
    nome, amostras = max(gravacoes, key=lambda g: _rms(g[1]))
    mono = amostras.mean(axis=1) if amostras.ndim > 1 else amostras
    return mono, nome, _rms(mono)


def para_wav(mono, taxa=TAXA_AMOSTRAGEM):
    import numpy

    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as arquivo:
        arquivo.setnchannels(1)
        arquivo.setsampwidth(2)
        arquivo.setframerate(taxa)
        arquivo.writeframes((numpy.clip(mono, -1, 1) * 32767).astype(numpy.int16).tobytes())
    return buffer.getvalue()


def reconhecer(wav_bytes):
    """Resposta crua do Shazam (dict). Roda o asyncio do shazamio na thread
    do pedido HTTP, que não tem laço de eventos próprio."""
    from shazamio import Shazam

    async def _chamar():
        return await asyncio.wait_for(Shazam().recognize(wav_bytes), TEMPO_LIMITE_SHAZAM)

    return asyncio.run(_chamar())


def extrair_faixa(resposta):
    """Resposta do Shazam -> `{titulo, artista, album, ano, capa, link}`, ou
    None quando não houve reconhecimento."""
    faixa = (resposta or {}).get("track") or {}
    titulo, artista = faixa.get("title"), faixa.get("subtitle")
    if not titulo or not artista:
        return None
    metadados = {}
    for secao in faixa.get("sections") or []:
        for item in secao.get("metadata") or []:
            metadados.setdefault(item.get("title"), item.get("text"))
    return {
        "titulo": titulo,
        "artista": artista,
        "album": metadados.get("Album"),
        "ano": metadados.get("Released"),
        "capa": (faixa.get("images") or {}).get("coverart"),
        "link": faixa.get("url"),
    }


def identificar(segundos=SEGUNDOS_PADRAO, tentativas=TENTATIVAS):
    """`{"faixa": {...} | None, "motivo": None | "sem_saida" | "silencio" |
    "nao_reconhecida" | "erro_shazam"}`."""
    segundos = max(3, min(int(segundos), SEGUNDOS_MAXIMO))
    motivo = "nao_reconhecida"
    for _ in range(tentativas):
        mono, saida, volume = capturar(segundos)
        if mono is None:
            return {"faixa": None, "motivo": "sem_saida"}
        if volume < LIMIAR_SILENCIO:
            return {"faixa": None, "motivo": "silencio"}
        try:
            faixa = extrair_faixa(reconhecer(para_wav(mono)))
        except Exception as erro:
            log.warning(f"Shazam falhou: {erro}")
            motivo = "erro_shazam"
            continue
        if faixa:
            log.info(f"Música identificada ({saida}): {faixa['artista']} - {faixa['titulo']}")
            return {"faixa": faixa, "motivo": None}
        motivo = "nao_reconhecida"
    log.info(f"Música não identificada ({motivo}).")
    return {"faixa": None, "motivo": motivo}
