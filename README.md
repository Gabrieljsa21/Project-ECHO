<p align="center">
  <img src="assets/icone_echo.png" alt="Project ECHO" width="180">
</p>

# Project ECHO

Serviço de recomendação musical que mantém um perfil de gosto, prepara o Radar Musical e escolhe sugestões sem repetir faixas recentes.

## Recursos principais

- perfil musical separado por pessoa;
- Radar Musical semanal;
- recomendações com base em artistas, gêneros e avaliações;
- controle de repetição por histórico e por sessão;
- nota por artista, em que cada curtida conta, e cinco chances antes de deixar de recomendar um artista descurtido;
- fila pessoal preparada com antecedência;
- "Que música é essa?": grava alguns segundos do som do PC e identifica a faixa pelo Shazam.

O ECHO trabalha com dados e escolhas musicais. Ele não reproduz áudio e não tem interface gráfica.

## Origem do nome

ECHO vem de Eco, a ninfa da mitologia grega amaldiçoada por Hera a repetir apenas as últimas palavras que ouvia. Essa origem combina com o projeto, que ouve o que você gosta e traz de volta algo relacionado. Esse retorno aparece no Caos, nas recomendações, no Em Alta, nas Redescobertas e em novas descobertas.

### Identidade visual

A logo mostra uma figura feminina de perfil usando fones, com os olhos fechados e cercada por uma forma circular prateada. As barras ao fundo lembram um equalizador ou espectro de áudio e deixam clara a ideia de escuta e interpretação musical.

O cabelo e o círculo criam um fluxo que retorna sobre si mesmo. A figura representa a ninfa Eco adaptada ao domínio musical moderno: **ouvir → interpretar → devolver**.

## Requisitos

- Python 3.11 ou mais recente;
- acesso à internet: Deezer, MusicBrainz e ListenBrainz, sem chave;
- Windows, para a identificação de música (grava o som do PC por loopback WASAPI, sem precisar da Mixagem estéreo).

## Instalação e uso

```powershell
uv venv
uv pip install -e .
Copy-Item .env.example .env
python -m echo.main
```

Não precisa de chave: as fontes de música (Deezer, MusicBrainz e ListenBrainz) são abertas. Para importar o histórico real de escuta, ponha seu usuário do ListenBrainz em `LISTENBRAINZ_USERNAME` no `.env`. Sem internet, o Radar vem vazio, e o ECHO nunca inventa faixa para preencher. A API local usa a porta `8774`.

Para rodar sem terminal visível, use `iniciar_echo_oculto.vbs`.

Para o Caos aprender os gêneros de cada hora com o histórico do SIREN (uma vez, com o ECHO parado):

```powershell
python -m echo.importar_contexto ..\Project-SIREN\data\historico_local.jsonl --discord-user-id <id>
```

Para executar os testes:

```powershell
uv pip install -e ".[dev]"
pytest
```

## Integrações com outros projetos

- **GAIA:** agenda a criação do Radar, apresenta as recomendações em conversa e responde "que música é essa?" pela rota `POST /identificar`.
- **ERIS:** envia o que está tocando em uma chamada e usa a próxima sugestão do ECHO.
- **SIREN:** transforma as escolhas do ECHO em música tocando no desktop e acrescenta biblioteca, favoritos e playlists.

> **SIREN canta o que você quer ouvir.**\
> **ECHO ouve o que você gosta e traz de volta algo que combina com você.**

O ECHO também pode ser consultado diretamente pela API local.

## Logs

O ECHO grava em `%LOCALAPPDATA%\Ecossistema\ECHO\Logs\AAAA-MM-DD.log`, um arquivo por dia, com 30 dias de retenção (`echo/registro.py`), nível e módulo em cada linha.

## Documentação

- [Arquitetura](docs/ARQUITETURA.md)
- [Funcionalidades](docs/FUNCIONALIDADES.md)
- [Pendências](docs/TODO.md)
- [Histórico de versões](CHANGELOG.md)
- [Padrão dos projetos do ecossistema](../Project-GAIA/docs/PADRAO_PROJETOS.md)

## Situação atual

O perfil musical, o Radar, o histórico, as avaliações e as sugestões para sessões ao vivo estão funcionando. As próximas etapas ficam em `docs/TODO.md`.
