# Project ECHO

Serviço de recomendação musical sem interface, atrás de uma ponte HTTP em `127.0.0.1:8774` (stdlib, `BaseHTTPRequestHandler`). Clientes: GAIA (`integrations/echo_client.py`), ERIS (Caos e votos) e SIREN (player). O ECHO só devolve dado: quem decide quando consultar é o cliente.

## Ao mudar o código

- Contrato HTTP (rota, campo, formato) mudou: a PR do cliente que usa a rota sobe junto (GAIA, ERIS ou SIREN), e os processos são reiniciados juntos. O contrato atual está em `docs/ARQUITETURA.md`, seção "Contrato HTTP".
- Toda rota exige `discord_user_id`, com poucas exceções (`GET /status`, `GET /faixa/info`); confira em `echo/api_bridge.py` antes de supor.
- Arquivo em `data/`: ler e gravar por `echo/core/armazenamento.py` (escrita atômica com `.bak` e cópia diária). Leitura e regravação de um mesmo arquivo ficam sob o lock do módulo.
- O ECHO não toca áudio nem tem interface: isso é do SIREN. Não adicionar player aqui.
- Voto vale por faixa, nunca condena o artista inteiro. Só a ação deliberada de rejeitar artista bloqueia.
- Nunca inventar faixa quando o provedor não responde: `ProvedorIndisponivel` volta como erro claro.
- Log em `%LOCALAPPDATA%\Ecossistema\ECHO\Logs\AAAA-MM-DD.log` (`echo/registro.py`, padrão do ecossistema). Módulo novo usa `logging.getLogger(__name__)`; só `echo/main.py` chama `registro.configurar`. Antes de perguntar ao usuário o que aconteceu, ler o log.
- Testes: `.venv/Scripts/python.exe -m pytest -q tests`. Regra nova ou corrigida de ranking, pool ou voto ganha teste.

## Ao subir para o git

Cada PR leva, no mesmo commit:

- versão nova em `pyproject.toml` e entrada no `CHANGELOG.md` sob `## [X.Y.Z] - AAAA-MM-DD`; tag `vX.Y.Z` no commit mesclado;
- `docs/ARQUITETURA.md` quando a decisão técnica ou o contrato HTTP mudar;
- `docs/FUNCIONALIDADES.md` quando mudar o que o usuário recebe;
- `docs/TODO.md` só com pendências: item feito sai do arquivo.

Padrão do ecossistema (estrutura, escrita, versão, logs): `../Project-GAIA/docs/PADRAO_PROJETOS.md`.

## Reiniciar depois de mesclar

Python não recarrega código. Encerrar o processo `echo.main` (o `pythonw.exe` do venv e o `python.exe` filho) e abrir `iniciar_echo_oculto.vbs` (a GAIA também o sobe no boot). Conferir com `GET /status`.
