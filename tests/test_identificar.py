# -*- coding: utf-8 -*-
import numpy

from echo.core import identificar as identificar_mod

RESPOSTA_SHAZAM = {
    "track": {
        "title": "Lumière à l'aube",
        "subtitle": "Lorien Testard",
        "url": "https://www.shazam.com/track/1",
        "images": {"coverart": "https://img/capa.jpg"},
        "sections": [{"metadata": [{"title": "Album", "text": "Clair Obscur"}, {"title": "Released", "text": "2025"}]}],
    }
}


def _som(volume):
    return numpy.full((1000, 2), volume, dtype=numpy.float32)


def test_extrair_faixa_completa():
    faixa = identificar_mod.extrair_faixa(RESPOSTA_SHAZAM)
    assert faixa == {
        "titulo": "Lumière à l'aube", "artista": "Lorien Testard", "album": "Clair Obscur",
        "ano": "2025", "capa": "https://img/capa.jpg", "link": "https://www.shazam.com/track/1",
    }


def test_extrair_faixa_sem_reconhecimento():
    assert identificar_mod.extrair_faixa({"matches": []}) is None
    assert identificar_mod.extrair_faixa(None) is None


def test_capturar_escolhe_a_saida_mais_alta(monkeypatch):
    monkeypatch.setattr(identificar_mod, "_gravar_saidas", lambda s: [("cabo", _som(0.0)), ("fone", _som(0.3))])
    mono, nome, volume = identificar_mod.capturar(1)
    assert nome == "fone" and mono.ndim == 1 and volume > 0.2


def test_silencio_nao_chama_o_shazam(monkeypatch):
    monkeypatch.setattr(identificar_mod, "_gravar_saidas", lambda s: [("fone", _som(0.0))])
    monkeypatch.setattr(identificar_mod, "reconhecer", lambda w: (_ for _ in ()).throw(AssertionError))
    assert identificar_mod.identificar(5) == {"faixa": None, "motivo": "silencio"}


def test_sem_saida_de_som(monkeypatch):
    monkeypatch.setattr(identificar_mod, "_gravar_saidas", lambda s: [])
    assert identificar_mod.identificar(5)["motivo"] == "sem_saida"


def test_tenta_de_novo_quando_nao_reconhece(monkeypatch):
    respostas = iter([{"matches": []}, RESPOSTA_SHAZAM])
    monkeypatch.setattr(identificar_mod, "_gravar_saidas", lambda s: [("fone", _som(0.3))])
    monkeypatch.setattr(identificar_mod, "reconhecer", lambda w: next(respostas))
    resultado = identificar_mod.identificar(5)
    assert resultado["faixa"]["artista"] == "Lorien Testard" and resultado["motivo"] is None


def test_erro_do_shazam_vira_motivo(monkeypatch):
    def falhar(_wav):
        raise TimeoutError
    monkeypatch.setattr(identificar_mod, "_gravar_saidas", lambda s: [("fone", _som(0.3))])
    monkeypatch.setattr(identificar_mod, "reconhecer", falhar)
    assert identificar_mod.identificar(5) == {"faixa": None, "motivo": "erro_shazam"}


def test_segundos_ficam_no_intervalo(monkeypatch):
    pedidos = []
    monkeypatch.setattr(identificar_mod, "_gravar_saidas", lambda s: pedidos.append(s) or [])
    identificar_mod.identificar(999)
    identificar_mod.identificar(0)
    assert pedidos == [identificar_mod.SEGUNDOS_MAXIMO, 3]


def test_para_wav_gera_cabecalho_riff():
    assert identificar_mod.para_wav(numpy.zeros(100, dtype=numpy.float32))[:4] == b"RIFF"
