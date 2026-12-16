# SmartFile Studio

Para um procedimento completo de criação de tipos documentais e explicação das
propriedades JSON, consulte o [Manual para desenvolvedores — Tipos documentais](../Manual_Desenvolvedor_Tipos_Documentais.md).

O Studio separa definições operacionais dos rascunhos. A janela de trabalho oferece rascunhos e ensaios, padrões publicados e histórico/auditoria. O acesso está em **Configurações → Configuração documental → Abrir SmartFile Studio** e também no botão **Studio** da barra de Documentos. A ação aparece apenas para OWNER/ADMIN da organização ou administrador do sistema.

Na aba **Rascunhos e ensaios**, a árvore à esquerda lista as pastas da organização e os rascunhos salvos. Clique com o botão esquerdo em uma pasta para vinculá-la ao JSON em edição; essa seleção preenche `folder_id` com o identificador real da pasta na organização selecionada. O editor mantém a definição JSON do motor existente, oferece visualização dos campos, salva rascunhos isolados, valida destino e conflitos e executa ensaios sem publicar nem gravar documentos. A gravação usa revisão otimista para detectar alterações concorrentes.

O JSON publicado contém `folder_id` e uma lista ordenada `fields`; cada campo informa `key`, `label`, `type` (`enum`, `integer`, `date` ou `text`) e, para enum, `values`. `display_values` e `date_role` (`admission`/`termination`) são opcionais. A API `DocumentPatternService` publica versões imutáveis por organização, registra SHA-256, mantém histórico e permite desativar a versão ativa. A migração adiciona publicação no schema 32 e preserva rascunhos do schema 31. A interface usa o tema QSS herdado da aplicação e lê o idioma configurado em `user_preferences` (`pt_BR`, `en` ou `es`).

Exemplo mínimo:

```json
{
  "folder_id": 25,
  "fields": [
    {"key":"unit","label":"Unidade","type":"enum","values":["65"]},
    {"key":"employee","label":"Matrícula","type":"integer"},
    {"key":"admission","label":"Data de admissão","type":"date","date_role":"admission"}
  ]
}
```

Índices podem ser declarados separadamente dos metadados com `indices`: cada entrada aponta para um `field` ou herda outro índice com `inherits`. Exemplo: `{"key":"department_scope","inherits":"department"}`. Ciclos e referências inexistentes são rejeitados; a origem é gravada como `INHERITED`.

Os códigos seguem a ordem dos campos e usam `_` como separador. **Padrões publicados** mostra somente a versão ativa de cada chave e permite desativá-la. **Histórico e auditoria** mostra todas as versões, estados, hashes, datas e eventos registrados pelo serviço. Somente a ação de publicar cria ou atualiza um snapshot operacional imutável; rascunhos continuam isolados. OWNER/ADMIN e administradores do sistema podem editar e publicar padrões.

Consulte [INTEGRACAO.md](./INTEGRACAO.md) para os fluxos do GED e [HOMOLOGACAO_FISICA.md](./HOMOLOGACAO_FISICA.md) para procedimentos físicos.
