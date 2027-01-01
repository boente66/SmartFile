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

Na auditoria, o filtro `to_date` comparava uma data civil com
`julianday(created_at) <= julianday(to_date)`. Assim, `2027-01-01` significava
somente meia-noite e excluía eventos no restante do dia. A falha do teste do
Studio era do próprio teste: ele usava `json.loads` sobre uma fonte JSONC que
preserva comentários.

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
- Corrigido o filtro de auditoria para tratar `to_date` no formato
  `AAAA-MM-DD` como dia civil inclusivo, usando o início do dia seguinte como
  limite exclusivo; limites com horário continuam com precisão e comparação
  inclusiva.
- Adicionado teste de regressão derivado do timestamp persistido e corrigido o
  teste visual para usar `loads_jsonc`, verificar o contrato v2 e preservar
  comentários durante a edição.

Arquivos modificados:

- `app/utils/document_pattern_template.py`
- `app/views/document_studio_dialog.py`
- `app/services/document_pattern_engine.py`
- `tests/test_document_pattern_ui.py`
- `app/repositories/audit_log_repository.py`
- `tests/test_enterprise_traceability.py`
- `tests/test_studio_view.py`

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
- `QT_QPA_PLATFORM=offscreen ./.venv/bin/python -m pytest -q tests/test_enterprise_traceability.py::test_audit_filters_and_admin_access tests/test_studio_view.py::test_studio_view_name_resolves_to_the_single_line_numbered_workbench -vv`
  - Resultado: `2 passed in 6.62s`.
- `QT_QPA_PLATFORM=offscreen ./.venv/bin/python -m pytest -q tests/test_enterprise_traceability.py::test_audit_to_date_includes_the_complete_civil_day tests/test_document_pattern_ui.py::test_new_draft_uses_editable_v2_jsonc_template_and_cancel_is_side_effect_free tests/test_document_pattern_ui.py::test_document_studio_formats_compact_json_but_preserves_jsonc`
  - Resultado: `3 passed in 7.77s`.
- `./.venv/bin/python -m pytest -q`
  - A execução headless avançou até aproximadamente 65% sem falhas observadas,
    mas ficou bloqueada em I/O do diretório sincronizado por mais de 25 minutos.
    Não há resultado local final; a aprovação definitiva deve vir do workflow CI.

Também foi executado `git diff --check` sem relatório de whitespace inválido.

## Limitações, pendências e riscos

- O modelo inicial é deliberadamente incompleto; o usuário precisa preencher
  campos, índices e composição antes de validar/publicar.
- Não foi feita homologação visual em uma instalação física do Linux Mint;
  foi usada a execução Qt offscreen dos testes.
- A suíte completa precisa ser confirmada pelo workflow CI, pois a execução
  local ficou bloqueada em I/O do OneDrive.
- A homologação física Linux Mint e a confirmação dos workflows Python/Debian
  ainda dependem da execução após o push desta correção.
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
