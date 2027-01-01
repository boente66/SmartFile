# Relatório técnico — modelo inicial JSONC v2 do SmartFile Studio

**Data:** 01/01/2027  
**Branch:** `feat/studio-v2-level-1`

## Problema identificado e causa

Ao iniciar um rascunho, o Studio montava a definição diretamente em
`DocumentStudioDialog._new_draft()`. O conteúdo era um JSON v1 com um campo de
exemplo (`codigo`), sem comentários e sem `code_definition`. Isso deixava o
editor desalinhado do contrato v2 real e introduzia dados de exemplo em um
rascunho que deveria ser neutro.

O fluxo de confirmação já ocorria antes de `save_draft`, mas a geração do
conteúdo estava acoplada à tela. Não havia uma função reutilizável para o
modelo inicial.

## Alterações realizadas

- Criada a função `initial_v2_jsonc()` em
  `app/utils/document_pattern_template.py`.
- O comando **Novo rascunho** agora usa exclusivamente esse gerador, preservando
  comentários, quebras de linha e indentação no `JsonEditor`.
- O modelo contém apenas propriedades v2: `schema_version`, `name`,
  `description`, `version`, `classification`, `fields` e `code_definition`.
- O motor v2 passou a aceitar `description` como metadado opcional, sem
  alterar o adaptador v1 nem a estrutura de padrões publicados existentes.
- Adicionados testes de criação, cancelamento, edição/salvamento com
  preservação do JSONC, validação de modelo incompleto e ausência de publicação.

Arquivos modificados:

- `app/utils/document_pattern_template.py`
- `app/views/document_studio_dialog.py`
- `app/services/document_pattern_engine.py`
- `tests/test_document_pattern_ui.py`

## Estrutura final do modelo JSONC v2

```jsonc
{
  // Versão do contrato documental.
  "schema_version": 2,
  // Nome legível do padrão documental.
  "name": "Novo padrão",
  // Descrição editável do padrão.
  "description": "",
  // Versão publicada da definição documental.
  "version": 1,
  // Configuração de classificação documental.
  "classification": [],
  // Campos documentais configuráveis.
  "fields": [],
  // Composição do código documental.
  "code_definition": {
    "separator": "_",
    "escape": "\\",
    "parts": []
  }
}
```

As listas vazias são intencionais. O rascunho pode ser criado e salvo como
material de trabalho, mas não é considerado pronto para validação ou
publicação. Ao validar, o motor informa que a quantidade de campos é inválida;
depois que campos e componentes forem configurados, as regras v2 exigem que
`classification` contenha chaves existentes e obrigatórias e que
`code_definition.parts` contenha `classification` uma única vez e cada campo
não classificatório uma única vez.

## Compatibilidade com o contrato documental

O contrato v2 efetivo do motor exige `version`, `fields[].key` e `type`,
`classification` como lista de chaves e `code_definition` com `separator`,
`escape` e `parts`. Por isso, o modelo não usa o formato alternativo
`classification.fields` nem propriedades v1 como `folder_id` ou campos com
`name` no lugar de `key`.

`description` foi incluída como metadado opcional v2 e é aceita pelo validador;
ela não participa da composição do código. Contratos v1 sem `schema_version` e
rascunhos/publicações existentes continuam sendo lidos pelo caminho anterior.
O salvamento de rascunho mantém a fonte JSONC original em `pattern_source`, e
o conteúdo editado é a única fonte usada pelo preview e pelas ações de salvar,
validar e publicar.

Criar ou salvar um rascunho não chama publicação, ativação nem alteração de
padrões publicados. Cancelar a caixa de nome retorna antes de limpar o editor
ou persistir qualquer registro.

## Testes executados

- `./.venv/bin/python -m pytest -q tests/test_document_pattern_ui.py tests/test_document_pattern_engine.py tests/test_document_pattern_service.py`
  - Resultado inicial: 68 passaram antes da correção de importação do teste
    novo; após a correção e a cobertura de reabertura, a execução final passou
    com `69 passed in 81.33s`.
- `./.venv/bin/python -m pytest -q tests/test_document_pattern_ui.py -k new_draft`
  - Resultado: `1 passed, 7 deselected`.
- `./.venv/bin/python -m pytest -q tests/test_document_pattern_ui.py -k 'new_draft or jsonc_draft_preserves'`
  - Resultado: `1 passed, 7 deselected`, incluindo fechamento e reabertura do
    rascunho criado pelo template.
- `./.venv/bin/python -m pytest -q`
  - A execução foi iniciada, avançou até aproximadamente 57% sem falhas
    observadas e foi interrompida manualmente durante a sessão por exceder o
    tempo operacional disponível. Não há resultado final da suíte completa.

Também foi executado `git diff --check` sem relatório de whitespace inválido.

## Limitações, pendências e riscos

- O modelo inicial é deliberadamente incompleto; o usuário precisa preencher
  campos, índices e composição antes de validar/publicar.
- Não foi feita homologação visual em uma instalação física do Linux Mint;
  foi usada a execução Qt offscreen dos testes.
- A suíte completa precisa ser repetida em uma janela dedicada para obter um
  resultado final, pois a execução desta sessão foi interrompida.
- A aceitação de `description` amplia de forma aditiva o contrato v2; clientes
  antigos que ignorarem a propriedade continuam podendo consumir o restante da
  definição, mas devem ser atualizados se precisarem exibir a descrição.

## Procedimento de homologação manual no Linux Mint

1. Atualize o checkout para a branch `feat/studio-v2-level-1` e instale as
   dependências do projeto no ambiente virtual.
2. Inicie o SmartFile Studio e abra **Configurações → Configuração documental →
   Abrir SmartFile Studio**.
3. Selecione uma organização de teste e confira que **Novo rascunho** pede o
   nome. Cancele a caixa e verifique que a lista e o editor não mudaram.
4. Crie um rascunho com um identificador de teste. Confirme que o editor mostra
   comentários, `schema_version: 2`, `description` e `code_definition`.
5. Edite a descrição e adicione uma definição completa usando somente chaves
   v2. Salve, feche o Studio, abra novamente e confirme que os comentários e a
   indentação permanecem.
6. Com o modelo vazio, clique em **Validar** e confirme uma mensagem clara de
   configuração incompleta. Complete a definição, configure destino e valide
   novamente.
7. Compare a aba de visualização com o editor após cada alteração e confirme
   que ambas refletem o conteúdo atual.
8. Confira a aba **Padrões publicados** antes e depois de criar/salvar o
   rascunho; nenhum padrão deve ser criado, ativado, desativado ou modificado.
9. Abra um rascunho antigo e uma publicação existente sem salvar alterações e
   confirme que permanecem inalterados.
10. Remova apenas os dados de teste conforme o procedimento normal do ambiente;
    não use a homologação para alterar dados reais.
