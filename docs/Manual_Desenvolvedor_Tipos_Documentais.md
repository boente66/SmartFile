# Manual para desenvolvedores — Tipos documentais

**Atualizado em:** 13/12/2026
**Escopo:** SmartFile Studio, definições JSON e classificação automática

Este guia explica como cadastrar um tipo documental para que o SmartFile
interprete códigos, grave metadados e encaminhe documentos à pasta configurada.
O procedimento é feito no SmartFile Studio; não é necessário inserir JSON
diretamente no banco de dados.

## Requisitos e acesso

- A organização deve estar ativa e ter as pastas de destino criadas.
- Para publicar padrões, entre como `OWNER` ou `ADMIN` da organização, ou como
  administrador do sistema. O serviço também verifica a permissão no momento da
  gravação.
- A criação e o ensaio de um rascunho não publicam o tipo nem gravam documentos.

Abra **Configurações → Configuração documental → Abrir SmartFile Studio** ou
selecione **Studio** na barra do módulo Documentos.

![SmartFile Studio — árvore de pastas, editor JSON e ensaio](relatorios/studio-editor-atualizado.png)

> A captura ilustra o fluxo do editor. Os nomes dos botões podem variar conforme
> a versão e o idioma configurados.

## Formato da definição JSON

Uma definição tem uma pasta de destino e uma lista ordenada de campos. A ordem
dos campos também determina a ordem das partes no código documental.

```json
{
  "folder_id": 25,
  "fields": [
    {
      "key": "unit",
      "label": "Unidade",
      "type": "enum",
      "values": ["65", "66"],
      "display_values": {
        "65": "São Paulo",
        "66": "Recife"
      }
    },
    {
      "key": "employee",
      "label": "Matrícula",
      "type": "integer",
      "name_field": true
    },
    {
      "key": "admission",
      "label": "Data de admissão",
      "type": "date",
      "date_role": "admission"
    },
    {
      "key": "department",
      "label": "Departamento",
      "type": "text",
      "max_length": 60
    }
  ],
  "indices": [
    {"key": "unit", "field": "unit"},
    {"key": "employee", "field": "employee"},
    {"key": "department", "field": "department"}
  ]
}
```

Substitua `25` pelo ID real da pasta da sua organização. No Studio, clique na
pasta na árvore à esquerda: o editor preenche `folder_id` automaticamente. Não
copie IDs de outra organização ou de um ambiente diferente.

### Propriedades

| Propriedade | Obrigatória | Uso |
|---|---:|---|
| `folder_id` | Sim | ID de uma pasta ativa da mesma organização. |
| `fields` | Sim | Lista ordenada com 1 a 40 campos. |
| `key` | Sim | Chave única: começa com letra; depois aceita letras, números e `_`; até 50 caracteres. |
| `label` | Sim | Nome legível exibido na interpretação; até 100 caracteres. |
| `type` | Sim | `enum`, `integer`, `date` ou `text`. |
| `values` | Para `enum` | Valores permitidos no código; deve ser uma lista não vazia. |
| `display_values` | Não | Mapeia o valor codificado para um nome amigável na tela. |
| `date_role` | Não | Em datas, use `admission` ou `termination` para validar a ordem entre admissão e desligamento. |
| `max_length` | Não | Limite do campo `text`; padrão 120 caracteres. |
| `name_field` | Não | Quando `true`, o valor do campo será usado como título do documento. Sem ele, o código completo é usado como título. |
| `index` | Não | Se `false`, exclui o campo do índice gerado automaticamente. O padrão é `true`. |
| `indices` | Não | Define chaves de índice; cada item aponta para `field` ou herda outra chave por `inherits`. |

Tipos aceitos no código:

- `enum`: o segmento precisa coincidir com um item de `values`;
- `integer`: aceita somente dígitos. Zeros à esquerda são aceitos, mas o valor
  interpretado é numérico;
- `date`: formato `DDMMAAAA`, por exemplo `15032020`;
- `text`: texto não vazio até o limite definido em `max_length`.

As chaves dos campos não podem se repetir. Se `indices` for informado, cada
entrada deve ter exatamente uma das propriedades `field` ou `inherits`; as
referências precisam existir e não podem formar ciclos. Sem `indices`, cada
campo com `index` diferente de `false` gera um índice com o mesmo nome.

## Passo a passo no SmartFile Studio

1. Crie ou confirme a pasta de destino no módulo **Documentos**.
2. Abra o Studio e selecione a organização correta no seletor.
3. Na aba **Rascunhos e ensaios**, selecione **Novo rascunho**.
4. Na árvore à esquerda, clique na pasta desejada. Confira se o destino e o
   `folder_id` foram atualizados no editor.
5. Informe o identificador do padrão no campo de nome. Use um identificador
   estável, por exemplo `rh.employee`; são aceitos letras, números, `.`, `_` e
   `-`, até 80 caracteres.
6. Edite o JSON. Mantenha aspas duplas, vírgulas entre propriedades e nenhuma
   vírgula após o último item. A aba **Visualização** ajuda a conferir os campos.
7. Selecione **Salvar rascunho**. Rascunhos ficam isolados por organização e
   podem ser reabertos para edição.
8. Selecione **Validar**. A validação confere a estrutura, pasta, campos e
   possíveis sobreposições com padrões ativos.
9. No painel **Ensaio do padrão**, digite um exemplo com os segmentos separados
   por sublinhado `_` e selecione **Executar ensaio**.
10. Corrija o JSON e repita o ensaio até conferir valores interpretados, índices
    e pasta de destino.
11. Salve e valide novamente depois de cada alteração. A edição invalida a
    validação anterior.
12. Quando a validação estiver aprovada, selecione **Publicar padrão** e confira
    o estado no histórico.

Com o exemplo JSON acima, o código de teste é:

```text
65_001024_15032020_Financeiro
```

Os quatro segmentos correspondem, na ordem, a `unit`, `employee`, `admission` e
`department`. O uso de `_` dentro de um valor não é suportado como escape: o
separador divide o código em segmentos.

## Inclusão e manutenção

Depois da publicação, usuários com permissão de importação podem escolher a
inclusão **Automática** e informar um código documental. O SmartFile localiza um
único padrão ativo compatível dentro da organização, interpreta os campos e
grava o documento na pasta configurada. A inclusão **Manual** permite informar
título e descrição e escolher a pasta sem usar um padrão.

Cada publicação cria uma versão imutável e registra seu SHA-256. Publicar de novo
com o mesmo identificador cria uma nova versão e desativa a anterior para novas
interpretações; classificações já gravadas conservam a versão e os metadados
originais. Use **Histórico e auditoria** para conferir versões e **Desativar**
para impedir novas interpretações sem apagar o histórico.

Padrões distintos que aceitem os mesmos segmentos podem ser ambíguos. A validação
e a interpretação bloqueiam sobreposições detectáveis, mas casos genéricos podem
depender dos valores de domínio declarados. Prefira `enum` com valores explícitos
e ensaie códigos representativos antes de publicar.

## Regras para alterações de código

- Preserve as validações e autorizações em `DocumentPatternService`; a interface
  não substitui as verificações do serviço.
- Mantenha os rascunhos separados dos padrões publicados.
- Mantenha o escopo organizacional em toda consulta e gravação.
- Classificações devem continuar vinculadas à versão publicada e à pasta
  registradas quando o documento foi incluído.

Veja também [SmartFile Studio](studio/README.md) e [Integração com o GED](studio/INTEGRACAO.md).
