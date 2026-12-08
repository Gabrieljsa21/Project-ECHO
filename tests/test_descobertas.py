# -*- coding: utf-8 -*-
from datetime import date

import pytest

from echo.core import descobertas as descobertas_mod
from echo.core import historico as historico_mod
from echo.core import perfil as perfil_mod
from echo.providers import ProvedorIndisponivel

USUARIO = "111111"
SEGUNDA = date(2026, 12, 7)


def _faixa(titulo, artista, generos=("rock",), popularidade=40):
    return {"titulo": titulo, "artista": artista, "generos": list(generos), "popularidade": popularidade}


class _Provedor:
    def __init__(self, similares=None, faixas=None, por_tag=None, falhar=False):
        self.similares = similares or {}
        self.faixas = faixas or {}
        self.por_tag = por_tag or {}
        self.falhar = falhar
        self.chamadas = 0

    def obter_artistas_similares(self, nome, limite=10):
        self.chamadas += 1
        if self.falhar:
            raise ProvedorIndisponivel("fora do ar")
        return self.similares.get(nome, [])[:limite]

    def obter_faixas_do_artista(self, nome, limite=10):
        return self.faixas.get(nome, [])[:limite]

    def obter_faixas_por_tag(self, tag, limite=10):
        if self.falhar:
            raise ProvedorIndisponivel("fora do ar")
        return self.por_tag.get(tag, [])[:limite]


def _perfil_rock():
    perfil_mod.adicionar_artista_favorito(USUARIO, "Foo Fighters", genero="rock")


def _provedor_padrao():
    return _Provedor(
        similares={"Foo Fighters": ["Nirvana", "Foo Fighters Tribute", "Royal Blood"]},
        faixas={
            "Nirvana": [_faixa("Lithium", "Nirvana"), _faixa("Breed", "Nirvana")],
            "Royal Blood": [_faixa("Figure It Out", "Royal Blood")],
        },
        por_tag={"rock": [_faixa("Everlong", "Foo Fighters"), _faixa("Sit Down", "Band Nova")]},
    )


def test_semana_iso():
    assert descobertas_mod.semana_atual(date(2026, 12, 8)) == "2026-W50"
    assert descobertas_mod.semana_atual(date(2027, 1, 1)) == "2026-W53"


def test_so_artistas_desconhecidos_e_um_por_artista():
    _perfil_rock()
    resultado = descobertas_mod.obter_descobertas(USUARIO, _provedor_padrao(), hoje=SEGUNDA)
    artistas = [f["artista"] for f in resultado["faixas"]]
    assert resultado["nova"] is True
    assert "Foo Fighters" not in artistas
    assert sorted(artistas) == ["Band Nova", "Nirvana", "Royal Blood"]


def test_artista_ja_ouvido_fica_de_fora():
    _perfil_rock()
    historico_mod.registrar_evento_escuta(USUARIO, "Smells", "nirvana", 1.0, False)
    resultado = descobertas_mod.obter_descobertas(USUARIO, _provedor_padrao(), hoje=SEGUNDA)
    assert "Nirvana" not in [f["artista"] for f in resultado["faixas"]]


def test_mesma_semana_reaproveita_sem_ir_ao_provedor():
    _perfil_rock()
    descobertas_mod.obter_descobertas(USUARIO, _provedor_padrao(), hoje=SEGUNDA)
    provedor = _provedor_padrao()
    segunda_vez = descobertas_mod.obter_descobertas(USUARIO, provedor, hoje=date(2026, 12, 13))
    assert segunda_vez["nova"] is False
    assert provedor.chamadas == 0
    assert len(segunda_vez["faixas"]) == 3


def test_faixa_votada_sai_da_lista_da_semana():
    _perfil_rock()
    resultado = descobertas_mod.obter_descobertas(USUARIO, _provedor_padrao(), hoje=SEGUNDA)
    alvo = resultado["faixas"][0]
    historico_mod.registrar_feedback(USUARIO, historico_mod.track_id(alvo["titulo"], alvo["artista"]), "negativo")
    depois = descobertas_mod.obter_descobertas(USUARIO, _provedor_padrao(), hoje=SEGUNDA)
    assert alvo["titulo"] not in [f["titulo"] for f in depois["faixas"]]


def test_semana_nova_nao_repete_faixas():
    _perfil_rock()
    primeira = descobertas_mod.obter_descobertas(USUARIO, _provedor_padrao(), hoje=SEGUNDA)
    proxima = descobertas_mod.obter_descobertas(USUARIO, _provedor_padrao(), hoje=date(2026, 12, 14))
    assert proxima["nova"] is True
    assert [f["titulo"] for f in primeira["faixas"]] != []
    assert [f["titulo"] for f in proxima["faixas"]] == ["Breed"]


def test_provedor_fora_devolve_lista_anterior_vencida():
    _perfil_rock()
    descobertas_mod.obter_descobertas(USUARIO, _provedor_padrao(), hoje=SEGUNDA)
    resultado = descobertas_mod.obter_descobertas(USUARIO, _Provedor(falhar=True), hoje=date(2026, 12, 14))
    assert resultado["vencida"] is True
    assert resultado["semana"] == "2026-W50"
    assert len(resultado["faixas"]) == 3


def test_provedor_fora_sem_lista_anterior_e_erro_claro():
    _perfil_rock()
    with pytest.raises(ProvedorIndisponivel):
        descobertas_mod.obter_descobertas(USUARIO, _Provedor(falhar=True), hoje=SEGUNDA)


def test_pedir_responde_na_hora_e_gera_em_segundo_plano():
    _perfil_rock()
    resposta = descobertas_mod.pedir_descobertas(USUARIO, _provedor_padrao)
    assert resposta["gerando"] is True
    assert resposta["faixas"] == []
    for thread in [t for t in __import__("threading").enumerate() if t.name == "descobertas"]:
        thread.join(5)
    pronta = descobertas_mod.pedir_descobertas(USUARIO, _provedor_padrao)
    assert "gerando" not in pronta
    assert len(pronta["faixas"]) == 3


def test_pedir_com_semana_antiga_devolve_a_lista_vencida_enquanto_gera():
    _perfil_rock()
    descobertas_mod.obter_descobertas(USUARIO, _provedor_padrao(), hoje=SEGUNDA)
    resposta = descobertas_mod.pedir_descobertas(USUARIO, lambda: _Provedor(falhar=True), hoje=date(2026, 12, 14))
    assert resposta["gerando"] is True and resposta["vencida"] is True
    assert len(resposta["faixas"]) == 3
