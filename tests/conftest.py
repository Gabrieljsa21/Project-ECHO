# -*- coding: utf-8 -*-
"""Redireciona os arquivos de persistência (perfil/histórico/estado do radar) pra um
diretório temporário em TODO teste - sem isso, os testes leriam/escreveriam em
cima de `data/` de verdade (estado real do usuário, se algum dia rodar numa máquina
com o ECHO já em uso)."""
import pytest

from echo.core import perfil as perfil_mod
from echo.core import historico as historico_mod
from echo.core import radar as radar_mod
from echo.core import pool as pool_mod
from echo.core import artistas as artistas_mod
from echo.core import contexto as contexto_mod
from echo.core import descobertas as descobertas_mod
from echo.providers import deezer as deezer_mod


@pytest.fixture(autouse=True)
def isolar_persistencia(tmp_path, monkeypatch):
    monkeypatch.setattr(perfil_mod, "ARQUIVO_PERFIL", str(tmp_path / "perfil.json"))
    monkeypatch.setattr(historico_mod, "ARQUIVO_HISTORICO", str(tmp_path / "historico.json"))
    monkeypatch.setattr(historico_mod, "ARQUIVO_EVENTOS_ESCUTA", str(tmp_path / "eventos_escuta.json"))
    monkeypatch.setattr(radar_mod, "ARQUIVO_ESTADO_RADAR", str(tmp_path / "radar_estado.json"))
    monkeypatch.setattr(pool_mod, "ARQUIVO_POOL", str(tmp_path / "pool_musical.json"))
    monkeypatch.setattr(artistas_mod, "ARQUIVO_ARTISTAS", str(tmp_path / "artistas.json"))
    monkeypatch.setattr(contexto_mod, "ARQUIVO_CONTEXTO", str(tmp_path / "contexto.json"))
    monkeypatch.setattr(descobertas_mod, "ARQUIVO_DESCOBERTAS", str(tmp_path / "descobertas.json"))
    monkeypatch.setattr(deezer_mod, "ARQUIVO_CACHE_GENEROS", str(tmp_path / "cache_generos.json"))
    monkeypatch.setattr(deezer_mod, "ARQUIVO_CACHE_GENEROS_LEGADO", str(tmp_path / "cache_generos_lastfm.json"))
    monkeypatch.setattr(deezer_mod, "ARQUIVO_LISTA_GENEROS", str(tmp_path / "generos_musicbrainz.json"))
    monkeypatch.setattr(deezer_mod, "_cache_generos", {})
    monkeypatch.setattr(deezer_mod, "_cache_generos_carregado_de", None)
    monkeypatch.setattr(deezer_mod, "_lista_generos", {"rock", "alternative rock", "post-grunge"})

    def _sem_rede(url, params, fonte):
        raise deezer_mod.ProvedorIndisponivel(f"{fonte}: sem rede nos testes")
    monkeypatch.setattr(deezer_mod, "_pedir", _sem_rede)
    yield
