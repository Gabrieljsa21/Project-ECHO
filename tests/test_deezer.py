# -*- coding: utf-8 -*-
import pytest

from echo.providers import ProvedorIndisponivel
from echo.providers import deezer as deezer_mod


def test_popularidade_vem_do_rank():
    assert deezer_mod._popularidade(772925) == 77
    assert deezer_mod._popularidade(5_000_000) == 100
    assert deezer_mod._popularidade(0) is None
    assert deezer_mod._popularidade("x") is None


def test_normaliza_faixa_do_deezer():
    faixa = {"title": "It's Been Awhile", "artist": {"name": "Staind"}, "album": {"title": "Break the Cycle"},
             "duration": 264, "rank": 772925, "link": "https://www.deezer.com/track/1"}
    resultado = deezer_mod.ProvedorDeezer._normalizar_faixa(faixa, {"staind": ["post-grunge"]}, "busca")
    assert resultado["album"] == "Break the Cycle"
    assert resultado["duracao"] == 264
    assert resultado["popularidade"] == 77
    assert resultado["generos"] == ["post-grunge"]
    assert resultado["url"] == "https://www.deezer.com/track/1"


def test_generos_so_do_artista_certo_e_so_generos(monkeypatch):
    resposta = {"artists": [
        {"name": "Staind Tribute", "score": 95, "tags": [{"name": "pop", "count": 9}]},
        {"name": "Staind", "score": 100, "tags": [
            {"name": "american", "count": 9}, {"name": "post-grunge", "count": 5}, {"name": "rock", "count": 7},
        ]},
    ]}
    monkeypatch.setattr(deezer_mod, "_musicbrainz", lambda caminho, **params: resposta)
    assert deezer_mod.resolver_generos(["Staind"]) == {"staind": ["rock", "post-grunge"]}


def test_limite_de_artistas_novos_por_chamada(monkeypatch):
    chamadas = []

    def _mb(caminho, **params):
        chamadas.append(params["query"])
        return {"artists": []}
    monkeypatch.setattr(deezer_mod, "_musicbrainz", _mb)
    resultado = deezer_mod.resolver_generos(["A", "B", "C"], maximo_novos=2)
    assert len(chamadas) == 2
    assert resultado == {"a": [], "b": [], "c": []}


def test_faixas_por_tag_pelo_listenbrainz(monkeypatch):
    def _lb(caminho, **params):
        if caminho == "/lb-radio/tags":
            return [{"recording_mbid": "m1"}, {"recording_mbid": "m2"}, {"recording_mbid": "m3"}]
        return {
            "m1": {"recording": {"name": "Spaceship"}, "artist": {"name": "Puddle of Mudd"}},
            "m2": {"recording": {}, "artist": {"name": "Sem título"}},
            "m3": {"recording": {"name": "Animals"}, "artist": {"name": "Nickelback"}},
        }
    monkeypatch.setattr(deezer_mod, "_listenbrainz", _lb)
    faixas = deezer_mod.ProvedorDeezer().obter_faixas_por_tag("Post-Grunge", limite=5)
    assert [(f["titulo"], f["artista"]) for f in faixas] == [("Spaceship", "Puddle of Mudd"), ("Animals", "Nickelback")]
    assert faixas[0]["generos"] == ["post-grunge"]


def test_info_da_faixa_tenta_titulo_limpo_e_guarda(monkeypatch):
    monkeypatch.setattr(deezer_mod, "_cache_info_faixa", {})
    consultas = []

    def _dz(caminho, **params):
        consultas.append(params["q"])
        if "Ao Vivo" in params["q"]:
            return {"data": []}
        return {"data": [{"title": "Girassol", "artist": {"name": "Ira!"}, "album": {"title": "Isso É Amor"},
                          "duration": 201}]}
    monkeypatch.setattr(deezer_mod, "_deezer", _dz)
    provedor = deezer_mod.ProvedorDeezer()
    assert provedor.obter_info_faixa("Ira!", "Girassol (Ao Vivo)") == {"album": "Isso É Amor", "duracao": 201}
    provedor.obter_info_faixa("Ira!", "Girassol (Ao Vivo)")
    assert len(consultas) == 3  # avançada, livre e título limpo; a segunda vez veio do cache


def test_similares_e_top_pelo_id_do_artista(monkeypatch):
    monkeypatch.setattr(deezer_mod, "_cache_id_artista", {})

    def _dz(caminho, **params):
        if caminho == "/search/artist":
            return {"data": [{"id": 9, "name": "Staind Cover"}, {"id": 7, "name": "Staind"}]}
        if caminho == "/artist/7/related":
            return {"data": [{"name": "Seether"}, {"name": "Cold"}]}
        if caminho == "/artist/7/top":
            return {"data": [{"title": "Outside", "artist": {"name": "Staind"}, "rank": 693665}]}
        raise AssertionError(caminho)
    monkeypatch.setattr(deezer_mod, "_deezer", _dz)
    monkeypatch.setattr(deezer_mod, "_musicbrainz", lambda caminho, **params: {"artists": []})
    provedor = deezer_mod.ProvedorDeezer()
    assert provedor.obter_artistas_similares("Staind") == ["Seether", "Cold"]
    assert provedor.obter_faixas_do_artista("Staind")[0]["titulo"] == "Outside"


def test_prazo_deixa_o_resto_de_fora(monkeypatch):
    chamadas = []

    def _mb(caminho, **params):
        chamadas.append(params["query"])
        return {"artists": []}
    monkeypatch.setattr(deezer_mod, "_musicbrainz", _mb)
    faltaram = []
    resultado = deezer_mod.resolver_generos(["A", "B"], prazo=0, faltaram=faltaram)
    assert chamadas == []
    assert resultado == {"a": [], "b": []}
    assert faltaram == ["A", "B"]


def test_historico_sem_usuario_indisponivel(monkeypatch):
    monkeypatch.delenv("LISTENBRAINZ_USERNAME", raising=False)
    provedor = deezer_mod.ProvedorDeezer()
    assert provedor.tem_username_vinculado() is False
    with pytest.raises(ProvedorIndisponivel):
        provedor.obter_top_artistas_usuario()
    with pytest.raises(ProvedorIndisponivel):
        provedor.obter_reproduzidas_recentemente()


class _Resposta:
    def __init__(self, status, dados=None):
        self.status_code = status
        self._dados = dados

    def raise_for_status(self):
        pass

    def json(self):
        return self._dados


def test_top_artistas_do_listenbrainz_com_ranking_e_genero(monkeypatch):
    monkeypatch.setenv("LISTENBRAINZ_USERNAME", "pessoa")
    pedidos = []

    def _get(url, params=None, **kw):
        pedidos.append((url, params))
        return _Resposta(200, {"payload": {"artists": [{"artist_name": "Staind"}, {"artist_name": "Seether"}]}})
    monkeypatch.setattr(deezer_mod.requests, "get", _get)
    monkeypatch.setattr(deezer_mod, "resolver_generos", lambda nomes: {"staind": ["post-grunge"]})
    provedor = deezer_mod.ProvedorDeezer()
    assert provedor.tem_username_vinculado() is True
    assert provedor.obter_top_artistas_usuario(limite=2, periodo="3month") == [
        {"nome": "Staind", "rank": 1, "generos": ["post-grunge"]},
        {"nome": "Seether", "rank": 2, "generos": []},
    ]
    assert pedidos[0][0].endswith("/stats/user/pessoa/artists")
    assert pedidos[0][1] == {"count": 2, "range": "quarter"}


def test_estatistica_ainda_nao_calculada_vira_indisponivel(monkeypatch):
    monkeypatch.setenv("LISTENBRAINZ_USERNAME", "pessoa")
    monkeypatch.setattr(deezer_mod.requests, "get", lambda *a, **kw: _Resposta(204))
    with pytest.raises(ProvedorIndisponivel, match="ainda não calculou"):
        deezer_mod.ProvedorDeezer().obter_top_faixas_usuario()


def test_escutas_recentes_do_listenbrainz(monkeypatch):
    monkeypatch.setenv("LISTENBRAINZ_USERNAME", "pessoa")
    monkeypatch.setattr(deezer_mod, "_listenbrainz", lambda caminho, **p: {"payload": {"listens": [
        {"track_metadata": {"track_name": "Outside", "artist_name": "Staind", "release_name": "Break the Cycle"}},
        {"track_metadata": {"track_name": "", "artist_name": "Sem título"}},
    ]}})
    faixas = deezer_mod.ProvedorDeezer().obter_reproduzidas_recentemente(limite=5)
    assert [(f["titulo"], f["artista"], f["album"]) for f in faixas] == [("Outside", "Staind", "Break the Cycle")]


def test_info_cai_na_busca_livre_quando_a_avancada_nao_acha(monkeypatch):
    monkeypatch.setattr(deezer_mod, "_cache_info_faixa", {})

    def _dz(caminho, **params):
        if params["q"].startswith("artist:"):
            return {"data": []}
        return {"data": [
            {"title": "Outsider", "artist": {"name": "Staind"}, "album": {"title": "Errado"}, "duration": 1},
            {"title": "Outside", "artist": {"name": "Staind"}, "album": {"title": "Break the Cycle"}, "duration": 293},
        ]}
    monkeypatch.setattr(deezer_mod, "_deezer", _dz)
    assert deezer_mod.ProvedorDeezer().obter_info_faixa("Staind", "Outside") == {"album": "Break the Cycle", "duracao": 293}
