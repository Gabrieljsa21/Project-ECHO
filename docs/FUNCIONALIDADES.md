# Funcionalidades do ECHO

Estado atual, conferido no código. O histórico de mudanças fica no `CHANGELOG.md`. O ECHO não tem interface gráfica nem toca áudio: é um serviço local (`127.0.0.1:8774`) consumido pela GAIA, pelo ERIS e pelo SIREN. O contrato de cada rota está em `docs/ARQUITETURA.md`, seção "Contrato HTTP".

## Perfil musical

- Um perfil por pessoa, identificado pelo `discord_user_id`: artistas e gêneros favoritos, artistas rejeitados, peso por gênero e nível de descoberta (de 0.0, conservador, a 1.0, explorador).
- O nível de descoberta muda de verdade o ranking: em 0.0 o peso de descoberta e exploração zera, em 1.0 o peso de descoberta e exploração dobra.
- Cadastro de artista favorito, artista rejeitado, peso de gênero e nível de descoberta por rota própria.
- Cadastro em lote de artistas, que o ECHO resolve em gêneros sozinho.
- Importação do histórico real de escuta pelo ListenBrainz (0.8.0): com `LISTENBRAINZ_USERNAME` no `.env`, os artistas mais ouvidos viram favoritos, com peso de gênero pela posição no ranking. Sem usuário, a rota responde indisponível com o motivo.

## Radar Musical

- Edição semanal de 10 músicas: 5 de compatibilidade, 3 de relevância, 2 de descoberta e 1 de exploração, com no máximo uma faixa por artista.
- A GAIA decide quando gerar. A rota devolve o Radar do dia, ou gera um novo com `forcar=1`.
- Sem internet, o Radar vem vazio, e o ECHO nunca inventa faixa para preencher.
- Histórico das recomendações recentes, para não repetir faixa antes de 90 dias.

## Caos e continuação ao vivo

- Sugestão de partida sem faixa de referência e continuação a partir da faixa que toca, usada pelo `/caos` do ERIS e pelo SIREN.
- Sai de um pool pessoal pré-calculado de 100 a 300 faixas, sem rede no caminho entre uma faixa e a próxima.
- A faixa tocada sem voto continua no pool. Faixa votada sai.
- O sorteio é entre as cinco de maior afinidade, e a sessão desconta artista e gênero que já apareceram demais.
- O sorteio também puxa para os gêneros que você costuma ouvir naquela hora (manhã, tarde, noite ou madrugada, em dia útil ou no fim de semana), aprendidos com as suas escutas.
- Se o pool esgota, o ECHO reabastece em segundo plano e, como último recurso, busca uma faixa nova pela rede.

## Votos e notas

- Voto forte (curtir ou não curtir): ajusta o peso do gênero na hora e vale só para a faixa, nunca condena o artista inteiro.
- Trocar o voto desfaz o anterior, repetir o mesmo não conta duas vezes, e a rota de remover voto devolve peso e nota ao valor anterior.
- Cada artista tem uma nota de -1 a +1, e toda curtida conta.
- Regra das cinco chances: um não curtir num artista sem nenhuma curtida o coloca em prova. O ECHO intercala as cinco faixas mais populares dele. Se todas levarem não curtir, ele deixa de ser recomendado. Qualquer curtida encerra a prova.
- Sinal fraco (quanto da faixa foi ouvido, ou em que segundo foi pulada): só ajusta o peso depois de três sinais na mesma direção para o mesmo artista, e o ajuste é pequeno.

## Descoberta

- **Em Alta:** músicas relevantes agora, sem filtro de gosto, com no máximo uma por artista.
- **Redescobertas:** faixas curtidas que não aparecem há pelo menos 180 dias, a mais esquecida primeiro. Usa só dados locais.
- **Descobertas da semana:** até 30 faixas de artistas que você ainda não ouviu, parecidos com os que você curte, renovadas toda segunda. Uma faixa por artista, nada que já tenha aparecido para você, e faixa votada sai da lista. O SIREN mostra a lista como mix.
- Lista de artistas com nota, estado (normal, em prova, rejeitado) e votos, e detalhe do artista com as faixas populares.
- Informações de faixa (álbum e duração) para as colunas do SIREN.
- Gêneros de uma lista de artistas, para o slide de gênero da Retrospectiva do SIREN.
- Listas de faixas aprovadas e desaprovadas por pessoa.

## Que música é essa?

A rota `POST /identificar` grava 10 segundos do som do PC por loopback WASAPI, em todas as saídas ao mesmo tempo, fica com a mais alta e identifica a faixa pelo Shazam. Devolve título, artista, álbum, ano, capa, link e o voto atual da pessoa. Sem reconhecimento, grava de novo uma vez. Silêncio, falta de saída de som e erro do Shazam voltam como `motivo`. O microfone nunca é usado. Só funciona no Windows.

## Dados e segurança

- Arquivos em `data/`: perfil, histórico, eventos de escuta, Radar, pool, artistas e cache de gêneros.
- A gravação é atômica, com cópia `.bak` e cópias diárias em `data/backups/` (as 7 mais recentes). Arquivo ilegível é restaurado da cópia.
- O histórico é compactado ao iniciar: repetições sem voto se unem.
- Só uma instância roda por vez (porta `8775` reservada).

## Configuração

Nenhuma chave: músicas, chart e álbuns vêm do Deezer, gêneros do MusicBrainz e faixas por gênero do ListenBrainz. `GET /status` continua respondendo `provedor_configurado`.
