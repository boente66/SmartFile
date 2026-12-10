# SmartFile Studio — fundação do motor (fase 2)

Esta entrega é incremental, não é uma versão operacional do Studio. O núcleo puro está em `app/services/document_pattern_engine.py`, com exemplos e testes. Não há publicação, persistência, interface, autenticação própria nem integração com o GED neste commit.

## Referência de implementação

Um padrão JSON por versão; o usuário define nomes, ordem, tipos e índices. Vínculos usam IDs estáveis; o exemplo RH não é uma regra fixa. O serviço futuro deverá fornecer exclusivamente a árvore da organização ativa e autorizada, e verificar permissões novamente ao confirmar o armazenamento. O motor não é uma barreira de acesso.

- `examples/rh.json`: padrão de demonstração.
- `examples/rh_folders.json`: árvore fictícia, SP 65 e MG 70.
- `HOMOLOGACAO_FISICA.md`: roteiro local de testes e correções.
- `INTEGRACAO.md`: trabalho restante, critérios e decisões a validar.

## Contrato inicial

Campos: string, int, decimal, bool e date. Decimal literal usa string, evitando float; datas usam formato explícito. Campos obrigatórios por padrão. Campo opcional vazio conserva posição e retorna None. Separador literal não pode aparecer no valor; não há escape nesta versão. Inteiros normalizam zeros à esquerda; use string para identificadores. Validações comparam dois campos do mesmo tipo; ausência de qualquer operando rejeita a regra. Operadores ==, !=, <, <=, >, >= (bool apenas igualdade/diferença). Todas as regras devem passar. Não há execução arbitrária, funções, laços ou operadores lógicos compostos neste incremento.

Herança acumula índices próprios, proíbe sobreposição e exige chaves completas para destinos explícitos. Uma pasta com inherit=false não recebe índices do pai, mas a árvore precisa permanecer íntegra. A publicação futura deve rejeitar conflitos também entre padrões ativos. Resultados usam ID de pasta e valores Python tipados, não caminhos. Datas e decimais deverão ser serializados explicitamente pela persistência futura.
