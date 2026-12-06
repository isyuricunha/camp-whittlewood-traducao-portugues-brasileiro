# Fluxo de tradução

## Aplicação de alterações

Consulte `python translation-work/toolkit.py resume` para obter o campo `generation` da fonte aceita. O payload JSON de `apply` contém `generation` e uma lista `entries`. Cada entrada contém apenas `id` e `PTBR`.

Execute `python translation-work/toolkit.py apply caminho/do/payload.json`. O resultado informa IDs aceitos e rejeitados. Se alguns registros forem rejeitados, o comando devolve código 1 e preserva os registros aceitos. Os rejeitados podem ser corrigidos e enviados novamente. Uma correção que substitua PT-BR já preenchido requer `--overwrite`.

O comando valida composição Unicode, glifos, quebras de linha e espaços estruturais. Revise em contexto legibilidade, voz, referentes e diferenças entre variantes de uma mesma cena.

## Recuperação e retenção

As operações gravam apenas os lotes alterados e seus recibos de recuperação em `.translation-state/`. Cada recibo contém os bytes anteriores e posteriores de cada lote alterado. Uma trava do sistema operacional impede dois escritores da toolkit de executar ao mesmo tempo.

- `recover` conclui uma operação interrompida. Uma edição externa divergente bloqueia a recuperação até o conflito ser resolvido.
- `rollback` reverte a transação completa mais recente se seus arquivos ainda correspondem ao recibo. A própria reversão fica registrada.
- `gc --dry-run` mostra quantos pontos completos seriam removidos e o total de bytes. `gc` executa essa limpeza. Ambos recusam execução durante uma recuperação pendente ou com recibos inconsistentes.
- A retenção automática mantém até 12 recibos completos e no máximo 24 MiB, priorizando os mais recentes. Durante a gravação, reserve espaço adicional para o journal ativo e uma cópia temporária do maior lote. Use o Git para histórico durável além dessa janela.

Antes de editar lotes à mão, confirme que não há operação em andamento. A trava coordena processos da toolkit. Edições em outros programas precisam de coordenação própria.

## Atualização da fonte

Use `update-sources --game-root "pasta/do/jogo" --dry-run` para inspecionar a instalação. Sem o caminho, a descoberta procura no diretório corrente e nas bibliotecas Steam registradas para o App ID 4813190. É possível indicar a raiz Steam com `WHITTLEWOOD_STEAM_ROOT`. Se faltar uma instalação inequívoca, informe o caminho. O comando só lê os arquivos da instalação.

`sync` lê a candidatura colocada em `EN/data.win`. Também aceita `--source-file` ou `--game-root`. Uma revisão diferente exige `--expected-sha256` obtido de uma fonte verificada. Com `--utmt`, a toolkit produz as entradas GML a partir de uma cópia temporária do próprio candidato. Para desenvolvimento, `--decompiled` aceita uma desmontagem já produzida a partir do mesmo binário. Antes de aceitar, use `--dry-run`. A comparação usa o catálogo aceito, mesmo quando o arquivo em EN já foi substituído. Prefira importar de fora de EN para que o journal possa devolver também os bytes da origem anterior em um rollback.

`diff` lê o último relatório aceito. Com os parâmetros de candidatura, calcula um novo diff em modo somente leitura. Textos adicionados aparecem pendentes. Mudanças na origem ou no contexto registram o texto e PT-BR anteriores. Quando a mudança parece envolver deslocamento de um literal, a correspondência fica marcada como ambígua e o campo PT-BR continua vazio.

## Build e verificação

Execute `python translation-work/toolkit.py build --utmt "caminho/do/UndertaleModCli"` após concluir o catálogo e resolver a fila de cobertura. A saída é `PTBR/data.win`, acompanhada por `PTBR/OFL-Russo-One.txt`. A reconstrução usa uma área temporária. O journal associa a saída ao recibo `translation-work/build-manifest.json`; em caso de interrupção, conclua a mesma transação com `recover`.

`python translation-work/toolkit.py verify-output` verifica a saída, a licença da fonte e o recibo contra o catálogo. Em CI, o comando usa o hash da origem registrado no manifesto e dispensa a cópia local de EN, o rasterizador e a reconstrução nativa. Ao validar uma instalação local, use também `check` para conferir a origem em EN.

## Publicação pelo GitHub Actions

Um push no branch padrão que altere `PTBR/` aciona a verificação, o empacotamento e a publicação no mesmo job. Um despacho manual no branch padrão serve para iniciar a primeira publicação quando o build completo já estiver versionado. A tag aponta para o commit verificado. A primeira versão é `v1.0.0`; alterações posteriores incrementam o patch. A mesma árvore PTBR mantém a versão já publicada.

`PTBR.zip` contém `data.win` e o aviso SIL OFL na raiz. A release tem apenas esse anexo. As notas são geradas a partir das categorias que realmente mudaram. Se a publicação for interrompida após criar um rascunho ou subir o ZIP, o mesmo commit pode retomar a operação. Uma tag divergente, um build vencido ou anexos inesperados interrompem a publicação.

O fluxo HTTP foi testado contra uma API simulada. A execução em GitHub Actions e a primeira publicação real seguem pendentes.
