# SmartFile Studio — fundação do motor (fase 2)

Esta entrega incremental oferece editor de rascunhos e ensaios administrativos. Acesse Central de Configurações → Configuração documental → Abrir SmartFile Studio, em organização com controle de acesso e permissão studio.view. O núcleo puro está em `app/services/document_pattern_engine.py`; rascunhos persistem no SQLite (schema 31), e o serviço usa IDs reais da organização ativa. Não há publicação, classificação operacional no GED, nem nova estrutura de unidades/departamentos nesta entrega.

## Referência de implementação

Um padrão JSON por versão; o usuário define nomes, ordem, tipos e índices. Vínculos usam IDs estáveis; o exemplo RH não é uma regra fixa. O serviço administrativo fornece a árvore da organização ativa e autorizada. A integração futura com o GED deverá verificar permissões novamente ao confirmar o armazenamento. O motor não é uma barreira de acesso.

- `examples/rh.json`: padrão de demonstração.
- `examples/rh_folders.json`: árvore fictícia, SP 65 e MG 70.
- `HOMOLOGACAO_FISICA.md`: roteiro local de testes e correções.
- `INTEGRACAO.md`: trabalho restante, critérios e decisões a validar.

## Contrato inicial

Campos: string, int, decimal, bool e date. Decimal literal usa string, evitando float; datas usam formato explícito. Campos obrigatórios por padrão. Campo opcional vazio conserva posição e retorna None. Separador literal não pode aparecer no valor; não há escape nesta versão. Inteiros normalizam zeros à esquerda; use string para identificadores. Validações comparam dois campos do mesmo tipo; ausência de qualquer operando rejeita a regra. Operadores ==, !=, <, <=, >, >= (bool apenas igualdade/diferença). Todas as regras devem passar. Não há execução arbitrária, funções, laços ou operadores lógicos compostos neste incremento.

Herança acumula índices próprios, proíbe sobreposição e exige chaves completas para destinos explícitos. Uma pasta com inherit=false não recebe índices do pai, mas a árvore precisa permanecer íntegra. A publicação futura deve rejeitar conflitos também entre padrões ativos. Resultados usam ID de pasta e valores Python tipados, não caminhos. Datas e decimais deverão ser serializados explicitamente pela persistência futura.

## Uso do editor atual

Crie pastas pelo GED existente (em banco fictício). Abra Studio, informe nome, cole o padrão JSON, selecione uma pasta e clique Editar índices da pasta. Configure um objeto JSON de índices próprios, herança e destino explícito. Atualizar propriedades mostra valores efetivos e origem. Validar detecta conflitos; Ensaiar recebe o código completo. Salvar rascunho persiste inclusive JSON ainda incompleto, sem ativá-lo. Abra rascunhos pela lista e botão Abrir. A revisão otimista impede sobrescrever uma versão local desatualizada. Não há botão Publicar nesta entrega.

Exemplo RH: crie São Paulo e Minas Gerais e as subpastas RH/Férias/Contratos (ou toda a estrutura de demonstração). Configure unidade 65 ou 70 na pasta superior, setor RH na pasta RH e tipo_documental 2 ou 3 na pasta final, marcando-a como destino. Copie examples/rh.json no editor; os IDs de examples/rh_folders.json são fictícios, não devem ser usados para persistir vínculos.

Permissões iniciais: OWNER e ADMIN conforme o modelo de papéis existente, além do administrador global com associação ativa conforme regras existentes; não há delegação granular ainda. A interface utiliza o tema vigente e parte das strings passa pelo tradutor; traduções completas dependem de revisão posterior. Não testado fisicamente.
