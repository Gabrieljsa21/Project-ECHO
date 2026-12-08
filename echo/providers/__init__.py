# -*- coding: utf-8 -*-
"""Abstração do provedor musical (seção 17 do ECHO_SPEC) - o motor de recomendação
(`core/recomendador.py`, `core/radar.py`) nunca fala com uma API de streaming
diretamente, só com essa interface. Trocar de provedor não deve exigir mudança no
ranking/Radar (princípio 7 da seção 31) - prova real disso: a implementação de
referência trocou de Spotify pra Last.fm em 2026-08-25 e de Last.fm pra Deezer
em 2026-12-06 (ver `deezer.py` e `docs/ARQUITETURA.md`)."""


class ProvedorIndisponivel(Exception):
    """Levantada quando o provedor não está configurado (sem credencial) ou a
    chamada externa falhou - nunca deve virar dado inventado, só ausência de
    candidatos (seção 27: "nunca inventar músicas, artistas, datas ou métricas
    quando o provedor não retornar informação confiável")."""


class ProvedorMusical:
    def esta_configurado(self):
        raise NotImplementedError

    def buscar_faixa(self, query, resolver_generos=True):
        raise NotImplementedError

    def obter_faixas_do_artista(self, nome, limite=10):
        raise NotImplementedError

    def obter_faixas_por_tag(self, tag, limite=10):
        raise NotImplementedError

    def obter_artistas_similares(self, nome, limite=10):
        """Nomes de artistas parecidos com `nome`, mais parecido primeiro."""
        raise ProvedorIndisponivel("não implementado neste provedor")

    def obter_lancamentos_novos(self, limite=20):
        raise NotImplementedError

    def obter_faixas_em_alta(self, limite=20):
        raise NotImplementedError

    def obter_reproduzidas_recentemente(self, limite=20):
        raise NotImplementedError

    def obter_top_faixas_usuario(self, limite=20, periodo="12month"):
        raise NotImplementedError

    def obter_top_artistas_usuario(self, limite=20, periodo="12month"):
        """`[{"nome", "rank", "generos"}]` do histórico real de escuta, mais
        ouvido primeiro."""
        raise NotImplementedError

    def criar_playlist(self, nome, descricao=""):
        raise NotImplementedError

    def adicionar_faixa_playlist(self, playlist_id, track_id):
        raise NotImplementedError

    def tocar_faixa(self, track_id):
        raise NotImplementedError

    def obter_info_faixa(self, artista, titulo):
        """`{"album", "duracao"}` (duração em segundos) - `None` nos campos que
        o provedor não souber."""
        raise ProvedorIndisponivel("não implementado neste provedor")

    def resolver_generos(self, nomes_artistas, prazo=None, faltaram=None):
        """Devolve `{nome.lower(): [generos]}` pros artistas pedidos - usado pra
        cadastro em lote de artista favorito (`core.perfil.
        adicionar_artista_favorito` chamado por fora, ver `api_bridge.py`
        `/perfil/importar_artistas`) sem a LLM precisar chutar gênero e pela
        rota `/generos`. `prazo` (segundos) e `faltaram` (lista que recebe os
        nomes que não couberam no prazo) são opcionais."""
        raise NotImplementedError


def obter_provedor():
    """Deezer + MusicBrainz + ListenBrainz, sem chave (0.7.0; antes Last.fm,
    que passou a exigir assinatura Pro). Import tardio pra evitar ciclo
    (deezer.py importa `ProvedorMusical`/`ProvedorIndisponivel` daqui)."""
    from echo.providers.deezer import ProvedorDeezer
    return ProvedorDeezer()
