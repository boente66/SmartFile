# Integração do Studio com o GED

## Publicação

Use `DocumentPatternService(database, session_context).publish(organization_id, pattern_key, definition)` com uma definição JSON validada. O serviço confirma organização, pasta ativa, privilégio administrativo e conflitos detectáveis; versão anterior não é alterada e cada publicação recebe SHA-256 e data UTC. `history()` retorna todas as versões. `deactivate()` encerra a resolução operacional sem apagar o registro histórico.

Os conflitos detectáveis são avaliados por quantidade de segmentos e domínios explícitos de enumeração, números e datas. Quando segmentos genéricos podem se sobrepor, a publicação é bloqueada. A resolução repete a validação usando exclusivamente padrões ativos da organização e falha diante de zero ou múltiplas correspondências.

## Inclusão

`DocumentPatternService.interpret(organization_id, code)` resolve e apresenta dados tipados; `add_document(...)` repete a resolução, autorização e verificação da versão ativa antes de chamar `DocumentService.import_document`. O registro em `document_classifications` é criado na mesma transação local da inclusão. A cópia usa UUID, SHA-256, armazenamento e fila de nuvem já existentes. Falha ao enfileirar nuvem é tratada pelo serviço de documentos e mantém o documento local, conforme o comportamento anterior.

A interface operacional de código está em [document_code_dialog.py](../../app/views/document_code_dialog.py), acessível pelos botões **Por código** em Documentos e Captura/PDF. A área administrativa fica em [document_studio_dialog.py](../../app/views/document_studio_dialog.py): abra por **Configurações → Configuração documental → Abrir SmartFile Studio** ou pelo botão **Studio** da barra de Documentos. O editor usa o `DocumentPatternService`, salva rascunhos na tabela isolada `studio_drafts`, vincula `folder_id` ao clicar numa pasta da árvore e ensaia códigos sem gravar documentos. O formulário de importação manual permanece disponível. A referência fornecida está em [integracao-ged.png](./referencias/integracao-ged.png).

O Studio aplica a linguagem do usuário gravada em `user_preferences` (`pt_BR`, `en` ou `es`) e herda o tema global da aplicação. A publicação e a edição de rascunhos são limitadas a OWNER/ADMIN da organização ou administrador do sistema; serviços repetem as permissões e o escopo organizacional antes de persistir. Revisões concorrentes de rascunho são recusadas para evitar sobrescrita silenciosa.

## Integridade

O registro documental conserva o código original, o identificador e versão do padrão, índices, metadados, origem dos índices, pasta, ator e timestamp. O vínculo `ON DELETE RESTRICT` mantém a referência histórica. Documentos classificados devem continuar na pasta registrada; alterações futuras de padrões não reescrevem seu snapshot.

A migração do Studio usa o schema 32. Ela preserva as migrações 29 (preferências), 30 (departamentos) e 31 (rascunhos isolados) e acrescenta padrões publicados e classificações. A atualização de um banco v31 mantém seus rascunhos.

## Execução local

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pip install 'pytest>=8,<10'
.venv/bin/python run.py
.venv/bin/python -m pytest tests/test_document_pattern_service.py tests/test_document_pattern_ui.py
```

Ao implementar sincronização remota específica para padrões, não publique rascunhos na fila de documentos: publique somente snapshots JSON versionados e mantenha a separação por organização.
