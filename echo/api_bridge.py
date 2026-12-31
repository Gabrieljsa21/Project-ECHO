# -*- coding: utf-8 -*-
"""Ponte HTTP do ECHO (porta 8774) - mesmo padrão de `hestia/api_bridge.py`
(`BaseHTTPRequestHandler` simples, sem framework). Único consumidor: a GAIA
(`integrations/echo_client.py`) - ela decide QUANDO gerar o Radar (Agendador Diário
ou comando do usuário) e COMO apresentar (persona, explicação, seção 13 do
ECHO_SPEC); aqui só o ranking determinístico e a persistência.

🔥 Por pessoa (2026-08-26) - toda rota agora exige `discord_user_id` (query
pra GET, corpo pra POST) - Modo Música é social, cada pessoa tem o próprio
perfil/pool/histórico."""
import json
import logging
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from echo.core import artistas as artistas_mod
from echo.core import perfil as perfil_mod
from echo.core import radar as radar_mod
from echo.core import feedback as feedback_mod
from echo.core import historico as historico_mod
from echo.core import continuacao as continuacao_mod
from echo.core import em_alta as em_alta_mod
from echo.core import redescobertas as redescobertas_mod
from echo.core import descobertas as descobertas_mod
from echo.core import versoes as versoes_mod
from echo.core import identificar as identificar_mod
from echo.guarda_local import GuardaLocal
from echo.providers import obter_provedor, ProvedorIndisponivel

log = logging.getLogger(__name__)

LOCAL_API_HOST = "127.0.0.1"
LOCAL_API_PORT = 8774
# `/generos` vai ao MusicBrainz a 1 pedido por segundo; o SIREN espera 30 s.
# Passado o prazo, responde com o que já tem e resolve o resto em segundo plano.
PRAZO_GENEROS_SEGUNDOS = 20


def _ler_corpo_json(handler):
    try:
        tamanho = int(handler.headers.get("Content-Length", 0))
        corpo = json.loads(handler.rfile.read(tamanho)) if tamanho else {}
    except Exception:
        return {}
    return corpo if isinstance(corpo, dict) else {}


def _inteiro(valor, padrao):
    """Número inteiro vindo de fora; valor inválido vira o padrão em vez de
    derrubar o pedido."""
    try:
        return int(valor)
    except (TypeError, ValueError):
        return padrao


def _decimal(valor, padrao):
    try:
        return float(valor)
    except (TypeError, ValueError):
        return padrao


def _coletar_candidatos(provedor, perfil, limite_geral=40, max_artistas=10, max_generos=5):
    """3 fontes - senão o Radar nunca saberia de música de quem o usuário já
    gosta nem teria candidato dedicado pros gêneros preferidos, só o que o
    provedor considera "popular" globalmente:
    1. chart global (`obter_lancamentos_novos`) - alimenta compatibilidade/relevância;
    2. faixas dos artistas favoritos (`obter_faixas_do_artista`) - compatibilidade forte;
    3. faixas por gênero preferido (`obter_faixas_por_tag`) - descoberta/exploração,
       senão essas 2 categorias ficariam só com o que sobra do chart global.
    Para na primeira falha do provedor dentro de cada loop (ex.: rate limit) e
    segue com o que já tiver coletado, em vez de derrubar o Radar inteiro.
    Usado só pela geração semanal do Radar (`/radar/atual`) - `/radar/semente`
    e `/radar/proxima` consomem o pool pré-calculado, não fazem mais essa
    coleta pesada no caminho ao vivo (ver `core/continuacao.py`)."""
    candidatos = list(provedor.obter_lancamentos_novos(limite_geral))
    for artista in perfil["favorite_artists"][:max_artistas]:
        try:
            candidatos.extend(provedor.obter_faixas_do_artista(artista["nome"]))
        except ProvedorIndisponivel:
            break
    generos_ordenados = sorted(perfil["preferred_genres"].items(), key=lambda kv: kv[1], reverse=True)
    for genero, _peso in generos_ordenados[:max_generos]:
        try:
            candidatos.extend(provedor.obter_faixas_por_tag(genero))
        except ProvedorIndisponivel:
            break
    return versoes_mod.oficializar(provedor, candidatos)


class _ProvedorVazio:
    """Sem provedor configurado: `/artista` ainda devolve a nota/estado."""

    def obter_faixas_do_artista(self, nome, limite=10):
        return []


class _API(GuardaLocal, BaseHTTPRequestHandler):
    def _responder_json(self, dados, status=200):
        corpo = json.dumps(dados).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def _responder_404(self):
        self.send_response(404)
        self.end_headers()

    def _atender(self, rotear):
        """Nenhum pedido fica sem resposta (2026-11-09): falha do provedor
        não tratada pela rota vira 503 e qualquer outro erro vira 500 em
        JSON, com o rastro no log. Antes a conexão caía sem corpo. Cliente
        que desiste antes da resposta (0.7.2) vira uma linha só no log."""
        rota = f"{self.command} {self.path.partition('?')[0]}"
        try:
            rotear()
        except ConnectionError:
            log.info("Cliente fechou a conexão antes da resposta: %s", rota)
        except ProvedorIndisponivel as e:
            self._responder_json({"erro": str(e)}, status=503)
        except Exception as e:
            log.exception("Erro em %s: %s", rota, e)
            try:
                self._responder_json({"erro": f"erro interno: {e}"}, status=500)
            except Exception:
                pass

    def do_GET(self):
        self._atender(self._rotear_get)

    def do_POST(self):
        self._atender(self._rotear_post)

    def _rotear_get(self):
        caminho, _, query = self.path.partition("?")
        params = urllib.parse.parse_qs(query)
        discord_user_id = (params.get("discord_user_id") or [""])[0]

        if caminho == "/status":
            provedor = obter_provedor()
            self._responder_json({
                "provedor_configurado": provedor.esta_configurado(),
                "username_vinculado": provedor.tem_username_vinculado() if hasattr(provedor, "tem_username_vinculado") else False,
            })
        elif caminho == "/perfil":
            self._responder_json(perfil_mod.carregar_perfil(discord_user_id))
        elif caminho == "/perfil/aprovados":
            self._responder_json({"aprovadas": historico_mod.obter_aprovadas(discord_user_id)})
        elif caminho == "/perfil/desaprovados":
            self._responder_json({"desaprovadas": historico_mod.obter_desaprovadas(discord_user_id)})
        elif caminho == "/perfil/artistas":
            # Nota e estado de cada artista (regra das 5 chances, 2026-09-26).
            self._responder_json({"artistas": artistas_mod.resumo(discord_user_id)})
        elif caminho == "/artista":
            # Tela de artista do SIREN (2026-09-26) - populares + nota/estado.
            nome = (params.get("nome") or [""])[0]
            try:
                provedor = obter_provedor()
            except Exception:
                provedor = None
            self._responder_json(artistas_mod.detalhes(discord_user_id, provedor, nome) if provedor else
                                 artistas_mod.detalhes(discord_user_id, _ProvedorVazio(), nome))
        elif caminho == "/faixa/info":
            # Colunas "Álbum"/"Duração" da fila do SIREN (2026-09-26).
            artista = (params.get("artista") or [""])[0]
            titulo = (params.get("titulo") or [""])[0]
            try:
                self._responder_json(obter_provedor().obter_info_faixa(artista, titulo))
            except ProvedorIndisponivel as e:
                self._responder_json({"erro": str(e), "album": None, "duracao": None}, status=503)
        elif caminho == "/generos":
            # Slide de gênero da Retrospectiva do SIREN (0.6.0): tags do
            # MusicBrainz de cada artista, com o cache de gênero do provedor.
            # Quem passar do prazo volta com lista vazia e é resolvido em
            # segundo plano para a próxima chamada (0.7.2).
            nomes = [n.strip() for n in (params.get("artistas") or [""])[0].split("|") if n.strip()]
            try:
                faltaram = []
                generos = obter_provedor().resolver_generos(nomes, prazo=PRAZO_GENEROS_SEGUNDOS, faltaram=faltaram) if nomes else {}
                if faltaram:
                    from echo.providers.deezer import resolver_generos_em_segundo_plano
                    resolver_generos_em_segundo_plano(faltaram)
                self._responder_json({"generos": generos})
            except ProvedorIndisponivel as e:
                self._responder_json({"erro": str(e), "generos": {}}, status=503)
        elif caminho == "/perfil/voto":
            titulo = (params.get("titulo") or [""])[0]
            artista = (params.get("artista") or [""])[0]
            self._responder_json({"voto": historico_mod.obter_voto(discord_user_id, titulo, artista)})
        elif caminho == "/radar/atual":
            forcar = (params.get("forcar") or ["0"])[0] == "1"
            if not forcar and radar_mod.radar_ja_gerado_hoje(discord_user_id):
                self._responder_json({"radar": radar_mod.obter_ultimo_radar(discord_user_id), "novo": False})
                return
            try:
                provedor = obter_provedor()
                perfil = perfil_mod.carregar_perfil(discord_user_id)
                candidatos = _coletar_candidatos(provedor, perfil)
                radar = radar_mod.gerar_radar(discord_user_id, candidatos)
                self._responder_json({"radar": radar, "novo": True})
            except ProvedorIndisponivel as e:
                self._responder_json({"erro": str(e), "radar": []}, status=503)
        elif caminho == "/radar/historico":
            limite = _inteiro((params.get("limite") or [20])[0], 20)
            self._responder_json(historico_mod.obter_historico(discord_user_id, limite))
        elif caminho == "/em_alta":
            # 🔥 Seção 3.3 do ECHO_SPEC - mesma fonte do Radar (chart global),
            # apresentação dedicada sem filtrar por compatibilidade pessoal.
            try:
                provedor = obter_provedor()
                candidatos = provedor.obter_lancamentos_novos(40)
                self._responder_json({"em_alta": em_alta_mod.obter_em_alta(discord_user_id, candidatos)})
            except ProvedorIndisponivel as e:
                self._responder_json({"erro": str(e), "em_alta": []}, status=503)
        elif caminho == "/redescobertas":
            # 🔥 Seção 9 do ECHO_SPEC - só dados locais (histórico/eventos de
            # escuta), sem chamada ao provedor.
            quantidade = _inteiro((params.get("quantidade") or [1])[0], 1)
            self._responder_json({"redescobertas": redescobertas_mod.obter_redescobertas(discord_user_id, quantidade)})
        elif caminho == "/descobertas":
            # Seção 11 do ECHO_SPEC (0.9.0): lista da semana de artistas novos.
            # A geração roda em segundo plano; a resposta sai na hora.
            forcar = (params.get("forcar") or ["0"])[0] == "1"
            self._responder_json(descobertas_mod.pedir_descobertas(discord_user_id, obter_provedor, forcar))
        else:
            self._responder_404()

    def _rotear_post(self):
        caminho = self.path.partition("?")[0]
        corpo = _ler_corpo_json(self)
        discord_user_id = corpo.get("discord_user_id", "")

        if caminho == "/perfil/artista_favorito":
            self._responder_json(perfil_mod.adicionar_artista_favorito(discord_user_id, corpo.get("nome", ""), corpo.get("genero")))
        elif caminho == "/perfil/artista_rejeitado":
            self._responder_json(perfil_mod.adicionar_artista_rejeitado(discord_user_id, corpo.get("nome", "")))
        elif caminho == "/perfil/genero":
            self._responder_json(perfil_mod.definir_peso_genero(discord_user_id, corpo.get("nome", ""), _decimal(corpo.get("peso"), 0.5)))
        elif caminho == "/perfil/discovery_level":
            self._responder_json(perfil_mod.definir_discovery_level(discord_user_id, _decimal(corpo.get("valor"), 0.5)))
        elif caminho == "/radar/feedback":
            entrada = feedback_mod.processar_feedback(
                discord_user_id, corpo.get("track_id", ""), corpo.get("feedback", ""), corpo.get("genero"),
            )
            if entrada is None:
                self._responder_404()
            else:
                self._responder_json(entrada)
        elif caminho == "/radar/proxima":
            # 🔥 Continuação ao vivo (Modo Música do ERIS, 2026-08-25) - UMA
            # sugestão semeada pela faixa tocando agora, consumida do pool
            # (ver core/continuacao.py) - provedor só entra se as camadas
            # locais (pool/aprovadas) não resolverem.
            try:
                provedor = obter_provedor()
                proxima = continuacao_mod.sugerir_proxima(
                    discord_user_id, provedor, corpo.get("artista_atual", ""), corpo.get("titulo_atual", ""),
                    corpo.get("excluir", []), corpo.get("penalidades_sessao"),
                )
                self._responder_json({"proxima": proxima})
            except ProvedorIndisponivel as e:
                self._responder_json({"erro": str(e), "proxima": None}, status=503)
        elif caminho == "/radar/feedback_ao_vivo":
            # 🔥 Botões 👍/👎 do Modo Música (ERIS, 2026-08-26) - a faixa tocada ao
            # vivo pode nunca ter passado pelo Radar; cria a entrada no histórico
            # na hora e resolve o gênero sozinho (o ERIS só manda artista/título).
            try:
                provedor = obter_provedor()
                # `abrir_prova: false` (importação de votos antigos, 2026-09-26):
                # só ajusta a nota do artista, sem disparar a regra das 5 chances.
                entrada = feedback_mod.processar_feedback_ao_vivo(
                    discord_user_id, provedor, corpo.get("titulo", ""), corpo.get("artista", ""), corpo.get("feedback", ""),
                    abrir_prova=bool(corpo.get("abrir_prova", True)),
                )
                self._responder_json({"entrada": entrada})
            except ProvedorIndisponivel as e:
                self._responder_json({"erro": str(e), "entrada": None}, status=503)
        elif caminho == "/radar/remover_voto":
            # Clicar de novo no 👍/👎 já marcado (SIREN, 2026-10-12): a faixa
            # volta a não ter voto e o ajuste de gênero/nota é desfeito.
            try:
                provedor = obter_provedor()
            except ProvedorIndisponivel:
                provedor = None
            removido = feedback_mod.remover_voto_ao_vivo(discord_user_id, provedor, corpo.get("titulo", ""), corpo.get("artista", ""))
            self._responder_json({"removido": removido})
        elif caminho == "/radar/feedback_passivo":
            # 🔥 Sinal fraco/acumulativo (2026-08-26) - tempo de escuta medido
            # pelo ERIS. Provedor só entra em uso se o padrão consistente
            # exigir resolver gênero pra ajustar peso.
            try:
                provedor = obter_provedor()
                resultado = feedback_mod.processar_feedback_passivo(
                    discord_user_id, provedor, corpo.get("titulo", ""), corpo.get("artista", ""),
                    corpo.get("fracao_tocada"), bool(corpo.get("pulado")), corpo.get("momento_do_skip"),
                )
                self._responder_json(resultado)
            except ProvedorIndisponivel as e:
                self._responder_json({"erro": str(e), "ajustou_peso": False}, status=503)
        elif caminho == "/radar/semente":
            # 🔥 Ponto de partida do `/caos` (ERIS, 2026-08-26) - consome o pool
            # pré-calculado (ver core/continuacao.py); provedor só entra na
            # camada de emergência (pool/aprovadas vazios).
            provedor = obter_provedor()
            semente = continuacao_mod.sugerir_semente(
                discord_user_id, provedor, corpo.get("excluir", []), corpo.get("penalidades_sessao"),
            )
            self._responder_json({"semente": semente})
        elif caminho == "/identificar":
            # "Que música é essa?" (2026-12-04): grava o som do PC e pergunta
            # ao Shazam. Devolve também o voto atual, pra GAIA saber se a
            # faixa já está nas curtidas antes de oferecer adicionar.
            resultado = identificar_mod.identificar(_inteiro(corpo.get("segundos"), identificar_mod.SEGUNDOS_PADRAO))
            faixa = resultado["faixa"]
            if faixa:
                faixa["voto"] = historico_mod.obter_voto(discord_user_id, faixa["titulo"], faixa["artista"])
            self._responder_json(resultado)
        elif caminho == "/perfil/importar_historico":
            try:
                provedor = obter_provedor()
                limite = _inteiro(corpo.get("limite"), 30)
                artistas = provedor.obter_top_artistas_usuario(limite=limite)
                perfil = perfil_mod.importar_favoritos_do_historico(discord_user_id, artistas)
                self._responder_json({"perfil": perfil, "artistas_importados": len(artistas)})
            except ProvedorIndisponivel as e:
                self._responder_json({"erro": str(e)}, status=503)
        elif caminho == "/perfil/importar_artistas":
            # 🔥 Cadastro em LOTE (2026-08-25, pedido do usuário - histórico de
            # scrobbling dele estava vazio, então precisava de um jeito manual de
            # colar uma lista/playlist já exportada). Reaproveita
            # adicionar_artista_favorito (flat, mesmo peso por artista - diferente
            # de importar_favoritos_do_historico, que pesa por RANKING real; aqui
            # a ordem da lista colada não representa preferência relativa
            # nenhuma, seria desonesto fingir que representa).
            try:
                nomes = [n.strip() for n in (corpo.get("nomes") or []) if n and n.strip()]
                provedor = obter_provedor()
                generos_por_nome = provedor.resolver_generos(nomes)
                for nome in nomes:
                    generos_artista = generos_por_nome.get(nome.lower(), [])
                    perfil_mod.adicionar_artista_favorito(discord_user_id, nome, genero=generos_artista[0] if generos_artista else None)
                self._responder_json({"perfil": perfil_mod.carregar_perfil(discord_user_id), "artistas_importados": len(nomes)})
            except ProvedorIndisponivel as e:
                self._responder_json({"erro": str(e)}, status=503)
        else:
            self._responder_404()

    def log_message(self, format, *args):
        return


class _Servidor(ThreadingHTTPServer):
    """Uma thread por pedido (2026-11-09). Com thread única, gerar o Radar
    (dezenas de chamadas ao provedor) segurava os votos e o pedido de próxima
    faixa do SIREN até terminar. Os arquivos de `data/` são protegidos por
    `core/armazenamento.LOCK`."""
    daemon_threads = True


def iniciar_servidor_api():
    servidor = _Servidor((LOCAL_API_HOST, LOCAL_API_PORT), _API)
    servidor.serve_forever()
