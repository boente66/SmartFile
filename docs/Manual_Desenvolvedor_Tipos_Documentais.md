# Manual para desenvolvedores — tipos documentais

**Atualizado:** 23/12/2026
**Público:** desenvolvedores documentais e administradores autorizados

O SmartFile Studio cria rascunhos, executa ensaios, valida e publica padrões documentais. O ensaio interpreta um código sem gravar um documento. A publicação cria uma versão imutável para a organização selecionada.

## Acesso e contrato

Abra **Configurações → Configuração documental → Abrir SmartFile Studio** ou use **Studio** no módulo Documentos. É necessário ser `OWNER`/`ADMIN` da organização ou administrador do sistema; o serviço volta a verificar as permissões ao gravar e publicar.

O motor canônico aceita o contrato abaixo. Não converta a definição para um objeto composto apenas por `folder_id`, `key` e `label`.

| Propriedade | Uso |
|---|---|
| `name` | Nome legível do padrão. |
| `version` | Versão inteira declarada na definição. |
| `separator` | Separador de segmentos, por exemplo `_`. |
| `fields` | Lista ordenada de campos tipados; a ordem corresponde aos segmentos do código. |
| `classification` | Campos que compõem os índices de classificação. |
| `validation` | Regras relacionais entre campos, como comparação cronológica de datas. |
| `presentation` | Configuração opcional de rótulos, visibilidade e busca de metadados. Não cria uma modalidade de inclusão. |
| `naming` | Composição opcional do nome documental a partir dos valores interpretados. |

Tipos suportados pelo motor: `string`, `int`, `decimal`, `bool` e `date`. Campos também aceitam `required`, `allowed_values`, `min`, `max` e `max_length` conforme o tipo. Datas usam `format`: `ddMMyyyy`, `yyyyMMdd`, `dd/MM/yyyy` ou `yyyy-MM-dd`. Verifique os limites e regras no [`DocumentPatternEngine`](../app/services/document_pattern_engine.py).

Exemplo completo baseado em Recursos Humanos, disponível em [`rh.json`](studio/examples/rh.json):

```json
{
  "name": "Recursos Humanos",
  "version": 1,
  "separator": "_",
  "fields": [
    {"name": "unidade", "type": "int", "allowed_values": [65, 70]},
    {"name": "setor", "type": "string", "allowed_values": ["RH"]},
    {"name": "tipo_documental", "type": "int", "allowed_values": [1, 2, 3, 4, 5, 6]},
    {"name": "matricula", "type": "string", "max_length": 32},
    {"name": "descricao", "type": "string", "max_length": 100},
    {"name": "data_admissao", "type": "date", "format": "ddMMyyyy"},
    {"name": "data_demissao", "type": "date", "format": "ddMMyyyy"}
  ],
  "classification": ["unidade", "setor", "tipo_documental"],
  "validation": [{
    "left": "data_demissao", "operator": ">=", "right": "data_admissao",
    "message": "A data de demissão não pode ser anterior à data de admissão."
  }]
}
```

Índices de classificação vêm dos campos declarados e dos vínculos da pasta. Configure índices próprios ou herdados em **Editar índices da pasta**. A resolução registra valor e origem; a pasta marcada como destino é o local proposto para o documento. Uma pasta só recebe documentos quando é destino e os índices de classificação necessários estão resolvidos.

## Apresentação, nomeação e pesquisa

O aplicativo mantém as modalidades **Inclusão convencional** e **Por código documental**. No segundo modo, o usuário informa o código completo; campos extraídos e nome gerado são apresentados para conferência em modo somente leitura. O administrador não cria uma terceira modalidade de formulário.

Exemplo de extensão ao JSON (as chaves em `fields` devem corresponder aos nomes definidos em `fields`):

```json
"presentation": {
  "name": "Rescisão de colaborador",
  "field_order": ["unidade", "matricula", "data_demissao"],
  "fields": {
    "unidade": {"label": "Unidade", "fixed_value": "65", "visible": false, "editable": false},
    "matricula": {"label": "Matrícula", "help_text": "Identificador interno do colaborador.", "searchable": true},
    "data_demissao": {"label": "Data de rescisão", "searchable": false}
  }
}
```

Configure a nomeação separadamente no objeto `naming`:

```json
"naming": {
  "locale": "system",
  "template": "{descricao:upper} {data_admissao:date.short} {data_demissao:date.short}"
}
```

`locale` aceita `system`, `pt-BR`, `en-US`, `en-GB`, `de-DE`, `ja-JP` ou
`es-ES`. `system` usa a localização ativa do SmartFile. A máscara declarada em
`fields[].format` é de entrada e não muda com o idioma; `date.short` formata a
data já interpretada para o nome, sempre com ano de quatro dígitos. Operações
tipadas: `upper` e `lower` em texto, `number` em inteiros/decimais,
`date.short` em datas e `bool.label` em booleanos. Exemplo: com localização
`pt-BR`, o código `65_RH_4_1024_RESCISAO_01012024_01122026` pode gerar
`RESCISAO 01-01-2024 01-12-2026.pdf`. O nome, a localização e o modelo usados
ficam no snapshot; publicar outra versão ou trocar idioma não renomeia arquivos
existentes. Padrões sem `naming` mantêm o comportamento legado.

O painel de detalhes mostra apenas metadados classificados com `visible` habilitado. A busca inteligente considera título/código original e valores de campos marcados `searchable`; campos invisíveis ficam fora do índice por padrão. O snapshot inclui essa seleção de busca. Alterar e publicar uma nova versão não reescreve classificações existentes.

O EDITOR organizacional pode incluir e consultar documentos e usar favorito, mas não renomeia, move, altera metadados consolidados, exclui documentos ou administra pastas/padrões. OWNER/ADMIN mantém as ações segundo as permissões organizacionais. Consulte a matriz e os limites de implantação em [INTEGRACAO.md](studio/INTEGRACAO.md).

## Passo a passo — criar e ensaiar

1. No módulo **Documentos**, confirme que a organização ativa e a árvore de pastas correspondem ao ambiente de homologação.
2. Abra o **SmartFile Studio**. A janela segue a organização visual mostrada nas capturas: árvore à esquerda, JSON no centro e ensaio à direita. Na árvore, selecione a pasta real que receberá o documento.
3. Selecione **Editar índices da pasta**. Defina os valores próprios e/ou a herança necessária; marque a pasta como destino. Salve a configuração.
4. Selecione **Novo** na barra superior. Informe o identificador do padrão em **Propriedades** e edite o JSON no painel central. A numeração de linhas e o realce de sintaxe ajudam a revisar a estrutura.
5. Preserve a ordem dos campos: cada segmento do código será convertido pelo tipo correspondente. Confira `allowed_values`, limites, formatos de data, `classification` e regras em `validation`.
6. No painel **Ensaio (Visualização)**, digite o código completo. Para RH, use `65_RH_4_1024_RESCISAO_01012024_01122026`.
7. Selecione **Executar ensaio**. Confira os três índices de classificação e a origem de cada um, os quatro metadados extraídos e a pasta de destino.

![SmartFile Studio real — ensaio RH no tema claro](studio/studio-ensaio-tema-light.png)

8. Repita em **Claro**, **Escuro** e **SmartFile** para conferir legibilidade e realce JSON. As imagens são capturas da janela Qt real; o ensaio foi executado com banco temporário e dados fictícios.

![SmartFile Studio real — ensaio RH no tema escuro](studio/studio-ensaio-tema-dark.png)

![SmartFile Studio real — ensaio RH no tema SmartFile](studio/studio-ensaio-tema-smartfile.png)

9. Se o ensaio falhar, leia a mensagem, corrija a definição ou os vínculos e execute novamente. Verifique de modo intencional uma data de desligamento anterior à admissão e um valor não permitido para confirmar a recusa.
10. Selecione **Salvar** na barra superior para persistir a revisão de trabalho. O rascunho não altera padrões publicados.

## Validar, publicar e auditar

1. Depois de concluir os ensaios, selecione **Validar** na barra superior. A validação confere a definição atual, conflitos detectáveis, índices e destino.
2. Revise novamente a organização, os vínculos e a versão. Qualquer edição invalida a validação anterior; valide outra vez.
3. Use **Publicar** somente após a aprovação da mudança. O serviço grava versão e hash, preserva o histórico e registra auditoria.
4. Na aba **Padrões publicados**, confira o estado da versão. Em **Histórico e auditoria**, revise as versões anteriores e eventos.
5. Para interromper o uso de um padrão, use a ação de desativação disponível na lista publicada. A versão e os registros históricos não devem ser apagados manualmente.

Padrões publicados são interpretados dentro do escopo da organização. Se mais de um padrão compatível puder classificar o mesmo código, a inclusão deve ser bloqueada para revisão, sem escolha silenciosa de destino.

## Compatibilidade e preservação

Definições armazenadas por versões beta anteriores no formato `folder_id`/`fields[key,label,type]` são lidas por um adaptador em memória e encaminhadas ao motor canônico. A leitura não regrava nem remove o JSON armazenado. A migração v34 acrescenta snapshots imutáveis dos vínculos publicados; v35 amplia as preferências de tema; v36 acrescenta campos pesquisáveis com padrão vazio para classificações existentes; v37 registra purga de conteúdo sem apagar a classificação imutável. Consulte o [relatório de consolidação](relatorios/CONSOLIDACAO_SMARTFILE.md), o [relatório da issue #12](studio/RELATORIO_ISSUE_12.md) e o [roteiro de homologação](studio/HOMOLOGACAO_FISICA.md).

## Execução e contribuição

Na raiz do projeto, execute os testes com:

```bash
QT_QPA_PLATFORM=offscreen .venv/bin/pytest -q
```

Mudanças no motor devem manter autorização, isolamento organizacional, imutabilidade de publicação e interpretação vinculada à versão publicada. Não execute migrações destrutivas em dados do proprietário. Para obter evidências físicas, siga o roteiro de homologação.
