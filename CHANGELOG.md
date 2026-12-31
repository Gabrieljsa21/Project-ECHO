# Changelog

Este arquivo registra as mudanças importantes do projeto. O formato segue o [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/) e as versões seguem o [Versionamento Semântico](https://semver.org/lang/pt-BR/).

## [Unreleased]

## [0.10.1] - 2026-12-31

### Segurança
- **Só os programas do próprio PC usam a ponte local:** um pedido vindo de outra página aberta no navegador, ou com outro endereço no cabeçalho, agora é recusado (403). GAIA, IRIS e a janela do projeto continuam iguais.

### Interno
- Componente `guarda-local` v1 da GAIA (`echo/guarda_local.py`), com teste.

## [0.10.0] - 2026-12-08

### Adicionado

- **Caos pela hora do dia** (seção 10 do ECHO_SPEC, a última da Fase 3) - o ECHO aprende quais gêneros você ouve em cada período (madrugada, manhã, tarde e noite, em dia útil e no fim de semana) e, no sorteio do pool, puxa até +0.2 para o gênero típico da hora e tira até 0.2 do que quase não toca nela. Contexto é só hora e dia da semana, decisão do usuário em 2026-12-08. Cada escuta ouvida que chega por `/radar/feedback_passivo` conta no período da hora em que chegou (`data/contexto.json`). Período com menos de 30 escutas e gênero com menos de 20 no total não mudam nada, e a participação de cada gênero no período começa com 40 escutas na proporção geral, para pouca escuta não virar regra. O Radar e as Descobertas não usam o contexto, porque são listas da semana.
- `python -m echo.importar_contexto <historico_local.jsonl> --discord-user-id <id>` refaz as contagens a partir do histórico do SIREN, que tem a hora de cada escuta. Rodado com os dados reais: 4044 escutas com hora, 2351 com gênero, todos os oito períodos acima do mínimo.

### Alterado

- `/radar/feedback_passivo` resolve o gênero do artista em toda escuta ouvida (antes, só depois de três sinais na mesma direção); o contrato da rota não mudou.

## [0.9.0] - 2026-12-08

### Adicionado

- **Descobertas da semana** (`GET /descobertas`) - até 30 faixas de artistas que você ainda não conhece, uma por artista, montadas uma vez por semana ISO e guardadas em `data/descobertas.json`. As fontes são os parecidos com seus favoritos e curtidos e as faixas dos seus gêneros preferidos; o ranking é o do Radar. Artista conhecido é favorito, rejeitado, com voto ou com escuta registrada. As faixas escolhidas entram no histórico, o que as tira do Radar e das semanas seguintes, e faixa votada sai da lista. A geração leva uns 3 minutos (gênero de artista novo no MusicBrainz) e roda em segundo plano: a rota responde na hora com `gerando: true` e a lista anterior, marcada `vencida`. Validado ao vivo: 30 faixas de 181 candidatos. Quem salva a lista como playlist é o SIREN (Fase 3 do ECHO_SPEC, decidido com o usuário em 2026-12-08: mix local, sem login em plataforma de streaming).

### Alterado

- `docs/TODO.md`: a Fase 2 (em alta e redescobertas na conversa da GAIA, GAIA 0.205.0) e os múltiplos provedores (Deezer, MusicBrainz e ListenBrainz juntos desde a 0.7.0) saíram da lista, porque já estavam feitos.

## [0.8.0] - 2026-12-08

### Adicionado

- **Histórico real de escuta pelo ListenBrainz** - com `LISTENBRAINZ_USERNAME` no `.env`, `obter_top_artistas_usuario`, `obter_top_faixas_usuario` e `obter_reproduzidas_recentemente` voltam a funcionar (estavam indisponíveis desde a troca do Last.fm, na 0.7.0), e `/perfil/importar_historico` importa os artistas mais ouvidos com o gênero de cada um. São rotas públicas, sem chave. Conta sem estatística calculada ou usuário inexistente voltam como erro claro. `GET /status` passa a dizer `username_vinculado: true` quando há usuário.

### Corrigido

- **SIREN desistia do `/generos`** - com 50 artistas sem gênero em cache, a rota levava uns 55 s (MusicBrainz, 1 pedido por segundo), o SIREN cortava aos 30 s e o log ganhava um traceback de `ConnectionResetError` a cada vez (13 entre 04 e 07/12). Agora a rota responde em até 20 s com o que tem e resolve o resto em segundo plano, para a próxima chamada.
- Cliente que fecha a conexão antes da resposta vira uma linha `INFO` no log, sem traceback.
- A gravação do `.tmp` em `data/` tenta de novo quando o Windows recusa o arquivo (antivírus segurando a gravação anterior), como a troca de arquivos já fazia.

### Alterado

- **Log com nível certo** - os 28 `print` de `armazenamento`, `pool`, `continuacao`, `identificar`, `versoes`, `deezer`, `api_bridge` e `main` viraram `logging` com `INFO`, `WARNING` ou `ERROR`; antes todos chegavam como `INFO print:` e os erros como `WARNING stderr:`. `echo/registro.py` virou o componente `log v2` do ecossistema.
- Comentários e docstrings que ainda citavam o Last.fm e o `providers/lastfm.py` (removido na 0.7.0) foram atualizados.
- `logs/` saiu do `.gitignore`; a pasta antiga estava vazia e foi apagada.

## [0.7.1] - 2026-12-06

### Corrigido

- **Álbum e duração vazios para faixa conhecida** - a busca avançada do Deezer (`artist:"" track:""`) às vezes não acha a faixa ("Staind - Outside" voltava sem álbum nem duração no `/faixa/info`). Agora, sem resultado, o ECHO tenta a busca livre e aceita só a faixa do mesmo artista com o mesmo título, sem parênteses.

## [0.7.0] - 2026-12-06

### Alterado

- **Last.fm trocado por Deezer, MusicBrainz e ListenBrainz** - desde 2026-12 o Last.fm recusava a chave grátis em toda chamada (erro 33, "Pro Required"), o que parava Radar, Em alta, busca, `/faixa/info` e gênero de artista novo. O novo `echo/providers/deezer.py` não usa chave: Deezer para busca, top do artista, artistas parecidos, chart global (playlist "Top Mundo") e álbum com duração; MusicBrainz para gênero do artista; ListenBrainz para faixas por gênero. Popularidade vem do `rank` do Deezer, e a versão oficial de um nightcore/AMV exige popularidade 15 ou mais (`versoes.py`). Validado ao vivo: busca, top, parecidos, faixas por gênero, chart, álbum e duração, gêneros e versão oficial (AMV de "Black Betty" virou Ram Jam).
- Cache de gênero em `data/cache_generos.json` (90 dias), começando pelo cache antigo do Last.fm. Cada busca ou chart resolve no máximo 5 gêneros novos (o MusicBrainz aceita 1 pedido por segundo); `/generos` resolve até 50.
- Faixas trazem `url` (link do Deezer) no lugar de `url_lastfm`, e também `album` e `duracao`.

### Removido

- `echo/providers/lastfm.py` e as variáveis `LASTFM_API_KEY` e `LASTFM_USERNAME`. A importação do histórico real de escuta fica indisponível (pendência no `docs/TODO.md`).

## [0.6.1] - 2026-12-06

### Corrigido

- **Gênero de artista some quando o Last.fm falha** - com o cache vencido (7 dias) e a chamada recusada, o artista voltava sem gênero. Agora o gênero antigo do cache vale até a chamada voltar a funcionar. Desde 2026-12 o Last.fm recusa a chave sem assinatura Pro (erro 33), o que deixava vazia a rota `/generos` e o peso de gênero do Radar; a pendência está no `docs/TODO.md`.

## [0.6.0] - 2026-12-06

### Adicionado

- **Rota `GET /generos?artistas=A|B`** - devolve as tags de gênero do Last.fm de vários artistas de uma vez, pelo mesmo cache de gênero do Radar (até 50 artistas por chamada). O SIREN usa no slide de gênero da Retrospectiva. Ver `docs/ARQUITETURA.md`.

## [0.5.1] - 2026-12-05

### Alterado

- **Log no padrão do ecossistema** - o ECHO gravava `print` e stderr em `logs/AAAA-MM-DD.log`, dentro do repositório, sem limpeza de arquivos antigos (`echo/runtime_log.py`). Agora `echo/registro.py` (cópia do modelo da CLIO) grava em `%LOCALAPPDATA%\Ecossistema\ECHO\Logs\AAAA-MM-DD.log`, com 30 dias de retenção, nível e módulo em cada linha, traceback completo e exceções não tratadas. A configuração é feita só em `echo/main.py`. Os logs antigos de `logs/` não foram movidos.

### Removido

- `echo/runtime_log.py`, substituído por `echo/registro.py`.

## [0.5.0] - 2026-12-04

### Adicionado

- **"Que música é essa?"** - nova rota `POST /identificar` e novo `echo/core/identificar.py`. O ECHO grava 10 segundos do som do PC pelo loopback WASAPI (biblioteca `soundcard`), de todas as saídas ao mesmo tempo, fica com a mais alta e identifica a faixa pelo Shazam (`shazamio`, sem chave). A resposta traz título, artista, álbum, ano, capa, link e o voto atual da pessoa. Sem reconhecimento, grava de novo uma vez; silêncio, falta de saída de som e erro do Shazam voltam como `motivo`. O microfone nunca é usado. Testado com trilha de jogo tocando no PC: identificou em cerca de 1 s depois da gravação. A GAIA usa a rota na tag `<QUE_MUSICA>`. Ver `docs/ARQUITETURA.md`.
- Dependências `numpy`, `soundcard` e `shazamio`.

## [0.4.2] - 2026-11-13

### Corrigido

- **`assets/icone_echo.png`** volta ao emblema original completo (era um recorte só do rosto, 512 px). O recorte fica guardado como `assets/icone_echo_recortado_old.png`.

## [0.4.1] - 2026-11-12

### Alterado

- **`docs/TODO.md`** - saiu "SIREN não envia o tempo de escuta": o SIREN 0.5.0 (Project-SIREN PR #48) passou a chamar `POST /radar/feedback_passivo` ao trocar de faixa, com a fração ouvida, se foi pulada e o segundo do pulo. Nenhuma mudança de código no ECHO; a rota já existia.

## [0.4.0] - 2026-11-10

### Adicionado

- **Gravação segura dos arquivos de `data/`** - novo `echo/core/armazenamento.py`, usado por perfil, histórico, eventos de escuta, Radar, pool e artistas. A gravação é feita num arquivo temporário e trocada de uma vez, então uma queda no meio não deixa o arquivo cortado. Cada arquivo ganha um `.bak` com o conteúdo anterior e uma cópia por dia em `data/backups/` (ficam as 7 mais recentes). Arquivo ilegível é restaurado do `.bak`; sem cópia boa, ele é guardado como `.corrompido-<data>` em vez de ser sobrescrito.
- **Servidor com uma thread por pedido** - gerar o Radar não segura mais os votos e o pedido de próxima faixa. Uma trava única protege os arquivos, e os votos são aplicados um por vez.
- **Cache de gêneros do Last.fm em disco** (`data/cache_generos_lastfm.json`) - reiniciar o ECHO não refaz mais uma chamada por artista já resolvido.

### Alterado

- **Histórico sem repetições sem voto** - quando uma faixa sem voto toca de novo, a entrada dela é atualizada (data, motivo e o novo campo `aparicoes`) em vez de nascer outra linha. Na primeira subida, as repetições já gravadas são unidas e o arquivo anterior fica guardado como `historico_recomendacoes.antes-compactacao-<data>.json`. Nos dados reais, 8.088 entradas viraram 2.917, com os mesmos votos e as mesmas datas de última aparição.
- **Consultas ao histórico por índice em memória** - o ranking fazia uma leitura completa do arquivo por candidato. Nos dados reais, ranquear 200 candidatos caiu de 36,7 s para 0,1 s e uma sugestão do pool de 959 ms para 111 ms.
- `artistas.json` só é gravado quando algo muda; a contagem de sugestões entre faixas de prova fica em memória.
- Listas (`historico_recomendacoes.json`, `eventos_escuta.json`) passam a ser gravadas com um item por linha.
- As chamadas ao Last.fm usam `https`.

### Corrigido

- Falha momentânea do Last.fm ao buscar o gênero de um artista ficava em cache por 7 dias, e o artista seguia sem gênero até o ECHO reiniciar. Agora só resposta válida entra no cache.
- Pedido com número inválido (`limite`, `quantidade`, `peso`, `valor`) ou com erro inesperado derrubava a conexão sem resposta. Agora o número inválido vira o valor padrão, falha do provedor vira `503` e erro inesperado vira `500`, sempre em JSON e com o rastro no log.
- A busca das faixas da prova de um artista (rede) era feita com a trava dos arquivos presa.

### Removido

- Migração do formato antigo de `perfil.json` e `radar_estado.json` (um perfil só, sem `discord_user_id`) e a constante `DONO_DISCORD_ID_MIGRACAO`. Os arquivos em uso já estão no formato por pessoa desde 2026-08-26.

### Segurança

- `.gitignore` passa a ignorar a pasta `data/` inteira. Antes só `data/*.json` era ignorado, e subpastas de cópia apareciam como arquivos novos no `git status`.

## [0.3.0] - 2026-10-17

### Corrigido

- **Caos recomendava nightcore e AMV mesmo com descurtidas seguidas (2026-10-17)** - pedido do usuário no SIREN ("tem como fazer o siren recomendar as musicas oficiais em vez desses nightcore e amv?"). No Last.fm, o canal que subiu o vídeo aparece como artista, então cada canal contava como um artista diferente e a descurtida abria a regra das 5 chances, que trazia mais 5 faixas do mesmo canal. Agora o novo `echo/core/versoes.py` reconhece versões derivadas (nightcore, nightstep, AMV, anime MV, sped up, slowed, 8D) e as troca pela versão oficial, buscada pelo título no Last.fm (ex.: "Black Lagoon AMV - black betty" vira "Ram Jam - Black Betty"). Sem uma oficial confiável, a faixa sai. Vale para o Radar, o pool, o reabastecimento e a descoberta emergencial do Caos; o pool deixa de servir derivadas que já estavam nele, e canal derivado não entra mais em prova. O `buscar_faixa` do provedor ganhou `resolver_generos=False` e o campo `ouvintes`. Vale também para o `/caos` do ERIS. Ver `docs/ARQUITETURA.md`.

## [0.2.0] - 2026-10-14

### Adicionado

- **Pontuação por artista e regra das 5 chances (2026-09-26)** - cada artista ganha, por pessoa, uma nota de -1 a +1 (`echo/core/artistas.py`, arquivo `data/artistas.json`). Uma curtida sobe a nota com retorno decrescente e uma descurtida desce um passo fixo, sem nunca chegar a -1 sozinha. A nota entra no ranking no lugar do bônus fixo de artista favorito (favorito sem voto continua com o mesmo bônus) e é aplicada na hora do sorteio do pool, então uma curtida já muda o que toca em seguida. Uma descurtida num artista sem nenhuma curtida (e que não é favorito) o coloca em prova: o ECHO separa as 5 faixas mais populares dele no Last.fm e intercala uma a cada 5 sugestões do Caos/continuação. Só descurtida explícita gasta chance; qualquer curtida encerra a prova. Se as 5 levarem descurtida, o artista é rejeitado de vez e some das recomendações, voltando só se a pessoa curtir uma música dele. As notas iniciais são reconstruídas dos votos já existentes, sem abrir prova retroativamente. Nova rota `GET /perfil/artistas` e novo campo opcional `abrir_prova` em `POST /radar/feedback_ao_vivo` (importação de votos antigos). Vale também para o `/caos` do ERIS, que usa o mesmo motor. Ver `docs/ARQUITETURA.md`.

- **`iniciar_echo.bat`/`iniciar_echo_oculto.vbs` (2026-09-01)** - roda o ECHO escondido via `pythonw.exe`, sem console. Usado pelo item "ECHO" da categoria "Projects" do IRIS (ver `Project-IRIS/docs/ARQUITETURA.md`). Ver `README.md`.
- **3 pendências de Fase 2 do ECHO_SPEC resolvidas (2026-09-06)**, encerrando `Project ECHO.md` (spec original, removido - todo o conteúdo útil dele já está implementado ou documentado no `docs/TODO.md`):
  - **Nível de descoberta influenciando o ranking de verdade** - `core/recomendador.py` ganhou `pesos_efetivos(discovery_level)`: desloca peso entre compatibilidade e descoberta/exploração (relevância atual fica fixa), preservando os pesos base de sempre em 0.5 ("equilibrado"). Antes, `discovery_level` só era persistido no perfil sem efeito nenhum no ranking.
  - **Em Alta** (seção 3.3) - `core/em_alta.py` (`obter_em_alta`) e `GET /em_alta`: reaproveita a mesma coleta de "lançamentos" que já alimentava o Radar (`obter_lancamentos_novos`), mas numa apresentação própria sem filtrar por compatibilidade pessoal (é sobre o que tá bombando agora, não sobre o gosto de quem pergunta), com diversidade (máx. 1 faixa por artista) e o mesmo dedup de 90 dias do Radar.
  - **Redescobertas** (seção 9) - `core/redescobertas.py` (`obter_redescobertas`) e `GET /redescobertas`: identifica faixas aprovadas (👍) que não aparecem (recomendadas OU realmente ouvidas, via `historico.obter_ultima_aparicao`) há pelo menos 180 dias, mais esquecida primeiro. Só dados locais, sem chamada ao provedor.

- **Rotas `GET /artista` e `GET /faixa/info` (2026-09-26)** - `/artista?nome=` devolve a nota, o estado e as contagens de votos do artista para a pessoa, mais as 10 faixas mais ouvidas dele no Last.fm (tela do artista do SIREN; sem provedor, ainda devolve a nota). `/faixa/info?artista=&titulo=` devolve álbum e duração pelo `track.getInfo` do Last.fm, com cache de 30 dias por faixa e uma segunda tentativa com o título limpo (sem parênteses nem o trecho depois de " - "), porque títulos como "Música (feat. X) - Ao Vivo" costumam não existir com esse nome exato. Nesse caso o álbum pode ser o da versão de estúdio.

### Alterado

- **Retirar e trocar voto (2026-10-12)** - pedido do usuário no SIREN ("o siren tem de permitir ficar trocando o like e dislike qnd clica nele novamente"). Nova rota `POST /radar/remover_voto` `{"artista", "titulo"}`: tira o voto de todas as aparições da faixa no histórico (`historico.limpar_feedback`), desfaz o ajuste de peso do gênero e devolve a nota do artista ao valor anterior (`artistas.desfazer_voto`, sem mexer numa prova já aberta). `POST /radar/feedback_ao_vivo` passou a desfazer o voto anterior quando a pessoa troca de 👍 para 👎 (ou o contrário), em vez de somar os dois, e a ignorar a repetição do mesmo voto. Vale também para os botões do Modo Música do ERIS.

- **Caos nunca cai nas músicas curtidas (2026-10-06)** - pedido do usuário ("to no caos e tá tocando uma favorita"). Quando o pool não tinha faixa livre para a sessão, a "Camada 2" de `continuacao.py` sorteava entre as faixas com 👍. Essa camada foi removida: agora é pool, depois descoberta emergencial pela rede, depois nada. A descoberta emergencial também passou a ignorar faixas já votadas, inclusive variantes como "Ao Vivo" e "feat." (`historico.chave_frouxa`). Vale também para o `/caos` do ERIS.
- **Reabastecimento do pool busca artistas parecidos (2026-10-06)** - pedido do usuário ("acho que tem poucas músicas na fila"). Buscar só as top faixas dos artistas curtidos dava "600 analisadas, 600 descartadas, 0 adicionadas", porque todas já estavam votadas. Agora cada artista curtido traz primeiro até 5 artistas parecidos do Last.fm (`artist.getsimilar`, novo `obter_artistas_similares` no provedor), com no máximo 3 faixas por artista por rodada, e a meta subiu de 30 para 50 faixas. Cada rodada também limpa do pool as faixas já votadas (106 no pool real). Validado contra o Last.fm: 50 faixas novas de 20 artistas diferentes em 20s.
- **Log de cada sugestão do Caos (2026-10-06)** - `logs/AAAA-MM-DD.log` passa a ter uma linha por faixa sugerida, com a camada de onde veio (pool com quantas faixas estavam disponíveis, artista em prova ou descoberta emergencial) e uma linha quando nenhuma camada acha faixa nova.
- **Desconto por artista repetido na sessão subiu de 0,15 para 0,25 (2026-09-26)** - com a fila do Caos do SIREN encadeando pedidos, o bônus de "mesmo artista da faixa atual" (+0,3) vencia o desconto até a terceira repetição, e vinham 3 faixas seguidas do mesmo artista (visto ao vivo). Agora são no máximo 2 seguidas. A fórmula, que estava duplicada entre `pool.py` e `recomendador.py`, ficou só em `recomendador._penalidade_diversidade_sessao`.

### Corrigido

- **Caos tocava músicas já curtidas (e descurtidas) de novo (2026-10-05)** - achado do usuário no SIREN ("o botão Surpreenda-me com o Caos tá trazendo música que favoritei"). O voto de uma faixa valia só para a aparição MAIS RECENTE dela no histórico: quando o pool tocava de novo uma faixa votada, a entrada nova (sem voto) apagava o voto, e `foi_votada` voltava a dizer "não votada". A faixa reentrava no pool e saía das aprovadas ("Counting Stars", curtida em 26/08, tocou 9 vezes no Caos depois disso). Agora `historico._mais_recentes_por_track` usa a entrada mais recente COM voto, e só cai na aparição mais recente quando a faixa nunca foi votada. `pool.consumir_proxima` também ignora faixas já votadas que ficaram no pool durante o bug. Nos dados reais, 58 curtidas e 29 descurtidas voltaram a valer (218 para 276 aprovadas, 314 para 343 desaprovadas) e 90 das 135 faixas do pool deixaram de ser servidas. Vale também para o `/caos` do ERIS.
- **Logs preservados durante execução escondida** (2026-09-07): `pythonw.exe` descartava `print()` e tracebacks porque não havia console. `echo.runtime_log` agora espelha `stdout` e `stderr` em `logs/AAAA-MM-DD.log`, com horário em cada linha e troca automática de arquivo na virada do dia. A pasta de runtime foi adicionada ao `.gitignore`. Validado em diretório temporário e por compilação do entrypoint.
- **`/em_alta` (e qualquer resolução de gênero) sem cache nenhum, refazia tudo do zero a cada chamada (2026-09-06)** - achado do usuário no [Project-SIREN](../Project-SIREN): "por que está demorando pra entrar na página Descoberta... entrando, saindo e entrando de novo também demora". Causa: `provider.obter_lancamentos_novos` (`echo/providers/lastfm.py`) faz 1 chamada de chart + até `_MAX_ARTISTAS_PARA_RESOLVER_GENERO` (50) chamadas HTTP - 1 POR ARTISTA, Last.fm não tem endpoint de gênero em lote - toda vez, mesmo pedindo a mesma coisa segundos depois (`obter_provedor()` cria uma instância nova a cada request, então um cache em `self` não serviria de nada). Adicionado cache em nível de MÓDULO: `_cache_lancamentos` (10min, por `limite`) cobre o resultado inteiro de `/em_alta`; `_cache_generos` (7 dias, por artista) cobre a resolução de gênero em QUALQUER chamada (radar/em_alta/importação), já que gênero de artista praticamente nunca muda. 1ª chamada continua lenta (nada a fazer sobre isso sem pré-aquecer o cache); repetidas dentro da janela ficam quase instantâneas.
- **`/caos` ficava preso tocando só as aprovadas depois que o pool pessoal esgotava (2026-08-28)** - achado real: pool de um usuário tinha só 29 candidatas sem voto (bem abaixo do alvo de 200), e o ERIS mantém até ~110 faixas excluídas de uma vez numa sessão longa - assim que as 29 eram tocadas/reservadas, a Camada 1 (pool) ficava vazia pelo resto da sessão até a próxima rodada semanal do Radar. Corrigido com reabastecimento de emergência em BACKGROUND (thread separada, nunca bloqueia o `/caos`): `pool.consumir_proxima` dispara `pool.reabastecer_pool` assim que sobram menos de 20 candidatas disponíveis, usando os artistas das músicas aprovadas do usuário como semente pra buscar até 30 faixas novas no Last.fm, gravadas no pool incrementalmente (não só no final). Validado ao vivo contra a API real - pool foi de 29 pra 59 candidatas numa rodada de ~3s. Ver `docs/ARQUITETURA.md`.

## [0.1.0] - 2026-08-27

### Adicionado
- **Repositório criado (Fase 1 do MVP, 2026-08-25)** - Project ECHO, Modo DJ da GAIA,
  baseado na especificação completa em `Project G.A.I.A/Project ECHO.md`. Perfil
  musical persistente (`echo/core/perfil.py`), motor de ranking determinístico
  (`echo/core/recomendador.py`, pesos 50/25/15/10), geração do Radar Musical semanal
  com diversidade e preenchimento em rodízio entre categorias
  (`echo/core/radar.py`), histórico de recomendações com dedup/redescoberta de 90
  dias (`echo/core/historico.py`), feedback 👍/👎 com ajuste incremental de peso
  (`echo/core/feedback.py`), provedor abstrato desacoplado
  (`echo/providers/__init__.py`). Ponte HTTP na porta 8774 (`echo/api_bridge.py`),
  guarda de instância única na porta 8775 (`echo/main.py`), sem loop de manutenção
  próprio (mesmo padrão do HESTIA - a GAIA decide quando gerar o Radar).
- **Integração completa com a GAIA** - `integrations/echo_client.py`, tag
  `<RADAR_MUSICAL>` (mesmo padrão de `<RECOMENDAR_ANIME>`), e
  `garantir_echo_rodando()` subindo o processo automaticamente no boot dela (mesmo
  padrão de ERIS/HESTIA/MOIRAI) - sem isso, `echo_client.esta_configurado()` nunca
  viraria `True` (precisa do ECHO já respondendo) e a tag nunca seria ensinada à
  LLM.
- **Provedor musical: Last.fm em vez de Spotify** (mesmo dia, achado real) - a
  implementação original usava Spotify (Client Credentials), mas uma mudança de
  política da Spotify em fevereiro/março de 2026 passou a exigir assinatura
  Premium ATIVA só pra manter o app funcionando e removeu o endpoint de "novos
  lançamentos" (`GET /browse/new-releases`) sem substituto. Trocado por
  `echo/providers/lastfm.py` - API gratuita, sem assinatura, sem login de usuário.
  Ganhou 2 métodos novos na abstração (`obter_faixas_do_artista`,
  `obter_faixas_por_tag`) que encaixam melhor no Last.fm do que o hack de busca
  usado antes pro Spotify. Ver `docs/ARQUITETURA.md` pro detalhe completo da decisão.

22 testes automatizados (`tests/`) cobrindo perfil/histórico/radar/normalização de
popularidade, todos passando.

- **Validado contra a API real do Last.fm** (2026-08-25) - `LASTFM_API_KEY` real
  configurada pelo usuário, `GET /status` confirmou `provedor_configurado: true`
  e um Radar Musical real foi gerado com sucesso (10 músicas reais do chart
  global do Last.fm, ex.: "Creep" - Radiohead, "505" - Arctic Monkeys).
- **Cadência proativa semanal wireada** (2026-08-25, repo da GAIA) -
  `run.py::_verificar_e_executar_radar_musical_semanal`, entra no Agendador
  Diário (opt-in, desligado por padrão), toggle+horário no Painel
  (Notificações -> "🎧 Radar Musical"). Fase 1 do MVP fica **completa** - Radar
  Musical funciona sob demanda (`<RADAR_MUSICAL>`) E proativamente.
- **Importação de gosto musical (Fase 2 antecipada, 2026-08-25)** - pedido do
  usuário: "ela consegue absorver minhas playlist do spotfy p saber meus
  gostos?". 2 caminhos, sem OAuth do Spotify: (1) `obter_top_artistas_usuario`/
  `obter_top_faixas_usuario`/`obter_reproduzidas_recentemente` via
  `LASTFM_USERNAME` vinculado (histórico real de scrobbling) +
  `core.perfil.importar_favoritos_do_historico` (peso por posição no ranking
  real); (2) `POST /perfil/importar_artistas` - cadastro em lote colando uma
  playlist/lista (tag `<CADASTRAR_ARTISTAS>` no repo da GAIA), gênero
  resolvido automaticamente. **Achado real**: testado com a conta do usuário -
  scrobbling estava conectado mas com `playcount: 0` (sem escutar nada desde
  que ativou), então o caminho (1) veio vazio de propósito (não inventou
  dado); caminho (2) segue disponível pra esse caso. 27 testes automatizados,
  todos passando.
- **Continuação ao vivo - `POST /radar/proxima`** (2026-08-25, pedido do
  usuário: "quero q alguem seja meu dj exclusivo... qnd eu pedir uma
  musica, ele continue tocando outras em sequencia na mesma vibe") -
  `echo/core/continuacao.py`, uma sugestão por vez semeada pela faixa
  tocando agora (quem toca é o [Project ERIS](../Project-ERIS), Modo
  Música novo, substitui o Jockie Music). Perfil efetivo em memória (nunca
  persistido) trata o artista/gêneros da faixa atual como preferência forte
  só pra essa sugestão. Dedup de sessão via parâmetro `excluir` (quem
  chama, o ERIS, mantém a lista do que já tocou na call) - resolve a
  queixa real do usuário sobre o Jockie repetir depois de um tempo. 32
  testes automatizados (5 novos), todos passando; validado ao vivo contra
  o Last.fm real (sugeriu corretamente outra faixa do mesmo artista,
  respeitando exclusão).
- **Sugestão de partida sem referência - `POST /radar/semente`** (2026-08-26,
  pedido do usuário: "ERIS entra no canal de voz do usuário e inicia uma
  sessão musical contínua... sem exigir artista, gênero, música ou qualquer
  outra referência inicial", comando `/caos` no ERIS) - `echo/core/
  continuacao.py::sugerir_semente`, ranqueia direto a mesma composição de
  candidatos do Radar semanal (chart global + artistas favoritos + gêneros
  preferidos) sem precisar de faixa atual, funciona mesmo com perfil
  totalmente vazio. 4 testes novos (36 no total), todos passando; validado
  ao vivo contra o Last.fm real com o perfil do usuário (sugeriu Radiohead,
  depois Maroon 5 ao excluir a primeira).
- **Feedback ao vivo - `POST /radar/feedback_ao_vivo`** (2026-08-26, pedido
  do usuário: "quando ela toca uma musica, podia aparecer botoes de like,
  dislike e next") - `echo/core/feedback.py::processar_feedback_ao_vivo`,
  mesmo ajuste incremental de gênero do feedback do Radar (+0.08/-0.12,
  nunca substitui o perfil), mas cria a entrada no histórico na hora se a
  faixa nunca passou pelo Radar (busca livre do usuário no Modo Música) e
  resolve o gênero sozinho - o ERIS só manda artista/título. 6 testes
  novos (42 no total), todos passando; validado ao vivo contra o Last.fm
  real (like e dislike na mesma faixa, segunda chamada atualiza a mesma
  entrada em vez de duplicar).

- **Perfil por pessoa + pool pré-calculado + feedback fraco/forte (2026-08-26)** -
  reescrita completa depois de investigar "eu mandei varias playlists, ela n se
  baseia nelas como meu gosto?": o `/caos` reconstruía recomendações do zero a
  cada chamada (rede ao vivo), amostrando só 1 artista favorito por vez. Agora:
  - **Tudo por `discord_user_id`** (`perfil.py`/`historico.py`/`radar.py` -
    migração one-shot do formato antigo pro dono real) - Modo Música é social,
    feedback de qualquer visitante não pode mais mexer no perfil do dono.
  - **Pool pessoal incremental** (`pool.py`, novo, 100-300 candidatos por
    pessoa) - reaproveita a MESMA rodada de descoberta semanal do Radar, zero
    chamada de rede extra; nunca recriado do zero (só funde/atualiza/remove).
    `/radar/semente` e `/radar/proxima` (`continuacao.py`, reescrito) agora
    consomem o pool primeiro - zero rede no caminho crítico. Fallback em
    camadas: pool pessoal → aprovadas dessa pessoa → descoberta emergencial
    síncrona → erro informado.
  - **Exclusão permanente** (`historico.foi_apresentada_alguma_vez`, sem
    janela de dias) - o `/caos` nunca repete uma faixa já apresentada pra
    essa pessoa, diferente do dedup de 90 dias do Radar semanal.
  - **Feedback fraco/forte** (`feedback.py`) - 👍/👎 continuam ajuste grande e
    imediato; tempo de escuta (skip cedo/ouviu quase inteira) vira sinal
    FRACO, só ajusta peso depois de 3 sinais consistentes seguidos pro mesmo
    artista (log bruto de todo evento em `eventos_escuta.json`, mesmo sem
    ajustar nada). 👎 forte também invalida do pool candidatos do mesmo
    artista ainda não consumidos (`pool.invalidar_relacionados`).
  - **Diversidade de sessão** - `recomendador.calcular_score`/`pool.
    consumir_proxima` ganharam `penalidades_sessao` (penaliza artista/gênero
    repetido demais NUMA sessão, sem esperar o dedup exato de faixa).
  - **`/perfil/aprovados`/`/perfil/desaprovados`** (novo) e
    `/radar/feedback_passivo` (novo) - expõem as listas curadas e o sinal
    fraco pro ERIS. 79 testes automatizados no total, todos passando.
- **"Musicas sem voto não saem do pool" (2026-08-26, pedido do usuário)** -
  `pool.consumir_proxima` não remove mais a faixa do pool ao tocar (só
  registra em `historico`, sem voto) - tocar sem avaliar não é sinal de
  rejeição nem de aprovação. Só sai do pool quem recebe um VOTO de verdade:
  `historico.foi_votada` (novo, substitui `foi_apresentada_alguma_vez`) e
  `pool.remover_track` (novo, chamado por `feedback.py` em toda avaliação
  explícita - remove só a faixa exata; `invalidar_relacionados` continua
  removendo o artista inteiro num 👎). 85 testes automatizados no total,
  todos passando.
- **`GET /perfil/voto`** (2026-08-27, pedido do usuário) - `historico.
  obter_voto` devolve `"positivo"`/`"negativo"`/`null` pra uma faixa - o
  ERIS usa isso pra mostrar "(👍)"/"(👎)" na mensagem de "tocando agora"
  quando ela já foi avaliada antes por quem iniciou a sessão. 87 testes
  automatizados no total, todos passando.

### Alterado
- **Um 👎 numa faixa não bloqueia mais o artista inteiro (2026-08-27)** -
  pedido do usuário: "um 👎 em 1 musica n pode condenar todas desse
  artista. Assim como o like n aprova todas tbm, algumas eu gosto e
  outras nao". `historico.artista_tem_feedback_negativo` (excluía o
  artista do ranking pra sempre) e `pool.invalidar_relacionados` (removia
  o artista inteiro do pool) foram REMOVIDOS - todo voto (👍/👎) agora
  fica estritamente na faixa exata (`pool.remover_track`). O único jeito
  de rejeitar um artista inteiro continua sendo a ação explícita
  `perfil.adicionar_artista_rejeitado` (`disliked_artists`), nunca
  inferido de uma avaliação de uma única música.

### Corrigido
- **`/caos` repetia a mesma música em sessões diferentes, com o pool
  vazio (2026-08-27)** - confirmado em produção: 3 chamadas separadas de
  `/caos` devolveram "Counting Stars - OneRepublic" toda vez. Causa raiz:
  pool ainda com 0 candidatos (nunca gerado desde a migração), camada 2
  (aprovadas) sempre devolvia a PRIMEIRA entrada não excluída - e como
  cada `/caos` é sessão nova, sempre a mesma. `continuacao.
  _aprovada_aleatoria_nao_excluida` agora sorteia entre todas as
  elegíveis. Ver `docs/ARQUITETURA.md`.
- **`/caos` sempre devolvia a MESMA faixa mesmo com o pool cheio
  (2026-08-27)** - confirmado gerando o pool real do dono ao vivo (162
  candidatos) e chamando `/radar/semente` 6x seguidas: sempre "Duvet - bôa"
  (a de maior afinidade). Causa raiz: `pool.consumir_proxima` parou de
  remover a faixa escolhida do pool (mudança acima, "sem voto não sai") -
  `max()` estrito virou determinístico demais pra sessões novas (exclusão
  vazia). Corrigido: sorteia entre as top 5 por score em vez de sempre a
  melhor. Validado ao vivo depois da correção: 3 faixas diferentes em 6
  chamadas.
- **`/radar/semente` demorando ~10s pra responder** (2026-08-26, "Caos esta
  demorando para iniciar") - usava os mesmos limites do Radar semanal (até
  16 chamadas sequenciais ao provedor), mas bloqueia uma interação AO VIVO
  do Discord. Reduzido só nessa rota (`_coletar_candidatos` ganhou
  `max_artistas`/`max_generos`) - de ~9.8s pra ~4.5s medido, sem afetar o
  Radar semanal (roda em background, mantém os limites originais).
- **`obter_faixas_por_tag` sempre devolveu lista vazia** (2026-08-26,
  achado investigando "usei /caos... ela tocou apenas 1 musica, n mandou
  mais") - lia a chave errada da resposta do Last.fm (`toptracks` em vez
  de `tracks`, cada endpoint usa um wrapper diferente apesar do nome
  parecido). Bug existia desde que o método foi escrito - toda sugestão
  "por gênero" (descoberta/exploração, e o fallback quando o artista-
  semente está bloqueado por feedback negativo) nunca teve candidato
  nenhum vindo daqui. Corrigido, teste novo trava a chave certa (43
  testes no total).
