# Integração do Studio com o GED

## Entregas Beta 11

O fluxo de envio da edição organizacional prepara os snapshots e checksums em
worker Qt. O coordenador serializa envios por protocolo, pede confirmação técnica
remota e persiste `DELIVERED`, a transição da solicitação e auditoria em transação
antes de sinalizar 100%. Essa confirmação técnica ainda não é a confirmação
formal do destinatário. Erros permanecem sujeitos à fila e à repetição do mesmo
protocolo.

O visualizador PDF não confirma recebimentos. O serviço só abre comprovante de
recebimento de saída após o estado formal `ACKNOWLEDGED`/`COMPLETED`, registro
`VERIFIED`, caminho permitido e correspondência de tamanho/SHA-256. A interface
exibe a ação no contexto **Enviados** apenas quando o comprovante verificado
está disponível. Consulte `../RASTREABILIDADE_BETA_11.md` para resultados e
limites da revisão.

## Publicação

Use `DocumentPatternService(database, session_context).publish(organization_id, pattern_key, definition)` com uma definição JSON validada. O serviço confirma organização, pasta ativa, privilégio administrativo e conflitos detectáveis; versão anterior não é alterada e cada publicação recebe SHA-256 e data UTC. `history()` retorna todas as versões. `deactivate()` encerra a resolução operacional sem apagar o registro histórico.

Os conflitos detectáveis são avaliados por quantidade de segmentos e domínios explícitos de enumeração, números e datas. Quando segmentos genéricos podem se sobrepor, a publicação é bloqueada. A resolução repete a validação usando exclusivamente padrões ativos da organização e falha diante de zero ou múltiplas correspondências.

## Inclusão

`DocumentPatternService.interpret(organization_id, code)` resolve e apresenta dados tipados; `add_document(...)` repete a resolução, autorização e verificação da versão ativa antes de chamar `DocumentService.import_document`. O registro em `document_classifications` é criado na mesma transação local da inclusão. A cópia usa UUID, SHA-256, armazenamento e fila de nuvem já existentes. Falha ao enfileirar nuvem é tratada pelo serviço de documentos e mantém o documento local, conforme o comportamento anterior.

A interface operacional de código está em [document_code_dialog.py](../../app/views/document_code_dialog.py), acessível pelos botões **Por código** em Documentos e Captura/PDF. A área administrativa fica em [document_studio_dialog.py](../../app/views/document_studio_dialog.py): abra por **Configurações → Configuração documental → Abrir SmartFile Studio** ou pelo botão **Studio** da barra de Documentos. O editor usa o `DocumentPatternService`, salva rascunhos na tabela isolada `studio_drafts`, vincula `folder_id` ao clicar numa pasta da árvore e ensaia códigos sem gravar documentos. O formulário de importação manual permanece disponível. A referência fornecida está em [integracao-ged.png](./referencias/integracao-ged.png).

O Studio aplica a linguagem do usuário gravada em `user_preferences` (`pt_BR`, `en` ou `es`) e herda o tema global da aplicação. A publicação e a edição de rascunhos são limitadas a OWNER/ADMIN da organização ou administrador do sistema; serviços repetem as permissões e o escopo organizacional antes de persistir. Revisões concorrentes de rascunho são recusadas para evitar sobrescrita silenciosa.

## Integridade

O registro documental conserva o código original, o identificador e versão do padrão, índices, metadados, origem dos índices, pasta, ator e timestamp. O vínculo `ON DELETE RESTRICT` mantém a referência histórica. Documentos classificados devem continuar na pasta registrada; alterações futuras de padrões não reescrevem seu snapshot.

Na exclusão definitiva de item classificado, o aplicativo apaga o arquivo gerenciado e marca o registro documental como conteúdo purgado (`purged_at`), mantendo o snapshot classificatório imutável ligado ao tombstone. O tombstone sai da lixeira e não pode ser restaurado. Para conteúdo não classificado, mantém-se a exclusão física anterior do registro. Arquivos fora do armazenamento gerenciado não são apagados pelo SmartFile. Exclusão de objetos remotos segue o fluxo próprio do provedor e requer validação no H-11.

A migração do Studio introduziu padrões publicados no schema 32 e snapshots de vínculos no schema 34. O schema 36 adiciona, sem reescrever snapshots existentes, a lista de chaves pesquisáveis; o schema 37 adiciona o timestamp de purga. Migrações 29–35 (preferências, departamentos, rascunhos e temas) continuam compondo a cadeia incremental.

## Formulário e pesquisa

O objeto opcional `presentation` permite definir `name`, `field_order` e configurações por campo (`label`, `visible`, `editable`, `fixed_value`, `default_value`, `help_text`, validação, rótulos de enum e `searchable`). Valores fixos e ocultos são validados pelo mesmo motor do código documental. Ele não cria um formulário de inclusão: as modalidades permanecem convencional e por código. A tela de detalhes apresenta apenas campos visíveis da versão associada. Título e código original e campos explicitamente pesquisáveis participam da busca inteligente, sempre limitados à organização corrente. Campos ocultos são excluídos da busca por padrão explícito de segurança.

O objeto opcional `naming` aceita `locale` e `template`. O template aceita referências `{campo}` e operações tipadas `upper`/`lower` para texto, `number` para números, `date.short` para datas e `bool.label` para booleanos. `locale: "system"` usa a localização ativa do SmartFile; uma localização regional explicitada no padrão fixa a saída para aquele padrão. O motor formata valores já tipados e persiste `{locale, template, result}` junto dos metadados do snapshot. O nome documental efetivo é passado à importação e a extensão da origem é preservada. Padrões legados sem `naming` continuam usando seus títulos anteriores.

## Matriz operacional

| Perfil | Consultar/abrir | Importar | Favoritar | Renomear, mover ou editar metadados | Excluir/restaurar | Pastas e Studio |
|---|---:|---:|---:|---:|---:|---|
| OWNER/ADMIN organizacional | Sim | Sim | Sim | Conforme `document.update` | Conforme `document.delete` | Administração organizacional |
| EDITOR | Sim | Sim | Sim | Não | Não | Sem administração de pastas ou Studio |
| VIEWER | Sim | Não | Não | Não | Não | Sem administração |

Serviços repetem as verificações, revalidam associação/estado da sessão e papel atual. A matriz descreve permissões do aplicativo; não representa proteção contra cópia ou alteração direta no sistema operacional.

## Limites de segurança de armazenamento

O SmartFile mantém arquivos em armazenamento gerenciado e registra integridade por hash, mas a proteção contra um usuário do sistema operacional que tenha acesso ao diretório depende das permissões NTFS/POSIX, da conta de serviço e da política de backup/EDR implantadas. Sincronização remota tem estados e falhas externos; homologação com contas de teste continua necessária. O aplicativo não promete impedir alterações externas ao processo.

## Execução local

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pip install 'pytest>=8,<10'
.venv/bin/python run.py
.venv/bin/python -m pytest tests/test_document_pattern_service.py tests/test_document_pattern_ui.py
```

Ao implementar sincronização remota específica para padrões, não publique rascunhos na fila de documentos: publique somente snapshots JSON versionados e mantenha a separação por organização.
