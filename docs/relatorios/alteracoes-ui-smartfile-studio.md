# Relatório visual — SmartFile Studio e inclusão no GED

As capturas abaixo foram renderizadas pelas próprias interfaces Qt, com um banco temporário e dados fictícios. Não contêm documentos nem dados reais da organização.

## SmartFile Studio

O Studio mostra o explorador de rascunhos, o arquivo aberto no editor JSON, as abas de publicação e o painel de ensaio.

![SmartFile Studio com rascunho aberto](./studio-editor-atualizado.png)

## Inclusão no GED

A janela apresenta a organização, o padrão identificado automaticamente em modo somente leitura, a interpretação do código e o destino. O botão de inclusão só habilita após uma interpretação válida.

![Diálogo de inclusão documental com interpretação válida](./ged-dialogo-atualizado.png)

## Alterações verificadas

- A barra de Documentos prioriza as ações mais usadas; as demais ficam em **Mais**.
- Captura e PDF usa o botão **Adicionar** para iniciar a interpretação do código. A inclusão sem código continua disponível em **Mais**.
- Os cliques na árvore do Studio vinculam pastas e abrem rascunhos; o teste usa cliques Qt reais.
- O padrão detectado é informativo e não pode ser escolhido manualmente.

## Evidências e limite de tema

Os testes Qt selecionados passaram (`16 passed`), assim como `py_compile` e `git diff --check` nas alterações de interface. A captura representa dados fictícios em ambiente temporário.

O aplicativo não tem atualmente uma preferência funcional para alternar temas: a seção Aparência ainda informa que não há preferências disponíveis. As telas herdam o QSS global atual; estas capturas não demonstram troca entre temas.
