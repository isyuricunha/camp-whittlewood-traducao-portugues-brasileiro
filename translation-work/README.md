# Workspace de tradução

## Preparação do ambiente

A toolkit usa Python 3.10+ e, para reconstrução nativa, UndertaleModCli 0.9.2.0 e Pillow. O comando `doctor` confere os recibos de integridade, abre a fonte Russo One com Pillow e regrava uma fixture GameMaker em um diretório temporário. Use o executável diretamente ou passe o caminho do assembly `UndertaleModCli.dll`, que a toolkit executa via `dotnet`.

### Windows

A CLI Windows x64 da release 0.9.2.0 e o Pillow 13.0.0 foram testados. O resultado da CLI inclui o identificador `03c7048438347799e0717b6e57a9358d000472e0`. Substitua o caminho pelo executável instalado no ambiente.

    python translation-work/toolkit.py doctor --utmt C:/tools/utmt/UndertaleModCli.exe

### Ubuntu Server 24.04 LTS ARM64

Use Python do sistema com Pillow em um ambiente virtual e o runtime .NET 10 ARM64. A release upstream não disponibiliza um ZIP CLI ARM64 dedicado. A opção prevista é compilar a revisão 0.9.2.0 do UndertaleModTool, com submódulos, usando o SDK .NET 10 para Linux ARM64. Mantenha toda a pasta publicada para que os arquivos de configuração e dependências fiquem junto do assembly. O build abaixo é a rota prevista e ainda não foi executado em ARM64.

    git clone --branch 0.9.2.0 --recurse-submodules https://github.com/UnderminersTeam/UndertaleModTool.git
    dotnet publish UndertaleModTool/UndertaleModCli/UndertaleModCli.csproj -c Release -r linux-arm64 --self-contained false -o utmt-arm64

Após o clone deste repositório e com as dependências disponíveis, rode o preflight no checkout:

    python3 translation-work/toolkit.py doctor --utmt /caminho/utmt-arm64/UndertaleModCli.dll

A execução Windows foi verificada. A execução Ubuntu ARM64 aguarda o primeiro preflight nesse servidor. Em caso de erro, registre o diagnóstico completo antes de iniciar a tradução. O comando usa uma fixture sintética e funciona sem os arquivos do jogo.

## Origem e destino

- `EN/data.win` é a origem inglesa preservada byte a byte e verificada por SHA-256. O catálogo e o manifesto guardam os textos gerenciados e o hash esperado.
- `PTBR/data.win` é o destino da reconstrução completa. `PTBR/OFL-Russo-One.txt` acompanha a fonte derivada.
- `translation-work/translations/` contém os lotes, o manifesto e a classificação ainda pendente.

Antes de preencher os lotes, leia o [briefing do jogo](docs/briefing-do-jogo.md). Registre as decisões linguísticas nos arquivos `docs/glossario-ptbr.md` e `docs/diretrizes-de-traducao.md` à medida que forem aprovadas. Veja o [fluxo de tradução](docs/fluxo-de-traducao.md) para aplicação, atualização de fontes, recuperação e publicação, e o [formato de localização](docs/formato-localizacao.md) para referências nativas e limites de cobertura.

## Primeira sessão de tradução

1. Execute `doctor` como indicado para o sistema e confira o resultado.
2. Leia o briefing e abra o primeiro lote. `resume` informa a geração e os totais pendentes.
3. Execute `check` antes do primeiro build para validar o `data.win` de EN contra o manifesto.

A suíte Windows pode ser executada com `python -m unittest discover -s translation-work/tests -v`. Para exercitar também o binário real, configure `WHITTLEWOOD_TEST_DATA`, `WHITTLEWOOD_TEST_UTMT` e `WHITTLEWOOD_TEST_GML` com caminhos absolutos para a amostra original, a CLI e as entradas GML. Os testes usam uma cópia temporária e não executam o jogo.

O documento de permissão segue o [modelo canônico em inglês](https://github.com/isyuricunha/translation-prompt/blob/44c946b9bc96ab44951eb8194178e08ce1c564b7/templates/GAME-DEVELOPER-PERMISSION.md), adaptado à titularidade do material da tradução. A licença do projeto e a permissão adicional para integração oficial não concedem direitos sobre os arquivos proprietários do jogo.
