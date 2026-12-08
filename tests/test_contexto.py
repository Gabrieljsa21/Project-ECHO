# -*- coding: utf-8 -*-
from datetime import datetime

from echo.core import armazenamento
from echo.core import contexto as contexto_mod
from echo.core import feedback as feedback_mod
from echo.core import pool as pool_mod

USUARIO = "111111"
SEGUNDA_MANHA = datetime(2026, 12, 7, 9, 0)
SEGUNDA_NOITE = datetime(2026, 12, 7, 22, 0)
SABADO_TARDE = datetime(2026, 12, 12, 15, 0)


def _ouvir(momento, generos, vezes):
    todos = armazenamento.carregar(contexto_mod.ARQUIVO_CONTEXTO, dict)
    contexto_mod.somar_escutas(todos, USUARIO, [(momento, generos)] * vezes)
    armazenamento.salvar(contexto_mod.ARQUIVO_CONTEXTO, todos, cache=True)


def test_periodos():
    assert contexto_mod.periodo(datetime(2026, 12, 7, 5, 59)) == "madrugada_util"
    assert contexto_mod.periodo(SEGUNDA_MANHA) == "manha_util"
    assert contexto_mod.periodo(datetime(2026, 12, 7, 12, 0)) == "tarde_util"
    assert contexto_mod.periodo(SEGUNDA_NOITE) == "noite_util"
    assert contexto_mod.periodo(SABADO_TARDE) == "tarde_fds"
    assert contexto_mod.periodo(datetime(2026, 12, 13, 23, 59)) == "noite_fds"


def test_poucas_escutas_no_periodo_nao_ajustam():
    _ouvir(SEGUNDA_MANHA, ["lo-fi"], contexto_mod.MINIMO_ESCUTAS_PERIODO - 1)
    assert contexto_mod.ajustes(USUARIO, SEGUNDA_MANHA) == {}


def test_genero_tipico_do_periodo_sobe_e_o_outro_desce():
    _ouvir(SEGUNDA_MANHA, ["lo-fi"], 30)
    _ouvir(SEGUNDA_MANHA, ["metal"], 10)
    _ouvir(SEGUNDA_NOITE, ["metal"], 40)
    manha = contexto_mod.ajustes(USUARIO, SEGUNDA_MANHA)
    # lo-fi: 37,5% no total; de manhã (30 + 40 x 0,375) / (40 + 40) = 56%
    assert round(manha["lo-fi"], 2) == 0.5
    assert manha["metal"] < 0
    noite = contexto_mod.ajustes(USUARIO, SEGUNDA_NOITE)
    assert noite["metal"] > 0 and round(noite["lo-fi"], 2) == -0.5


def test_genero_raro_fica_de_fora():
    _ouvir(SEGUNDA_MANHA, ["lo-fi"], 40)
    _ouvir(SEGUNDA_MANHA, ["polka"], contexto_mod.MINIMO_ESCUTAS_GENERO - 1)
    assert "polka" not in contexto_mod.ajustes(USUARIO, SEGUNDA_MANHA)


def test_ajuste_da_faixa():
    ajustes = {"lo-fi": 0.8, "metal": -0.5, "rock": -0.2}
    assert contexto_mod.ajuste_da_faixa({"generos": ["Metal", "lo-fi"]}, ajustes) == 0.8
    assert contexto_mod.ajuste_da_faixa({"generos": ["metal", "rock"]}, ajustes) == -0.5
    assert contexto_mod.ajuste_da_faixa({"generos": ["jazz"]}, ajustes) == 0.0
    assert contexto_mod.ajuste_da_faixa({"generos": ["metal"]}, {}) == 0.0


class _Provedor:
    def resolver_generos(self, nomes, prazo=None, faltaram=None):
        return {n.lower(): ["lo-fi", "chillhop"] for n in nomes}


def test_feedback_passivo_ouvido_conta_e_pulado_cedo_nao():
    for _ in range(3):
        feedback_mod.processar_feedback_passivo(USUARIO, _Provedor(), "Faixa", "Artista", 1.0, False)
    feedback_mod.processar_feedback_passivo(USUARIO, _Provedor(), "Faixa", "Artista", 0.1, True)
    feedback_mod.processar_feedback_passivo(USUARIO, _Provedor(), "Faixa", "Artista", 0.6, True)
    usuario = armazenamento.carregar(contexto_mod.ARQUIVO_CONTEXTO, dict)[USUARIO]
    periodo = usuario[contexto_mod.periodo()]
    assert periodo["_escutas"] == 4 and periodo["lo-fi"] == 4


def test_sorteio_do_pool_puxa_para_o_genero_do_periodo(monkeypatch):
    _ouvir(SEGUNDA_MANHA, ["lo-fi"], 60)
    _ouvir(SEGUNDA_NOITE, ["metal"], 60)
    pool = [
        {"titulo": "Calma", "artista": "A", "generos": ["lo-fi"], "afinidade": 0.5},
        {"titulo": "Pesada", "artista": "B", "generos": ["metal"], "afinidade": 0.6},
    ]
    monkeypatch.setattr(pool_mod, "carregar_pool", lambda uid: pool)
    monkeypatch.setattr(pool_mod, "_acionar_reabastecimento_background", lambda *a: None)
    monkeypatch.setattr(pool_mod, "TAMANHO_TOPO_SORTEIO", 1)
    agora = {"momento": SEGUNDA_MANHA}
    original = contexto_mod.ajustes
    monkeypatch.setattr(contexto_mod, "ajustes", lambda uid, momento=None: original(uid, agora["momento"]))
    assert pool_mod.consumir_proxima(USUARIO)["titulo"] == "Calma"
    agora["momento"] = SEGUNDA_NOITE
    assert pool_mod.consumir_proxima(USUARIO)["titulo"] == "Pesada"


def test_importar_do_siren_refaz_do_zero(tmp_path):
    from echo import importar_contexto
    linhas = [
        {"titulo": "a", "artista": "Artista", "tocado_em": "2026-12-07T09:10:00", "segundos": 200},
        {"titulo": "b", "artista": "Artista", "tocado_em": "2026-12-07T09:20:00"},
        {"titulo": "c", "artista": "Artista", "tocado_em": "2026-12-07T09:30:00", "segundos": 5},
        {"titulo": "d", "artista": "Artista", "tocado_em": "2026-08-26T12:00:00", "sem_hora": True},
    ]
    caminho = tmp_path / "historico_local.jsonl"
    caminho.write_text("\n".join(__import__("json").dumps(l) for l in linhas) + "\n{quebrada", encoding="utf-8")
    for _ in range(2):
        resultado = importar_contexto.importar(str(caminho), USUARIO, _Provedor())
    assert resultado == {"escutas": 2, "com_genero": 2, "artistas": 1}
    periodo = armazenamento.carregar(contexto_mod.ARQUIVO_CONTEXTO, dict)[USUARIO]["manha_util"]
    assert periodo == {"_escutas": 2, "lo-fi": 2, "chillhop": 2}
