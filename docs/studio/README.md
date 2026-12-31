# SmartFile Studio

Para um procedimento completo de criação de tipos documentais e explicação das
propriedades JSON, consulte o [Manual para desenvolvedores — Tipos documentais](../Manual_Desenvolvedor_Tipos_Documentais.md).

O [Guia de TI e administradores da empresa](../Manual_TI_Empresa.md) cobre
implantação, atualização e transporte corporativo; o [Manual do Usuário](../Manual_Usuario.md)
orienta as tarefas cotidianas.

O Studio separa definições operacionais dos rascunhos. A janela de trabalho oferece rascunhos e ensaios, padrões publicados e histórico/auditoria. O acesso está em **Configurações → Configuração documental → Abrir SmartFile Studio** e também no botão **Studio** da barra de Documentos. A ação aparece apenas para OWNER/ADMIN da organização ou administrador do sistema.

Na aba **Rascunhos e ensaios**, a árvore à esquerda lista as pastas da organização e os rascunhos salvos. Clique com o botão esquerdo em uma pasta para vinculá-la ao JSONC em edição; essa seleção preenche `folder_id` com o identificador real da pasta na organização selecionada. O editor preserva o texto JSONC do rascunho, oferece visualização dos campos, valida destino e conflitos e executa ensaios sem gravar documentos. A gravação usa revisão otimista para detectar alterações concorrentes.

O contrato do motor documental é preservado: `name`, `version`, `separator`, `fields`, `classification` e `validation`. Campos tipados aceitam as regras do `DocumentPatternEngine`, incluindo valores permitidos e datas. Índices próprios e herdados são resolvidos pelo motor e informam sua origem. Destinos são associados a pastas reais da organização por meio de vínculos/snapshots de publicação; a migração não reduz o contrato a `folder_id`, `key` e `label`.

Definições beta já persistidas no formato `folder_id` + `fields[key,label,type]` continuam sendo aceitas por compatibilidade em memória; não são regravadas nem apagadas pela leitura. A publicação e o ensaio novos encaminham validação e interpretação para o mesmo motor canônico. A migração v34 acrescenta snapshots de vínculos publicados, v35 a escolha do tema SmartFile, v36 a lista de metadados pesquisáveis e v37 o estado de remoção de conteúdo para tombstones classificados. O motor publica versões imutáveis por organização, registra SHA-256 e histórico e mantém auditoria.

O objeto opcional `presentation` configura rótulos, visibilidade, valores fixos, metadados do painel de detalhes e busca. Não cria uma modalidade adicional de inclusão: permanecem a inclusão convencional e a inclusão por código documental.

O objeto opcional `naming` declara a composição do nome do arquivo documental:

```json
"naming": {
  "locale": "system",
  "template": "{descricao:upper} {data_admissao:date.short} {data_demissao:date.short}"
}
```

O modelo usa valores já interpretados pelo motor. Operações suportadas: texto `upper`/`lower`; inteiro e decimal `number`; data `date.short`; booleano `bool.label`. A localização `system` acompanha o idioma/região ativa do SmartFile (`pt_BR` usa `pt-BR`, `en` usa `en-US`, `es` usa `es-ES`). Também são aceitas `pt-BR`, `en-US`, `en-GB`, `de-DE`, `ja-JP` e `es-ES`. As máscaras de entrada das datas continuam pertencendo ao padrão e não mudam com o idioma. O nome, a localização e o modelo aplicados são registrados no snapshot da classificação, e alterações futuras não renomeiam documentos existentes.

A inclusão por código apresenta o nome previsto e mantém os dados extraídos somente para leitura. A confirmação revalida padrão, destino e permissão; a operação acontece em worker e a barra de progresso só marca 100% após a gravação local retornar com sucesso. A extensão original é mantida pelo serviço de documentos. A exclusão definitiva remove o conteúdo local; para manter rastreabilidade, preserva a classificação imutável ligada a um tombstone que não aparece na lixeira e não pode ser restaurado. A matriz de permissões, os limites do armazenamento do sistema operacional e as alterações da auditoria desta entrega estão em [INTEGRACAO.md](./INTEGRACAO.md). A investigação e o estado de aceite estão em [RELATORIO_ISSUE_12.md](./RELATORIO_ISSUE_12.md).

Exemplo mínimo:

Exemplo do contrato original em [`examples/rh.json`](./examples/rh.json). O código `65_RH_4_1024_RESCISAO_01012024_01122026` exercita valores permitidos, classificação, campos `int`/`string`/`date` e validação cronológica.

**Padrões publicados** mostra versões e estado; **Histórico e auditoria** lista versões, hashes, datas e eventos. A publicação congela os vínculos operacionais sem remover a possibilidade de recuperar a versão anterior pelo histórico e controle de versão.

## Capturas da janela Qt com ensaio executado

As capturas foram geradas da interface Qt real, usando banco temporário, rascunho salvo de Recursos Humanos e o código de exemplo. A tela segue a referência aprovada de três painéis e mostra índices em tabela própria com origem, os quatro metadados extraídos e o destino. Elas demonstram o ensaio automatizado; a aprovação visual instalada continua pendente no roteiro físico.

- Claro: [studio-ensaio-tema-light.png](./studio-ensaio-tema-light.png)
- Escuro: [studio-ensaio-tema-dark.png](./studio-ensaio-tema-dark.png)
- SmartFile: [studio-ensaio-tema-smartfile.png](./studio-ensaio-tema-smartfile.png)

Consulte [INTEGRACAO.md](./INTEGRACAO.md) para os fluxos do GED e [HOMOLOGACAO_FISICA.md](./HOMOLOGACAO_FISICA.md) para procedimentos físicos.

## JSONC e contrato v2

O editor aceita JSONC com comentários `//` e `/* ... */`. Salvar e reabrir um
rascunho conserva o texto original e os comentários. Marcadores dentro de
strings são conteúdo. Bloco sem fechamento, JSON inválido e chaves duplicadas
são erros. Validação e ensaio usam o objeto JSON parseado; o texto editável e
a representação executável aparecem com estados distintos no editor.

O v2 declara `schema_version: 2`, `code_definition` (`separator`, `escape`,
`parts`), `classification` e `fields` com `key`, `type` e `required`. O token
`classification` ocupa um único componente externo e serializa como array JSON
ordenado com os valores de classificação resolvidos pela hierarquia de pastas.
Cada chave de classificação precisa também de um campo tipado e obrigatório.
Os outros tokens de `parts` nomeiam todos os campos de metadados, uma vez
cada. A profundidade é variável dentro dos limites de segurança do motor; não
existe unidade organizacional obrigatória.

No código, o escape seguido do separador inclui separadores no valor, e o
escape dobrado inclui o próprio escape. `\e` indica campo opcional ausente;
campo obrigatório e componentes vazios fora desse marcador são rejeitados.
Strings preservam zeros à esquerda. `int`, `decimal` e `date` são validados
pelos tipos e formatos configurados. A especificação completa e exemplos estão
no [Manual para desenvolvedores — tipos documentais](../Manual_Desenvolvedor_Tipos_Documentais.md).

Contratos legados sem `schema_version` continuam no leitor v1 e não são
convertidos automaticamente. Editar um rascunho v2 não reescreve publicações,
snapshots ou classificações existentes.

JSONC tem limite de 65.536 caracteres e 128 níveis de profundidade; códigos
têm limite de 4.096 caracteres. O separador pode ter até oito caracteres. O
escape cobre cada caractere do separador, inclusive prefixos no fim de um
valor, e dobra o próprio escape. Booleanos usam `true`/`false`, datas usam o
formato declarado e decimais são serializados sem expoente. `key` e `name` não
podem divergir num campo v2. Rascunhos mantêm a fonte JSONC numa coluna
aditiva e JSON estrito em `pattern_json` para compatibilidade com leitores
anteriores.

Um caractere do separador é escrito como o escape, `u` e seis dígitos
hexadecimais (por exemplo, `\u00005F` para `_`). Isso evita que o fim de um
valor seja confundido com o início do próximo componente.

## Teste físico no Linux Mint

Em uma cópia de homologação do repositório, instale as dependências documentadas
e execute `QT_QPA_PLATFORM=offscreen .venv/bin/pytest -q
tests/test_document_pattern_engine.py tests/test_document_pattern_service.py
tests/test_studio_service.py tests/test_document_pattern_ui.py tests/test_studio_view.py`.
Depois inicie o aplicativo no desktop Linux Mint, abra o Studio com uma
organização e pastas de teste, cole o exemplo JSONC do manual, salve, feche e
reabra o rascunho para conferir os comentários. Valide e ensaie um código
válido; depois experimente uma chave duplicada, comentário de bloco sem fim e
componente opcional obrigatório para confirmar os erros. Use somente banco e
organização descartáveis de homologação; não altere publicações ou dados reais.

## Capturas atuais da inclusão por código

Capturas Qt produzidas em 23/12/2026 com banco temporário e código fictício. O diálogo mostra as duas modalidades disponíveis e o nome gerado. As capturas de progresso foram feitas nos sinais reais emitidos por `add_document` durante a inclusão local; a barra fica indeterminada na etapa de gravação. A DocumentView mostra o documento persistido com a extensão de origem. Estas evidências de interface não substituem a terceira homologação física.

| Tema | Ensaio e nome previsto | Progresso 30% | Gravação indeterminada | Documento final no GED |
|---|---|---|---|---|
| Claro | [inclusão](./inclusao-codigo-tema-claro.png) | [validação](./progresso-validacao-tema-claro.png) | [gravação](./progresso-gravacao-tema-claro.png) | [DocumentView](./documentview-nome-gerado-tema-claro.png) |
| Escuro | [inclusão](./inclusao-codigo-tema-escuro.png) | [validação](./progresso-validacao-tema-escuro.png) | [gravação](./progresso-gravacao-tema-escuro.png) | [DocumentView](./documentview-nome-gerado-tema-escuro.png) |
| SmartFile | [inclusão](./inclusao-codigo-tema-smartfile.png) | [validação](./progresso-validacao-tema-smartfile.png) | [gravação](./progresso-gravacao-tema-smartfile.png) | [DocumentView](./documentview-nome-gerado-tema-smartfile.png) |
