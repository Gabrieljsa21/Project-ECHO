# Arquitetura do Project ECHO

Satélite determinístico do Modo DJ da GAIA - segue o mesmo padrão de extração do
Project HESTIA/Project MOIRAI: processo próprio, sem UI, ponte HTTP simples
(`BaseHTTPRequestHandler`, sem framework), sem loop de manutenção (a GAIA decide
QUANDO chamar). Baseado na especificação completa em
`Project G.A.I.A/Project ECHO.md`.

## Por que um satélite, e não uma feature dentro da GAIA

Mesmo raciocínio do HESTIA/MOIRAI: o ranking musical é puramente determinístico
(seção 19 do ECHO_SPEC - "não depender exclusivamente do LLM pra escolher música"),
não depende de decisão em tempo real da persona, e tem uma superfície de API externa
própria (provedor musical) que não precisa de credencial/lógica misturada ao
processo principal. O que FICA do lado da GAIA é justamente o que precisa da persona:
explicabilidade em linguagem natural (seção 13), apresentação do Radar (seção 7.4),
interpretação de feedback em linguagem natural, e o Agendador Diário decidindo a
cadência semanal.

## Separação de responsabilidades (`echo/core/`)

🔥 **Tudo por pessoa desde 2026-08-26** (`discord_user_id` como primeiro
parâmetro em praticamente toda função) - Modo Música é social (qualquer
membro do servidor pode tocar/avaliar), então perfil/pool/histórico não
podem mais ser um documento único. Migração one-shot do formato antigo
(perfil único, sem chave de pessoa) pro `discord_user_id` real do dono
acontece sozinha na primeira carga depois do deploy (`DONO_DISCORD_ID_
MIGRACAO` em `perfil.py`, reaproveitado por `historico.py`/`radar.py`).

- **`perfil.py`** - gerencia preferências e pesos por pessoa (`data/perfil.json`,
  `{discord_user_id: {...}}`). Cadastro é manual nesta fase (artistas/gêneros
  favoritos e rejeitados, nível de descoberta) - sem histórico de reprodução
  real ainda (Fase 2, exceto import via Last.fm/lote, ver seção própria abaixo).
- **`recomendador.py`** - calcula candidatos e ranking. Score determinístico:
  `compatibilidade*0.50 + relevância*0.25 + descoberta*0.15 + exploração*0.10`
  (seção 6/19 do ECHO_SPEC) na base ("equilibrado"), com exclusão total (score
  negativo) pra repetição recente e artista EXPLICITAMENTE rejeitado
  (`disliked_artists`, ação deliberada - 🔥 desde 2026-08-27, um 👎 numa faixa
  avulsa NUNCA bloqueia o artista inteiro, ver "Pool pessoal pré-calculado"
  abaixo).
  `calcular_score`/`ranquear`
  aceitam `penalidades_sessao` opcional (dict `"artista::nome"`/`"genero::nome"`
  -> contagem) - reduz score de quem já apareceu demais NUMA sessão contínua do
  Modo Música, sem esperar o dedup exato de faixa (evita "sempre o mesmo
  artista 3x seguidas" mesmo quando cada faixa em si é diferente).
  - 🔥 **Nível de descoberta influencia os pesos de verdade (2026-09-06,
    seção 16 do ECHO_SPEC)** - `pesos_efetivos(discovery_level)` desloca peso
    entre compatibilidade e descoberta/exploração (relevância fica fixa - ficar
    sabendo o que tá bombando não depende de quanto o usuário quer fugir da
    própria bolha); `discovery_level=0.5` (padrão) preserva os pesos base
    acima exatamente. `0.0` (Conservador) zera descoberta/exploração de vez;
    `1.0` (Explorador) dobra a soma de descoberta+exploração às custas de
    compatibilidade. `calcular_score` lê `perfil["discovery_level"]` em vez
    dos pesos fixos - mesmo motor, sem perfil separado (não é sobre o score
    absoluto de UM candidato subir, é sobre um candidato obscuro/de descoberta
    passar a RANQUEAR acima de um mainstream do mesmo gênero quando o usuário é
    Explorador, ver `tests/test_recomendador.py`). Antes, `discovery_level` só
    era persistido no perfil (`perfil.py`) sem efeito nenhum aqui.
- **`radar.py`** - gera a seleção semanal: aplica a composição padrão (5
  compatibilidade / 3 relevância / 2 descoberta / 1 exploração pra 10 músicas, seção
  7.3) com diversidade (máx. 1 faixa por artista) e um preenchimento em RODÍZIO entre
  categorias quando alguma fica sem candidato suficiente - nunca um top-up genérico
  por score puro, que deixaria a categoria de maior peso (compatibilidade) engolir
  sozinha toda folga das demais. Depois de selecionar a edição da semana, chama
  `pool.gerar_pool_incremental` com a lista RANQUEADA completa (antes da
  curadoria de diversidade) - reaproveita a mesma rodada de descoberta pro pool
  do `/caos`, zero chamada de rede extra.
- **`pool.py`** (novo, 2026-08-26) - reservatório pessoal maior (100-300
  candidatos, `TAMANHO_ALVO`) que o `/caos`/continuação consomem AO VIVO sem
  rede, ver seção dedicada abaixo.
- **`feedback.py`** - dois níveis BEM diferentes de sinal (pedido do usuário:
  "👍/👎 representam sinais fortes e permanentes... pular cedo, ouvir até o
  final são sinais fracos e acumulativos"):
  - **Forte** (`processar_feedback`/`processar_feedback_ao_vivo`, 👍/👎
    explícito) - ajuste maior de peso de gênero (`AJUSTE_POSITIVO=0.08`/
    `AJUSTE_NEGATIVO=-0.12`), aplicado na hora, delegado pra `perfil.
    ajustar_peso_genero`. Sempre chama `pool.remover_track` (só a faixa
    EXATA, nunca o artista inteiro - 2026-08-27, pedido do usuário: "um 👎
    em 1 musica n pode condenar todas desse artista. Assim como o like n
    aprova todas tbm, algumas eu gosto e outras nao"; `pool.
    invalidar_relacionados`, que removia o artista inteiro num 👎, foi
    removido por esse mesmo motivo).
  - **Fraco** (`processar_feedback_passivo`, tempo de escuta medido pelo
    ERIS) - um evento isolado NUNCA ajusta peso sozinho; só depois de
    `MINIMO_EVENTOS_FRACOS_PARA_AJUSTAR=3` sinais consistentes na mesma
    direção pro mesmo artista (`historico.contar_eventos_fracos_recentes`)
    é que vira um ajuste PEQUENO (`AJUSTE_PASSIVO_POSITIVO=0.03`/
    `AJUSTE_PASSIVO_NEGATIVO=-0.03`). Todo evento é logado bruto
    (`historico.registrar_evento_escuta`) mesmo quando não ajusta nada -
    dado guardado pra refinar o algoritmo depois sem ter perdido histórico.
- **`historico.py`** - evita repetição (seção 8) e registra feedback; redescoberta
  do Radar semanal permitida só após `DIAS_REDESCOBERTA` (90 dias, seção 9). Ganhou
  `foi_apresentada_alguma_vez` (SEM janela de dias - exclusão PERMANENTE, usada só
  pelo pool) e `obter_aprovadas`/`obter_desaprovadas` (dedup pela aparição mais
  recente de cada faixa). Log separado de eventos passivos em `eventos_escuta.json`.
- **`continuacao.py`** - ver seção "Continuação ao vivo" abaixo.

## Provedor musical (`echo/providers/`)

Abstração (`ProvedorMusical`) desacoplada de propósito (seção 17/princípio 7 da
seção 31 - "o núcleo do Modo DJ deve sobreviver à troca da integração musical").
Métodos: `buscar_faixa`, `obter_faixas_do_artista`, `obter_faixas_por_tag`,
`obter_lancamentos_novos`, `obter_faixas_em_alta`, `obter_reproduzidas_recentemente`,
`obter_top_faixas_usuario`, `obter_top_artistas_usuario`, `criar_playlist`,
`adicionar_faixa_playlist`, `tocar_faixa`.

### Deezer, MusicBrainz e ListenBrainz no lugar do Last.fm (0.7.0, 2026-12-06)

Em 2026-12 o Last.fm passou a responder `403`, erro 33 ("Pro Required"), a toda
chamada com a chave grátis do ECHO, inclusive o chart. Radar, Em alta, busca,
`/faixa/info` e gênero de artista novo pararam. `ProvedorDeezer`
(`providers/deezer.py`) junta três fontes abertas, nenhuma com chave:

| Uso | Fonte | Chamada |
|---|---|---|
| Busca e versão oficial | Deezer | `/search` |
| Top faixas do artista | Deezer | `/search/artist` + `/artist/{id}/top` |
| Artistas parecidos (pool) | Deezer | `/artist/{id}/related` |
| Chart global (`obter_lancamentos_novos`) | Deezer | playlist "Top Mundo" (`3155776842`) |
| Álbum e duração (`/faixa/info`) | Deezer | `/search` com `artist:"" track:""` |
| Gênero do artista | MusicBrainz | `/artist?query=` (tags filtradas pela lista oficial de gêneros, `/genre/all`) |
| Faixas por gênero | ListenBrainz | `/lb-radio/tags` + `/metadata/recording/` |

- Popularidade: `rank` do Deezer dividido por 10 mil (0 a 100). O chart global
  fica perto de 99; faixas oficiais medidas passam de 20 e uploads soltos ficam
  entre 2 e 10, por isso `versoes.MINIMO_POPULARIDADE_OFICIAL = 15`.
- Ritmo: o MusicBrainz aceita 1 pedido por segundo e o Deezer 50 a cada 5 s;
  `_Ritmo` espaça os pedidos entre threads. Para a busca e o chart não travarem,
  cada chamada resolve no máximo 5 gêneros novos; os outros voltam vazios e
  entram nas chamadas seguintes. `/generos` (SIREN) resolve até 50, com prazo
  de 20 s (`PRAZO_GENEROS_SEGUNDOS`, abaixo dos 30 s que o SIREN espera): o
  que passar do prazo volta vazio e é resolvido numa thread de fundo
  (`resolver_generos_em_segundo_plano`), para a próxima chamada achar no
  cache (0.8.0). Antes, 50 artistas novos levavam uns 55 s, o SIREN desistia
  e o log ganhava um traceback de `ConnectionResetError` por chamada.
- Cache de gênero em `data/cache_generos.json`, 90 dias, com o gênero antigo
  valendo quando a chamada falha; o `cache_generos_lastfm.json` antigo é lido
  como ponto de partida (as tags do Last.fm e do MusicBrainz têm o mesmo estilo).
- Identificador da faixa: `url` (link do Deezer, ou do MusicBrainz nas faixas
  por gênero), no lugar de `url_lastfm`.
- Histórico de escuta do usuário pelo ListenBrainz (0.8.0), ver "Histórico
  real de escuta" abaixo. O cadastro em lote de artistas continua.

### Bug real: `obter_faixas_por_tag` sempre devolveu lista vazia (2026-08-26)

Investigando "usei /caos... ela tocou apenas 1 musica, n mandou mais"
(também explicava a repetição relatada antes) - reproduzido: pedir
continuação semeada por "Olivia Rodrigo" devolvia `{"proxima": null}`.
Causa raiz teve DUAS camadas: (1) o usuário tinha dado 👎 numa faixa dela
antes, o que bloqueia CORRETAMENTE o artista inteiro
(`historico.artista_tem_feedback_negativo`) - comportamento certo; (2)
mas o candidato de FALLBACK por gênero (`obter_faixas_por_tag`, usado
quando o artista-semente está bloqueado) sempre devolvia lista vazia,
silenciosamente, então não sobrava candidato nenhum pra sugerir. Causa
raiz de (2): `tag.gettoptracks` devolve a lista dentro de `{"tracks":
{"track": [...]}}`, mas o código lia `{"toptracks": {...}}` (a chave de
`artist.gettoptracks`, um endpoint DIFERENTE - cada método do Last.fm
usa um wrapper próprio, apesar do nome parecido). Bug existia desde que
o método foi escrito - afetava TODA sugestão "por gênero" (descoberta/
exploração) do Radar semanal E da continuação ao vivo, não só esse caso.
Corrigido no `lastfm.py` (removido na 0.7.0), teste novo travava a chave certa.

### Por que Last.fm (não Spotify) - decisão de 2026-08-25

A implementação de referência original usou o Spotify (Client Credentials, sem
login), mas uma mudança de política da própria Spotify em fevereiro/março de 2026
(1) passou a exigir **assinatura Premium ATIVA** só pra manter o app de
desenvolvedor funcionando (se o Premium expirar, o app para) e (2) **removeu o
endpoint de "novos lançamentos"** (`GET /browse/new-releases`) sem substituto
oficial, junto com a busca em lote de artistas. Isso quebrava justamente a
"busca de lançamentos" da Fase 1, e criava um vínculo de pagamento recorrente
indesejado pra um projeto pessoal.

`ProvedorLastfm` (`providers/lastfm.py`) substituiu o Spotify: API gratuita, sem
assinatura, sem login de usuário, chave gerada em 2 minutos. Como a Fase 1 nunca
toca música de verdade (isso só entra na Fase 3, com login de usuário num
serviço de streaming), o Last.fm - que é puramente um serviço de
metadado/scrobbling - encaixa melhor que o Spotify já encaixava:
- `chart.gettoptracks` (chart global) alimenta `obter_lancamentos_novos` -
  aproximação honesta de "relevância atual" (Last.fm não tem conceito de data de
  lançamento, só de popularidade de reprodução).
- `artist.gettoptracks` alimenta `obter_faixas_do_artista` - substitui o hack
  `buscar_faixa('artist:"X"')` que a versão Spotify precisava, com um endpoint
  dedicado de verdade.
- `tag.gettoptracks` alimenta `obter_faixas_por_tag` (NOVO, não existia na
  versão Spotify) - candidato dedicado por gênero preferido, alimentando
  descoberta/exploração melhor do que só sobras do chart global.
- Popularidade normalizada em escala LOGARÍTMICA de `listeners` (contagem bruta,
  sem teto) pra 0-100, já que o Last.fm não tem um score de popularidade oficial
  como o Spotify tinha - aproximação documentada em `lastfm.py`.

### Histórico real de escuta e cadastro em lote (2026-08-25, Fase 2 antecipada)

Pedido do usuário: "ela consegue absorver minhas playlist do spotfy p saber
meus gostos?" - resolvido com 2 caminhos, sem precisar de OAuth do Spotify:

1. **`LISTENBRAINZ_USERNAME` no `.env`** (0.8.0; até a 0.6.1 era
   `LASTFM_USERNAME`, que o Last.fm passou a recusar) - se o usuário manda as
   escutas para o ListenBrainz (o Spotify se liga a ele nas configurações da
   conta), `obter_top_artistas_usuario`/`obter_top_faixas_usuario`/
   `obter_reproduzidas_recentemente` usam `/stats/user/<usuario>/artists`,
   `/stats/user/<usuario>/recordings` e `/user/<usuario>/listens`, públicos e
   sem chave. O período segue os nomes do Last.fm (`12month` vira `year`,
   `3month` vira `quarter` etc.). Estatística ainda não calculada (204, conta
   nova) e usuário inexistente (404) viram `ProvedorIndisponivel` com o
   motivo. Lê o histórico REAL de escuta - `core.perfil.importar_favoritos_do_historico`
   pesa cada gênero pela POSIÇÃO no ranking real (mais tocado = mais peso),
   nunca diminui um peso já mais alto (não apaga ajuste fino feito por
   feedback manual). **Achado real ao testar**: conexão scrobbling pode
   existir mas estar vazia (`playcount: 0`) se o usuário não tiver escutado
   nada desde que ativou - nesse caso não há dado real pra importar, e o
   sistema não inventa nada, só devolve lista vazia.
2. **Cadastro em lote sem scrobbling** (`/perfil/importar_artistas`) - o
   usuário cola uma playlist/lista de artistas em conversa, a LLM extrai os
   nomes REAIS do texto (tag `<CADASTRAR_ARTISTAS:nome1|nome2|...>` no repo
   da GAIA) e o ECHO resolve o gênero de cada um automaticamente
   (`provedor.resolver_generos`) - reaproveita `adicionar_artista_favorito`
   (peso FLAT por artista, diferente do caminho 1 - a ordem de uma playlist
   colada não representa "mais tocado primeiro" de verdade, seria desonesto
   fingir que representa).

Métodos de playlist/playback (Fase 3 - Last.fm não faz streaming, vai exigir
um provedor DIFERENTE, ex.: Spotify com OAuth de usuário de verdade) levantam
`ProvedorIndisponivel` com mensagem clara.

`ProvedorIndisponivel` é a única forma de falha esperada - nunca vira dado
inventado (seção 27: "nunca inventar músicas, artistas, datas ou métricas quando o
provedor não retornar informação confiável"). Sem credencial configurada, `GET
/status` já reporta isso antes de qualquer tentativa de Radar.

## Contrato HTTP (porta 8774, `echo/api_bridge.py`)

🔥 Toda rota exige `discord_user_id` (query pra GET, corpo pra POST) desde
2026-08-26 - omitido abaixo por brevidade em toda rota, exceto onde o
formato do parâmetro importa.

- `GET /status` - `{"provedor_configurado": bool, "username_vinculado": bool}`
  (única rota que NÃO exige `discord_user_id` - não é específica de pessoa).
  `username_vinculado` é verdadeiro quando há `LISTENBRAINZ_USERNAME` (0.8.0).
- `GET /perfil` - perfil musical completo dessa pessoa.
- `GET /perfil/aprovados` / `GET /perfil/desaprovados` (novo, 2026-08-26) -
  `{"aprovadas": [...]}`/`{"desaprovadas": [...]}`, lista curada por
  feedback explícito (`/musica aprovadas`/`/musica desaprovadas` do ERIS).
- `GET /perfil/artistas` (novo, 2026-09-26) - `{"artistas": [...]}`, nota,
  contagem de votos, estado (`normal`/`em_prova`/`rejeitado`) e faixas de
  prova pendentes de cada artista, maior nota primeiro (`artistas.resumo`).
- `GET /artista?nome=` (novo, 2026-09-26) - `{"nome", "nota", "estado",
  "curtidas", "descurtidas", "populares": [{"titulo", "artista",
  "popularidade"}]}` (`artistas.detalhes`). Tela do artista do SIREN.
- `GET /faixa/info?artista=&titulo=` (novo, 2026-09-26, sem
  `discord_user_id`) - `{"album", "duracao"}` (segundos) pelo Deezer (antes Last.fm
  `track.getInfo`), cache de 30 dias por faixa em memória do módulo, 2ª
  tentativa com título limpo. Colunas "Álbum"/"Duração" do SIREN.
- `GET /generos?artistas=A|B|C` (0.6.0, sem `discord_user_id`) -
  `{"generos": {nome em minúsculas: [tags]}}` pelo `resolver_generos` do
  provedor (cache de gênero em disco, até 50 artistas por chamada). Slide de
  gênero da Retrospectiva do SIREN. Responde em até uns 20 s: artista que não
  coube no prazo volta com lista vazia e aparece numa chamada seguinte (0.8.0).
- `GET /perfil/voto?titulo=&artista=` (novo, 2026-08-27) -
  `{"voto": "positivo"|"negativo"|null}` - se essa faixa já foi avaliada
  antes por essa pessoa (`historico.obter_voto`). Usado pelo ERIS pra
  mostrar "(👍)"/"(👎)" na mensagem de "tocando agora".
- `POST /perfil/artista_favorito` `{"nome", "genero"}` - também remove de
  rejeitados se estava lá.
- `POST /perfil/artista_rejeitado` `{"nome"}`.
- `POST /perfil/genero` `{"nome", "peso"}` - define (não ajusta) o peso de um
  gênero.
- `POST /perfil/discovery_level` `{"valor"}` (0.0-1.0).
- `GET /radar/atual?forcar=0|1` - devolve o último Radar já gerado hoje (a menos que
  `forcar=1`); gera um novo coletando chart global + faixas dos artistas favoritos +
  faixas por gênero preferido, e alimenta o pool incremental dessa pessoa
  (`pool.gerar_pool_incremental`). 503 com `{"erro", "radar": []}` se o provedor
  não estiver disponível.
- `GET /radar/historico?limite=N` - últimas N recomendações (mais recente primeiro).
- `GET /em_alta` (novo, 2026-09-06, seção 3.3 do ECHO_SPEC) - músicas
  atualmente relevantes, sem filtrar por compatibilidade pessoal. Mesma
  coleta do Radar (`obter_lancamentos_novos`), diversidade (máx. 1 por
  artista) e dedup de 90 dias compartilhado com o Radar. 503 com `{"erro",
  "em_alta": []}` se o provedor não estiver disponível.
- `GET /redescobertas?quantidade=N` (novo, 2026-09-06, seção 9 do ECHO_SPEC) -
  faixas aprovadas (👍) sem aparecer (recomendadas OU realmente ouvidas) há
  pelo menos 180 dias, mais esquecida primeiro. `quantidade` padrão 1
  (frequência deve ser baixa, seção 9). Só dados locais, nunca chama o
  provedor - não pode dar 503.
- `GET /descobertas?forcar=0|1` (0.9.0, seção 11 do ECHO_SPEC) -
  `{"semana": "AAAA-Wnn", "faixas": [...], "nova": bool}`, com
  `"gerando": true` enquanto a lista da semana é montada numa thread e
  `"vencida": true` quando as faixas são de uma semana anterior. Cada faixa
  tem o formato do Radar mais `categoria`. Nunca dá 503: sem lista nenhuma e
  com o provedor fora, volta `faixas: []`. Ver "Descobertas da semana".
- `POST /perfil/importar_historico` `{"limite"}` - seed do perfil a partir do
  histórico real de escuta (`LISTENBRAINZ_USERNAME` obrigatório). 503 com o
  motivo se não houver usuário ou o ListenBrainz ainda não tiver estatística.
- `POST /perfil/importar_artistas` `{"nomes": [...]}` - cadastro em lote de
  artistas favoritos (gênero resolvido automaticamente por artista).
- `POST /radar/feedback` `{"track_id", "feedback", "genero"}` - `feedback` é
  `"positivo"` ou `"negativo"`; `genero` vem de quem está mandando (a GAIA reenvia o
  que recebeu junto com a faixa no Radar).
- `POST /radar/proxima` `{"artista_atual", "titulo_atual", "excluir", "penalidades_sessao"}`
  - continuação ao vivo (ver seção abaixo). `excluir`: lista de
  "artista::titulo" já tocados na sessão atual. `penalidades_sessao` (opcional):
  dict de diversidade, ver `recomendador.py` acima.
- `POST /radar/semente` `{"excluir", "penalidades_sessao"}` - sugestão de
  PARTIDA sem faixa atual pra semear (`/caos` do ERIS, ver seção abaixo).
- `POST /radar/remover_voto` `{"artista", "titulo"}` (2026-10-12) - tira o
  voto da faixa (clicar de novo no 👍/👎 já marcado no SIREN): limpa o voto
  de todas as aparições no histórico, desfaz o ajuste de gênero e a nota do
  artista. Responde `{"removido": "positivo"|"negativo"|null}`.
- `POST /radar/feedback_ao_vivo` `{"artista", "titulo", "feedback", "abrir_prova"?}` -
  trocar de voto desfaz o anterior antes de aplicar o novo, e repetir o
  mesmo voto não conta 2x (2026-10-12).
  `abrir_prova` (opcional, padrão `true`, 2026-09-26): `false` só ajusta a
  nota do artista, sem abrir a regra das 5 chances - usado na importação de
  votos antigos pelo SIREN.
  botões 👍/👎 na mensagem de "tocando agora" do Modo Música (ERIS,
  2026-08-26). Diferente de `/radar/feedback`, não exige `track_id`
  pré-existente (a faixa pode nunca ter passado pelo Radar) - cria a
  entrada no histórico na hora se faltar, e resolve o gênero sozinho via
  `provedor.resolver_generos` (o ERIS só sabe artista/título, não gênero).
  Sempre tira a faixa exata do pool (`pool.remover_track`), nunca o
  artista inteiro.
- `POST /radar/feedback_passivo` `{"artista", "titulo", "fracao_tocada",
  "pulado", "momento_do_skip"}` (novo, 2026-08-26) - sinal fraco medido pelo
  ERIS (tempo de escuta). Devolve `{"ajustou_peso": bool, "negativo": bool}`
  - a maioria das chamadas não ajusta nada (evento isolado), só devolve
  `True` depois de um padrão consistente (ver `feedback.py` acima). Desde a
  0.10.0, escuta ouvida (sem pulo, ou com metade da faixa ou mais) também
  conta no contexto por hora (ver "Contexto por hora e dia da semana").

## Pool pessoal pré-calculado (`pool.py`, 2026-08-26)

Pedido do usuário, investigando "eu mandei varias playlists, ela n se
baseia nelas como meu gosto?": "prefiro pré-calcular o repertório do que
reconstruir recomendações toda vez que o comando é executado". Diferente do
Radar semanal (lote FECHADO de 10 músicas curadas com diversidade pra 1
edição), o pool é um reservatório MAIOR (100-300 por pessoa, `TAMANHO_ALVO`)
que `/radar/semente`/`/radar/proxima` consomem AO VIVO - **zero chamada de
rede no caminho crítico** entre uma faixa acabar e a próxima começar.

- **Nunca recriado do zero** (pedido explícito do usuário) -
  `gerar_pool_incremental` funde com o pool existente: atualiza score de quem
  já estava lá, adiciona os novos, remove quem já foi VOTADA
  (`historico.foi_votada`) ou não coube no `TAMANHO_ALVO` (mantém só os de
  maior afinidade). `consumir_proxima` também pula faixa votada que ainda
  esteja no pool.
- **Voto vence aparição** (2026-10-05) - a mesma faixa aparece várias vezes
  no histórico (cada vez que o pool a toca). O voto vigente é o da entrada
  mais recente COM voto (`historico._mais_recentes_por_track`); antes, a
  aparição nova sem voto apagava o 👍/👎 e a faixa voltava pro Caos.
- **Reaproveita a descoberta semanal do Radar** - `radar.gerar_radar` chama
  `gerar_pool_incremental` logo depois de ranquear, com a lista COMPLETA
  (antes da curadoria de diversidade da edição fechada) - o pool nunca
  dispara sozinho uma busca no provedor; quem varre o Last.fm continua
  sendo só o Radar (1x/semana) ou a descoberta de emergência abaixo
  (fallback raro).
- **Cada candidato guarda por que foi recomendado** (`origem`, `artista_
  semente`, `afinidade`, `descoberto_em`) - explicabilidade/depuração.
- `consumir_proxima` - SORTEIA entre as `TAMANHO_TOPO_SORTEIO` (5) de maior
  score (`afinidade + boost de proximidade da semente - penalidade de
  diversidade de sessão`) e registra em `historico` (reason="pool", sem
  voto ainda) - alimenta o dedup de 90 dias do Radar semanal. 🔥 **NÃO
  remove do pool** (2026-08-26, pedido do usuário: "Musicas sem voto não
  saem do pool") - tocar sem avaliar não é sinal de rejeição nem de
  aprovação; dedup de CURTO prazo (não repetir na mesma sessão) já é
  resolvido por `excluidos_sessao`, de quem chama. 🔥 **Sorteio, não
  `max()` estrito** (2026-08-27, achado real em produção: com o pool
  cheio, `/caos` em sessões NOVAS - exclusão vazia - sempre devolvia a
  MESMA faixa de maior afinidade, já que ela nunca sai do pool sozinha) -
  `random.choice` entre o topo preserva "prefere afinidade alta" sem virar
  sempre a mesma escolha.
- `remover_track` - sai do pool assim que a faixa EXATA recebe um voto
  (👍 ou 👎, chamado por `feedback.py` em toda avaliação explícita) - só
  ELA, nunca mexe em mais nada do mesmo artista. 🔥 **`invalidar_
  relacionados` removido (2026-08-27)** - existia até então pra remover
  TODO o artista do pool num 👎, mas o usuário apontou que isso "condena"
  faixas do mesmo artista que ele nunca ouviu/avaliou: "um 👎 em 1 musica
  n pode condenar todas desse artista. Assim como o like n aprova todas
  tbm, algumas eu gosto e outras nao". Voto (qualquer direção) agora fica
  estritamente por FAIXA - o único jeito de rejeitar um artista inteiro é
  a ação explícita e deliberada `perfil.adicionar_artista_rejeitado`
  (`disliked_artists`, seção "Contrato HTTP"), nunca inferido de um voto
  numa única música.

### Reabastecimento de emergência em background (2026-08-28)

Achado real investigando "/caos esta tocando apenas as musicas aprovadas
[depois de um tempo]": o pool pessoal de um usuário tinha só **29
candidatas** sem voto (bem abaixo do `TAMANHO_ALVO`=200), enquanto o ERIS
mantém até ~110 faixas excluídas de uma vez numa sessão longa (histórico de
sessão até 50 + fila lógica reservada até 50 + streams prontos até 10, ver
`ARQUITETURA.md` do [Project ERIS](../../Project-ERIS)). Assim que as 29
eram tocadas/reservadas, `consumir_proxima` passava a devolver `None`
sempre - a Camada 1 (pool) ficava presa vazia pelo resto da sessão inteira,
e o `/caos` nunca saía da Camada 2 (aprovadas) até a próxima rodada semanal
do Radar regenerar o pool.

Corrigido com uma fonte de descoberta NOVA, independente do Radar semanal
(pedido explícito do usuário - "a geração semanal pode continuar existindo
como manutenção preventiva, mas não pode ser a única forma de abastecer o
pool"):

- `consumir_proxima` calcula `candidatos_validos` (pool menos
  `excluidos_sessao` - exatamente "quantidade disponível" pro usuário) e,
  se ficar abaixo de `MINIMO_DISPONIVEL` (20), dispara `reabastecer_pool`
  numa THREAD separada (`_acionar_reabastecimento_background`) - o ECHO é
  um `HTTPServer` de thread única (`api_bridge.py`), então "não bloquear a
  reprodução" aqui significa literalmente não segurar essa thread com
  chamadas de rede. A checagem NÃO impede de devolver o que ainda sobra no
  pool - só garante que uma pesquisa nova já começou.
- `reabastecer_pool` usa os ARTISTAS das músicas **aprovadas** do usuário
  como sementes (pedido explícito - fonte deliberadamente diferente do
  perfil geral de favoritos/gêneros que já alimenta o Radar semanal),
  busca até `LIMITE_FAIXAS_POR_SEMENTE` (15) faixas por artista
  (`obter_faixas_do_artista`), filtra quem já está no pool/já foi votada/já
  está excluída pela sessão atual, rankeia com o MESMO motor determinístico
  (`recomendador.ranquear`) e tenta juntar `META_REABASTECIMENTO` (30)
  candidatas novas, avançando pra próxima semente se uma não render o
  suficiente. Dedup por `url_lastfm` (aproximação de "ID da plataforma" -
  Last.fm não tem um ID numérico estável de faixa) com fallback pro
  `artista::título` normalizado de sempre.
- **Incremental de verdade** - grava no `pool_musical.json` a cada semente
  resolvida (não acumula em memória até o fim da busca inteira), então uma
  sessão presa na Camada 2 já pode voltar a consumir do pool assim que a
  primeira leva entrar, sem esperar todas as sementes.
- `_reabastecendo` (set + lock) impede disparar 2 pesquisas em paralelo pro
  MESMO usuário - o ERIS chama `consumir_proxima` várias vezes seguidas
  reabastecendo a própria `fila_logica`, então sem essa guarda cada chamada
  nessa janela criaria uma thread nova.
- `_lock_arquivo` (novo) protege toda leitura-modifica-grava de
  `pool_musical.json` - antes desta feature só a thread principal do
  `HTTPServer` mexia nesse arquivo (single-threaded, sem risco de corrida);
  agora a thread de reabastecimento pode escrever ao mesmo tempo que um
  voto/feedback ao vivo (`remover_track`) ou uma geração semanal
  (`gerar_pool_incremental`) - sem o lock, um load-modifica-grava
  concorrente perderia a escrita de um dos dois lados.
- Log de cada rodada (`print`, prefixo `[ECHO]`): quando começou, quanto
  levou, quantas faixas foram analisadas/descartadas/adicionadas -
  validado ao vivo contra a API real do Last.fm (pool do dono foi de 29
  pra 59 candidatas numa rodada de ~3s).
- Nenhuma mudança precisou entrar em `continuacao.py` - a Camada 2
  (aprovadas) já era só um fallback consultado quando a Camada 1 devolve
  `None`; assim que o reabastecimento grava candidatas novas no arquivo, a
  PRÓXIMA chamada a `consumir_proxima` já enxerga isso e volta a priorizar
  o pool sozinha, sem nenhum estado de sessão pra resetar.

### Reabastecimento por artistas parecidos (2026-10-06)

Achado real (log do ECHO): "600 analisadas, 600 descartadas, 0
adicionadas" a cada rodada. Buscar só as top faixas dos artistas curtidos
devolvia músicas que a pessoa já tinha votado, e o Caos do SIREN secava. Mudou:

- `_artistas_para_buscar`: para cada artista curtido, primeiro até
  `LIMITE_SIMILARES_POR_SEMENTE` (5) artistas parecidos
  (`provedor.obter_artistas_similares`, Last.fm `artist.getsimilar`),
  depois o próprio artista. Artista rejeitado (regra das 5 chances) é pulado.
- No máximo `MAXIMO_POR_ARTISTA_REABASTECIMENTO` (3) faixas por artista por
  rodada, pra o pool não virar um artista só. `META_REABASTECIMENTO` subiu
  de 30 para 50.
- "Já conhecida" usa `historico.chave_frouxa` (sem parênteses, sem trecho
  depois de " - " ou "feat."): variante ao vivo/remix de música votada
  também é descartada.
- Toda rodada começa limpando do pool as faixas já votadas.

Validado contra o Last.fm real: rodada de 20s, 300 analisadas, 50
adicionadas, de 20 artistas diferentes.

## Continuação ao vivo (Modo Música do ERIS, 2026-08-25)

Pedido do usuário: "quero q alguem seja meu dj exclusivo... qnd eu pedir uma
musica, ele continue tocando outras em sequencia na mesma vibe". Diferente
do Radar semanal (lote fechado de 10 músicas), `echo/core/continuacao.py`
devolve UMA sugestão por vez, semeada pela faixa que está tocando AGORA
numa call de verdade (quem toca é o [Project ERIS](../../Project-ERIS) -
o ECHO nunca sabe o que é YouTube/Discord, só devolve `{"artista",
"titulo"}`).

🔥 **Reescrito (2026-08-26) pro pool pré-calculado** - fallback em camadas
(pedido do usuário): **pool pessoal → descoberta emergencial síncrona (rede,
só quando o pool falhar) → None**.

🔥 **Sem camada de aprovadas (2026-10-06)** - até então havia uma camada
entre o pool e a descoberta emergencial que sorteava entre as músicas com
👍. Numa sessão longa do Caos o pool ficava sem faixa livre e o Caos
passava a tocar curtidas, o que o usuário não quer ("tá tocando uma
favorita"). Removida; a descoberta emergencial também passou a filtrar
faixa já votada (`_filtrar_novas`, mesma `chave_frouxa` do pool). Cada
sugestão vai pro log com a camada de onde veio (`[ECHO] Caos (camada) ->
Artista - Título`; o pool loga `[ECHO] Pool -> ...` com quantas faixas
estão disponíveis).

A camada 1 não faz chamada de rede nenhuma; a camada 2 (`sugerir_
proxima`) trata o artista/gêneros da faixa atual como preferência FORTE só
pra essa sugestão (perfil efetivo, cópia em memória, nunca persistida) -
mesmo raciocínio de antes, agora só acionado como último recurso.

**`/caos` do ERIS (2026-08-26)** - pedido do usuário: "ERIS entra no canal
de voz do usuário e inicia uma sessão musical contínua... sem exigir
artista, gênero, música ou qualquer outra referência inicial".
`sugerir_semente` segue a mesma cadeia de camadas (pool →
`obter_lancamentos_novos` como único fallback de emergência, sem boost
artificial de perfil). Funciona mesmo com perfil TOTALMENTE vazio - o
chart global sozinho já supre candidato via relevância/exploração na
camada 3, e o pool geralmente resolve sozinho depois da 1ª rodada semanal.

### Bug real: `/caos` repetia a mesma música em sessões diferentes, com o pool vazio (2026-08-27)

Confirmado em produção: `/caos` chamado 3x seguidas (3 sessões separadas)
devolveu "Counting Stars - OneRepublic" como semente TODA vez. Causa raiz:
o pool pessoal do dono ainda estava com **0 candidatos** (nunca gerado
desde a migração pro formato por pessoa - só populado por uma rodada do
Radar semanal ou `forcar=1`), então a camada 1 sempre falhava e caía pra
camada 2 (aprovadas). `_primeira_aprovada_nao_excluida` (antigo nome)
sempre devolvia a PRIMEIRA entrada não excluída da lista - como cada
`/caos` é uma sessão NOVA (exclusão de sessão reseta), e "Counting Stars"
era a primeira faixa aprovada em ordem de inserção no histórico, ela
vencia sempre. Renomeada pra `_aprovada_aleatoria_nao_excluida` -
`random.choice` entre TODAS as elegíveis, não só a primeira. O problema
de fundo (pool vazio) se resolve sozinho assim que o Radar rodar 1x pro
dono; o sorteio é só pra a camada de emergência não parecer travada
enquanto isso não acontece.

**Latência (2026-08-26, achado real: "Caos esta demorando para iniciar")**
- antes desta reescrita, `/radar/semente` chamava `_coletar_candidatos` com
até 16 chamadas sequenciais ao provedor (~9.8s), bloqueando uma interação
AO VIVO do Discord. Com o pool, o caminho NORMAL não faz rede nenhuma -
praticamente instantâneo; só a camada 3 (rara) ainda paga esse custo,
reduzido separadamente (`max_artistas=1, max_generos=3, limite_geral=15`
dentro de `continuacao.py`, não mais em `api_bridge.py::_coletar_
candidatos`, que agora só serve o Radar semanal).

## Pontuação por artista e regra das 5 chances (`artistas.py`, 2026-09-26)

Pedido do usuário: "cada artista ter uma pontuação, e cada curtida influenciar nela. Mas ao mesmo tempo não quero matar um artista completamente após 1 deslike, se eu não curtir uma música dele, você ainda pode mandar as 5 músicas mais populares dele, se eu não curtir nenhuma, aí você não o recomenda mais".

Antes disso, uma curtida só tirava a faixa do pool e dava um ajuste pequeno no peso do gênero principal. O bônus forte de afinidade (+0,4) valia só para artistas favoritos cadastrados, e a afinidade gravada no pool nunca mudava depois que a faixa entrava. Uma curtida de hoje quase não mudava o que tocava hoje.

**Nota.** Cada artista tem, por pessoa, uma nota de -1 a +1, começando em 0. Curtida: `nota += 0.25 * (1 - nota)`, com retorno decrescente. Descurtida: `nota -= 0.2`, com piso em -0,8 (-1 é exclusivo da rejeição). Sem registro, favorito cadastrado vale 1,0 e o resto vale 0.

**Onde a nota entra.**

- Ranking (`recomendador._compatibilidade`): `+0.4 * nota` quando positiva e `-0.3 * |nota|` quando negativa. Favorito sem voto mantém exatamente o +0,4 de antes.
- Sorteio do pool (`pool.consumir_proxima`): `+0.25 * nota` na ordenação, calculado na hora. É isso que faz uma curtida valer já na próxima sugestão, sem regravar o pool.

**Estados.**

1. `normal`: recomendado conforme a nota.
2. `em_prova`: aberto por uma descurtida quando o artista tem zero curtidas e não é favorito. O ECHO busca as faixas mais populares dele (`provedor.obter_faixas_do_artista`, Last.fm `artist.gettoptracks`) e separa as 5 primeiras que ainda não foram curtidas nem são a faixa que acabou de levar descurtida. As que já tinham descurtida contam como chance gasta. Sem provedor disponível, a prova não abre e é tentada de novo na próxima descurtida.
3. `rejeitado`: todas as faixas da prova levaram descurtida. Nota vai a -1 e o artista sai do pool, do ranking e das aprovadas sorteadas na camada 2. É permanente (decisão do usuário), mas uma curtida numa música dele (por exemplo, achada na busca) o devolve a `normal`.

**Como as faixas de prova são servidas.** `artistas.proxima_faixa_de_prova` roda antes das camadas de `continuacao.sugerir_proxima`/`sugerir_semente`. Um contador por pessoa faz entrar uma faixa de prova a cada `INTERVALO_PROVA` (5) sugestões, a menos servida primeiro. Só descurtida explícita gasta chance (decisão do usuário: pular ou ouvir sem votar não conta). Uma faixa servida `MAX_VEZES_SERVIDA` (2) vezes deixa de ser servida, mas ainda aceita descurtida, porque pode estar tocando naquele momento. No ciclo seguinte, se só sobrarem faixas assim, a prova termina sem rejeitar. Sem esse limite, uma faixa que a pessoa só ouve sem votar voltaria para sempre.

**Notas iniciais.** A primeira leitura de cada pessoa reconstrói as notas a partir dos votos que já existem no histórico, na ordem em que aconteceram, sem abrir prova. `feedback.py` carrega as notas antes de gravar o voto no histórico; sem isso, a reconstrução do primeiro voto já incluiria o próprio voto, e ele contaria duas vezes (achado nos testes).

**Diversidade na sessão.** O desconto por artista repetido subiu de 0,15 para 0,25 no mesmo dia. Com a fila do Caos do SIREN encadeando pedidos (cada sugestão semeada pela anterior), o bônus de "mesmo artista da faixa atual" (+0,3) vencia o desconto até a terceira repetição. Com 0,25, a terceira seguida já sai atrás de outras opções.

## Versões derivadas trocadas pela oficial (`versoes.py`, 2026-10-17)

Pedido do usuário: "tem como fazer o siren recomendar as musicas oficiais em vez desses nightcore e amv? Msm eu dando varios deslikes seguido, ainda recomenda eles. A black betty msm eu curto, mas tem de ser a certa".

**Causa.** No Last.fm, o canal do YouTube que subiu o nightcore/AMV aparece como "artista" ("BLEACH AMV", "PluggedToNightcore", "HD Nightcore"). Três coisas somavam:

1. Cada canal é um artista diferente, então a descurtida num deles não afetava os outros.
2. A descurtida num canal sem curtidas abria a regra das 5 chances: o ECHO separava mais 5 faixas daquele canal e as intercalava no Caos. Descurtir trazia mais nightcore.
3. O reabastecimento de 2026-10-16, semeado por curtidas que ainda eram AMV (trocadas pela oficial em 2026-10-17, só nos dados), colocou 25 faixas de canal no pool.

**Regra.** `versoes.eh_derivada(artista, titulo)` reconhece o canal pelo nome ("amv"/"nightcore" valem como trecho, porque vêm colados, como em "VermillionAMV") e o título por palavra inteira (nightcore, nightstep, AMV, anime MV, sped up, slowed, 8D audio...). Faixa derivada nunca entra no Caos como está:

- `versoes.oficializar` troca cada candidato derivado pela versão oficial: limpa o título (`titulo_limpo`), busca no Last.fm (`track.search`, sem resolver gênero de cada resultado) e aceita o primeiro resultado que não seja derivado, com pelo menos 1.000 ouvintes e o mesmo título (ou o título contido na busca junto com o nome do artista, caso de "Move - Thousand foot krutch"). O texto entre colchetes ("[Pegboard Nerds]") é tentado antes como pista do artista, porque título curto sozinho cai no artista mais ouvido com esse nome. Sem resultado confiável, a faixa sai.
- Aplicado na coleta do Radar (`api_bridge._coletar_candidatos`), no reabastecimento do pool e na descoberta emergencial do Caos.
- O reabastecimento não busca top faixas de artista derivado, não usa canal como semente e, na limpeza do pool, troca as derivadas que já estavam lá pela oficial (fora do `_lock_arquivo`, por ser rede), mantendo a afinidade.
- `pool.consumir_proxima` ignora derivada que tenha sobrado no pool.
- Canal derivado não entra em prova, e uma prova já aberta para canal não é mais servida.

Limitação conhecida: título de uma palavra só e sem pista ("Impossible", "Runnin") vira a versão mais ouvida no Last.fm, que pode não ser a usada no vídeo. Na validação com o pool real, 19 das 25 viraram oficiais e 6 saíram por falta de resultado confiável.

## "Que música é essa?" (`identificar.py`, 2026-12-04)

A GAIA pergunta pela rota `POST /identificar` (`{"discord_user_id", "segundos"}`, padrão 10, entre 3 e 20). Resposta: `{"faixa": {titulo, artista, album, ano, capa, link, voto} | null, "motivo": null | "sem_saida" | "silencio" | "nao_reconhecida" | "erro_shazam"}`.

- **Captura:** loopback WASAPI pela biblioteca `soundcard`. Todas as saídas são gravadas em paralelo e vale a de maior volume (RMS), porque a saída padrão nem sempre é a que toca: no PC do usuário a padrão é o VB-Cable, repassado ao fone G06. Saída com erro (em uso exclusivo, desconectada) fica de fora sem derrubar o pedido. Abaixo de RMS 0,002 o resultado é `silencio` e o Shazam não é chamado.
- **COM no Windows:** o `soundcard` inicia o COM só na thread que o importa. Cada pedido HTTP roda numa thread nova, então `_iniciar_com` chama `CoInitializeEx` em cada uma, sempre depois da importação (antes dela, a importação falha com `S_FALSE`).
- **Identificação:** `shazamio` (API não oficial do Shazam, sem chave). O WAV mono de 16 bits é montado em memória, sem `ffmpeg`. Tempo limite de 20 s por chamada, porque as novas tentativas internas do `shazamio` já levaram 105 s num teste. Sem reconhecimento, uma segunda gravação.
- **Escolha do serviço (teste de 2026-12-04):** o `shazamio` acertou 3 de 4 trechos de 10 s de uma trilha do Clair Obscur, inclusive com volume a 30% e ruído, em 0,4 a 1,6 s. AcoustID/Chromaprint ficou de fora porque precisa de trechos longos e limpos da gravação original. AudD é pago.
- **Curtir depois:** o ECHO só identifica. Quando o usuário aceita, a GAIA vota pela rota que já existia, `POST /radar/feedback_ao_vivo` com `positivo`, e o SIREN puxa a curtida para "Músicas Curtidas" na sincronização de votos.

## Persistência (`data/`, gitignored)

`perfil.json`, `historico_recomendacoes.json`, `eventos_escuta.json`, `radar_estado.json`, `pool_musical.json`, `artistas.json` e `cache_generos_lastfm.json`. Os arquivos de perfil, Radar, pool e artistas usam o formato `{discord_user_id: {...}}`. A migração do formato antigo (um perfil só) foi removida na 0.4.0.

### Gravação segura (`core/armazenamento.py`, 2026-11-09)

Problema: cada módulo gravava com `open(..., "w")` e devolvia vazio quando a leitura falhava. Uma queda no meio da gravação deixava o arquivo cortado, a leitura seguinte devolvia vazio e a próxima gravação apagava tudo, sem cópia. O histórico de 2,8 MB era regravado a cada sugestão, então a janela de risco se repetia o tempo todo.

Toda leitura e gravação de `data/` passa por `armazenamento.carregar` e `armazenamento.salvar`:

- a gravação vai para `<arquivo>.tmp` (com `fsync`) e entra no lugar com `os.replace`;
- o conteúdo anterior vira `<arquivo>.bak`;
- antes da primeira gravação do dia, o arquivo é copiado para `data/backups/<nome>.<AAAA-MM-DD>.json`; ficam as 7 cópias mais recentes de cada arquivo;
- arquivo ilegível ou ausente é restaurado do `.bak`; sem cópia boa, ele é renomeado para `.corrompido-<data-hora>` e o módulo começa vazio, com aviso no log.

Decisão: manter JSON em vez de trocar por SQLite. Os arquivos são pequenos depois da compactação, os scripts de manutenção já leem JSON e a troca atômica com cópias resolve o risco de perda. SQLite continua sendo a saída se o histórico voltar a crescer.

### Cache e índice do histórico

`historico_recomendacoes.json` e `eventos_escuta.json` ficam em cache na memória (`cache=True`). O cache é conferido pelo tamanho e pela data de modificação do arquivo a cada leitura, então uma edição feita por fora (script de manutenção) é percebida sem reiniciar. Isso evita o cache velho que já causou erro no HESTIA e no MOIRAI. Os demais arquivos são pequenos e continuam lidos do disco a cada chamada.

`historico._indice` monta, por pessoa, o voto vigente de cada faixa e a data da última recomendação. O índice é refeito só quando o arquivo muda. Antes, `foi_recomendada_recentemente` e `foi_votada` reliam o arquivo inteiro a cada chamada, e o ranking chama uma delas por candidato.

### Histórico sem repetição sem voto

`registrar_recomendacao` atualiza a entrada mais recente da faixa quando ela ainda não tem voto (data, motivo, `aparicoes` + 1) e a leva para o fim da lista. Entrada com voto nunca é alterada. Por pessoa e faixa ficam no máximo duas entradas: a mais recente com voto e a mais recente de todas. Isso preserva tudo o que as consultas usam: voto vigente, data da última aparição e ordem de `obter_historico`.

`historico.compactar()` roda quando o ECHO sobe e aplica a mesma regra ao que já estava gravado. Antes de gravar, copia o arquivo para `historico_recomendacoes.antes-compactacao-<data>.json`.

### Threads e travas

`api_bridge.py` usa `ThreadingHTTPServer` (uma thread por pedido) desde a 0.4.0. As menções a "thread única" nas seções mais antigas deste documento descrevem o estado anterior.

- `armazenamento.LOCK` é a trava única da persistência, reentrante. Toda função que lê, altera e grava segura essa trava. `pool._lock_arquivo` e `artistas._lock` apontam para ela.
- `feedback._lock_votos` aplica um voto por vez. Ela é pedida antes de `LOCK` e nunca o contrário.
- Chamada de rede nunca roda com `LOCK` presa. A busca das faixas de prova (`artistas._buscar_faixas_para_prova`) acontece antes de a trava ser pedida.

### Respostas de erro da ponte HTTP

Toda rota passa por `_API._atender`. `ProvedorIndisponivel` que a rota não trata vira `503` com `{"erro": ...}`. Qualquer outra exceção vira `500` com `{"erro": "erro interno: ..."}` e o rastro vai para o log. Número inválido em `limite`, `quantidade`, `peso` ou `valor` vira o valor padrão da rota.

## Descobertas da semana (`descobertas.py`, 0.9.0)

A playlist "Descobertas" da seção 11 do ECHO_SPEC. O plano antigo era salvar
uma playlist numa conta de streaming (Spotify com OAuth); em 2026-12-08 o
usuário escolheu um mix local do SIREN, porque a API do Spotify exige Premium
desde 2026-02 e o SIREN já tem playlists e mixes. O ECHO monta a lista e o
SIREN a guarda e mostra.

- Uma lista por semana ISO (`semana_atual`), em `data/descobertas.json`.
  Pedido na mesma semana devolve a guardada, menos as faixas que levaram voto.
- Candidatos: até 4 parecidos (Deezer `related`) de cada um dos 15 primeiros
  favoritos e artistas curtidos, 3 faixas de cada, mais 15 faixas de cada um
  dos 6 gêneros preferidos (rádio por tag do ListenBrainz). Ficam de fora os
  artistas conhecidos: favoritos, rejeitados, com registro em `artistas.json`,
  com escuta em `eventos_escuta.json` ou com faixa curtida.
- Seleção pelo `recomendador.ranquear` (o mesmo do Radar, com o dedup de 90
  dias), score mínimo 0.05, uma faixa por artista, até 30.
- As escolhidas são registradas no histórico (`category: descobertas`), o que
  impede a repetição na semana seguinte e no Radar.
- Medido ao vivo: 181 candidatos e 30 faixas em 182 s, quase tudo na
  resolução de gênero de artista novo (MusicBrainz, 1 pedido por segundo).
  Por isso `pedir_descobertas` gera numa thread (uma por pessoa) e responde
  na hora; o cliente pergunta de novo depois.
- Provedor fora: com lista anterior, ela volta com `vencida`; sem nenhuma,
  `obter_descobertas` levanta `ProvedorIndisponivel` e a rota devolve lista
  vazia com `gerando`.

## Contexto por hora e dia da semana (`contexto.py`, 0.10.0)

Seção 10 do ECHO_SPEC. O usuário escolheu em 2026-12-08 hora e dia da
semana como contexto, em vez de um sinal de atividade vindo da GAIA (jogo
aberto, chamada), que exigiria rota nova do lado dela.

- Oito períodos: madrugada (0h a 5h), manhã (6h a 11h), tarde (12h a 17h) e
  noite (18h a 23h), em dia útil ou fim de semana (`periodo`).
- Contagens em `data/contexto.json`: por pessoa e período, `_escutas` e
  quantas vezes cada gênero apareceu (até 3 gêneros do artista por escuta).
  A hora é a da chegada do `/radar/feedback_passivo`, que o SIREN manda ao
  fim de cada faixa.
- Ajuste de um gênero no período: `participação no período / participação
  geral - 1`, limitado a [-1, 1], com a participação no período suavizada
  por 40 escutas fictícias na proporção geral (`ESCUTAS_PRIOR`). Sem a
  suavização, metade dos gêneros dos dados reais batia em +1 ou -1. Período
  com menos de 30 escutas devolve `{}`; gênero com menos de 20 escutas no
  total fica de fora.
- Onde entra: só no sorteio do pool (`pool.consumir_proxima`, peso 0.2 sobre
  o maior ajuste positivo dos gêneros da faixa, ou o mais negativo se não
  houver positivo). A `afinidade` gravada no pool fica sem contexto, senão
  carregaria a hora em que o pool foi gerado. Radar e Descobertas são listas
  da semana e não usam contexto.
- `echo/importar_contexto.py` refaz as contagens de uma pessoa a partir do
  `historico_local.jsonl` do SIREN (escuta com hora e com 30 s ou mais, ou
  sem o campo `segundos`). Rodar com o ECHO parado, porque o processo dele
  também grava o arquivo.
- Limite conhecido: quase todo o histórico do SIREN vem do Caos, então o
  contexto aprende em parte com o que o próprio ECHO escolheu. O peso
  pequeno (0.2) e o voto, que continua valendo mais, seguram esse efeito.

## O que fica pendente (ver `TODO.md`)

Nenhuma fase do ECHO_SPEC em aberto. `criar_playlist`,
`adicionar_faixa_playlist` e `tocar_faixa` na abstração `ProvedorMusical`
continuam sem implementação e não vão ganhar uma: o playback é do SIREN e do
ERIS, e a playlist Descobertas é guardada pelo SIREN.

## Integração com a GAIA (feita no repo dela)

`integrations/echo_client.py` (mesmo padrão de `hestia_client.py`) + tag
`<RADAR_MUSICAL>` (`core/tools/handlers.py`) pra o usuário poder pedir o Radar em
conversa, `garantir_echo_rodando()` subindo o processo automaticamente no boot
da GAIA (`integrations/iris_bridge.py`, mesmo padrão do ERIS), e entrega
PROATIVA semanal via Agendador Diário
(`run.py::_verificar_e_executar_radar_musical_semanal`, opt-in, desligada por
padrão) - toggle + horário configuráveis no Painel (Notificações -> "🎧 Radar
Musical"). A entrega proativa usa `resumir_com_ia` pra apresentar a seleção com
a persona (nunca inventa música/artista - só sintetiza a partir do Radar real);
a tag sob demanda continua disponível independente desse toggle, gatilhada só
por `echo_client.esta_configurado()`.

Desde a GAIA 0.205.0, `<RADAR_MUSICAL:em_alta>` e `<RADAR_MUSICAL:redescobrir>` trazem `/em_alta` e `/redescobertas` para a conversa (`echo_client.obter_em_alta`/`obter_redescobertas`).

Desde 2026-12-04, as tags `<QUE_MUSICA>` e `<CURTIR_MUSICA>` usam `POST /identificar` e `POST /radar/feedback_ao_vivo` (ver "Que música é essa?" acima).

## Por que o ECHO não é um player (plano do player leve, descartado)

Um plano antigo previa transformar o ECHO em player próprio: fila e estado autoritativos dentro dele, MPV como mecanismo de áudio, SQLite no lugar dos JSONs, resolvedor de fontes e um desktop Tauri. Nenhuma fase desse plano foi implementada no ECHO, e o arquivo `PLANO_ECHO_PLAYER_LEVE.md` saiu do repositório.

A decisão que ficou: o ECHO continua sendo só inteligência musical, e o player é o Project SIREN, outro repositório. O SIREN tem fila, biblioteca, favoritos, playlists, MPV e o resolvedor, e usa o ECHO por HTTP como camada opcional. A separação evita que o ECHO cresça com interface e áudio, mantém o processo dele leve e deixa o ERIS fora de qualquer infraestrutura de reprodução comum. Os princípios do plano que seguem valendo: nada de Electron, nada de polling rápido nem efeitos permanentes, e nenhum código GPL ou AGPL copiado de projetos estudados.

## Logs

`echo/registro.py` (cópia do modelo da CLIO, 0.5.1) grava em `%LOCALAPPDATA%\Ecossistema\ECHO\Logs\AAAA-MM-DD.log`, um arquivo por dia, 30 dias de retenção e limpeza ao iniciar. Linha no formato `AAAA-MM-DD hh:mm:ss,mmm NÍVEL módulo: mensagem`, com traceback completo nos erros. `print`, stderr e exceções não tratadas também vão para o log, porque o ECHO roda com `pythonw`. Só `echo/main.py` chama `registro.configurar("ECHO")`. Antes da 0.5.1, `echo/runtime_log.py` espelhava stdout e stderr em `logs/` dentro do repositório, sem limpeza.

## Segurança (0.10.1)

Escutar em `127.0.0.1` não basta: uma página qualquer aberta no navegador do PC também alcança a porta. O componente `guarda-local` (`echo/guarda_local.py`, fonte na GAIA) confere cada pedido antes da rota: `Host` tem de ser `127.0.0.1`, `localhost` ou `[::1]`; `Origin`, quando vem, tem de ser a própria página; e `Sec-Fetch-Site` de outra origem é recusado. Programa local não manda esses dois últimos e passa. Resposta da recusa: 403 com JSON.
