# SmartFile Studio

O Studio separa definições operacionais de rascunhos. Na Fase 3, a API `DocumentPatternService` publica JSON imutável por organização, registra SHA-256 e versão, mantém histórico e permite desativar a versão ativa. A migração adiciona publicação no schema 32 e preserva rascunhos do schema 31. O JSON publicado contém `folder_id` e uma lista ordenada `fields`; cada campo informa `key`, `label`, `type` (`enum`, `integer`, `date` ou `text`) e, para enum, `values`. `display_values` e `date_role` (`admission`/`termination`) são opcionais.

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

Os códigos seguem a ordem dos campos e usam `_` como separador. O botão **Padrões** abre o editor administrativo JSON para publicar versões, consultar o histórico e desativar a versão ativa. O editor não salva rascunhos no ambiente operacional; cada envio válido cria diretamente um snapshot publicado e imutável. OWNER/ADMIN e administradores do sistema podem publicar.

Consulte [INTEGRACAO.md](./INTEGRACAO.md) para os fluxos do GED e [HOMOLOGACAO_FISICA.md](./HOMOLOGACAO_FISICA.md) para procedimentos físicos.
