# Formato de localização

## Perfil examinado

A amostra de Windows usa GameMaker Studio 2 com bytecode VM 17. UndertaleModCli identifica o projeto como `CampWhittlewood`, com 26 salas, 1.056 entradas de código e cinco texturas incorporadas. A versão comercial exata da amostra ainda precisa ser confirmada. SHA-256 do `data.win` analisado:

    d726f985d8bb0b0bc24f754134935078ca1ce452fc04fa3d5ab570737fd52602

O container `FORM` guarda 10.402 registros UTF-8 em `STRG` e a fonte `fnt_dialogue` em `FONT`. As instruções do bytecode usam índices de `STRG`, enquanto outros recursos usam endereços de strings e regiões do arquivo. Uma alteração que aumente o comprimento de uma string pode deslocar essas regiões.

## Provas de leitura e regravação

O leitor de instruções encontrou 5.883 referências a 2.251 registros de texto. Ele expõe o nome da entrada de código, o ordinal do literal e a posição relativa. Nomes de código ajudam a localizar cenas. Um literal usado pelo código pode ser texto exibido, chave de estado, nome de arquivo ou fragmento de montagem. Um índice de `STRG` é um endereço para esta revisão específica e pode mudar em atualizações do jogo.

UndertaleModCli 0.9.2.0 regravou a amostra em Windows sem qualquer alteração de bytes no teste sem edições. No teste de crescimento, alargar um literal para 401 caracteres aumentou o container em 256 bytes. A leitura do resultado confirmou a tabela de textos esperada, a ordem dos chunks, os operandos de texto e a cobertura original da fonte.

O teste de integração aceita a localização de uma cópia original e do executável via `WHITTLEWOOD_TEST_DATA` e `WHITTLEWOOD_TEST_UTMT`. A regravação acontece em arquivo temporário. O teste confere os bytes do original ao terminar.

A fonte original contém 96 glifos: ASCII imprimível e o retângulo branco U+25AF. A regravação de texto precisa ser acompanhada de um ajuste na fonte para a entrega em PT-BR. A inicialização da ferramenta em Ubuntu ARM64 e a renderização no jogo continuam pendentes.

## Acentos

A etapa de fonte exporta a região original do atlas, preserva seus pixels e métricas e acrescenta 26 caracteres portugueses numa extensão da textura. Os glifos novos usam Russo One a 12 px e o avanço da letra base. Alguns acentos maiúsculos são ajustados verticalmente para caber na altura original da célula. O teste Windows reconstrói os glifos e um literal que usa todos eles, depois relê os 122 glifos no binário. A aparência e a linha de base continuam pendentes de teste em jogo.

Dependência de rasterização testada: Pillow 13.0.0 em Python 3.14 no Windows. A fonte provém do repositório Google Fonts, revisão `8ccda7bf739842777d42661d1b384b926194e24b`, com o texto da SIL Open Font License em `translation-work/vendor/russo-one/OFL.txt`. A distribuição da fonte ou do componente derivado deve acompanhar a licença e o aviso de copyright.

## Catálogo inicial

A extração cruza referências do bytecode com a desmontagem da mesma revisão. Um literal entra nos lotes quando todos os usos encontrados correspondem a destinos de apresentação reconhecidos. O catálogo inicial tem 1.647 unidades pendentes em quatro lotes. As 603 unidades da fila de revisão incluem controles da lógica, usos mistos e destinos ainda não classificados.

O uso misto existe no jogo. `Scout ID Card` aparece como rótulo de inventário e participa de comparações e buscas. Mudar o literal compartilhado pode afetar a lógica e a leitura de inventário. A cobertura desse tipo de texto exige tratar sua apresentação separadamente. A fila de revisão permanece aberta até a classificação desses casos.

A identidade provisória combina nomes das entradas de código com ordinais dos literais. Reordenação em `STRG` preserva essa identidade. Alterações ou inserções nos próprios blocos de código exigem comparar as referências e rejeitar correspondências ambíguas na sincronização.

A revisão seguinte incorporou opções de interação, rótulos de personagens, comandos contextuais e nomes de teclas. Em 44 entradas, a sequência de falas tem um vetor de locutores adjacente. Quando os vetores têm o mesmo tamanho, o catálogo resolve o seletor pelo índice de objeto em `OBJT` e inclui o código e a linha de prova. Por exemplo, a fala dirigida a Conis na entrada 907 usa o seletor 14, de Buggs. O seletor identifica o locutor indicado pelo script e não resolve gênero, pessoa interpelada ou referentes da fala.

A geração atual tem 1.763 entradas em quatro lotes e 487 literais à espera de classificação. Rótulos compartilhados com a lógica do inventário continuam na fila.

## Inventário

O catálogo inclui 35 rótulos de inventário identificados pela tabela de ícones e pelos dois prefixos com quantidades. Os rótulos são aplicados somente ao texto que o inventário desenha. As buscas, as chaves de save, a lógica de uso de itens e a seleção de ícones continuam referenciando os valores originais. Os prefixos de bandeiras e s’mores preservam o sufixo de quantidade calculado pelo jogo.

No Windows, a recompilação dos 35 rótulos com textos de teste produziu a alteração esperada na desmontagem do desenho do inventário. O teste confirmou que os demais operandos de strings e a tabela original de strings foram preservados. A apresentação em jogo e a classificação de outros usos desses literais permanecem pendentes. Com essa adição, o catálogo tem 1.798 entradas em quatro lotes.

## Revisão da cobertura

O catálogo tem 1.806 entradas preenchidas, sem pendências. O arquivo `review.jsonl` registra separadamente 481 literais técnicos, incluindo chaves de lógica, valores de save e pontuação estrutural. O marcador interno de save fica intacto; o menu gera seu rótulo a partir da data. Cada registro mantém as referências e os destinos observados. A reconstrução do arquivo não substitui o teste no jogo.

Os nomes de carvão e lanterna também são remapeados no desenho do retrato. O rótulo de slot vazio é substituído somente ao compor o texto do menu. A sentinela `empty` preserva seu papel em leituras de save e comparações. O texto padrão de interações foi separado da chave `default`. O teste Windows recompila os quatro pontos de apresentação e verifica o código redesmontado e as referências externas.

O executável local declara `ProductVersion` e `FileVersion` iguais a `1.0.0.0`. Essa versão do executável não identifica por si só o manifesto ou a atualização comercial correspondente. O SHA-256 continua sendo o identificador da origem efetivamente testada.

## Teste do menu principal em jogo

Em 6 de dezembro de 2026, a versão de teste instalada no Windows exibiu **Novo jogo**, **Carregar**, **Opções** e **Sair**. A captura confirmou o cedilha e o til em **Opções**, e o teste do jogador confirmou que as opções abrem como esperado. Os quatro rótulos aprovados foram incorporados ao catálogo. O teste cobriu a tela inicial.

## Inscrições do tutorial

Os dez quadros de giz (teclado e controle) estão em translation-work/assets/tutorial-chalk.
O build usa UndertaleModCli 0.9.2.0 para substituir as regiões existentes no atlas,
sem alterar dimensões, referências de sprites ou controles. Os quadros reexportados
são comparados pixel a pixel com os PNGs; somente o chunk TXTR pode mudar.
O recibo de build inclui o SHA-256 de cada imagem. A etapa é vinculada ao SHA-256
da revisão original para impedir a aplicação automática sobre uma atualização
incompatível. Ao atualizar a origem, revisar os sprites antes de adaptar essa etapa.
Em 6 de dezembro de 2026, o jogador confirmou que a atualização instalada estava correta.
