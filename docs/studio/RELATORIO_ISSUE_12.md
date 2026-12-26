# Relatório técnico — issue #12

## Atualização — Beta 11 Organizacional (26/12/2026)

A issue foi revisada contra o estado atual da branch. Os refinamentos do Studio,
classificação, nomeação, permissões e exclusão documentados abaixo permanecem
presentes. Nesta revisão, foram ajustados o envio em segundo plano, a ordem do
percentual de conclusão, a concorrência por protocolo e a autorização/visibilidade
do comprovante de recebimento. O visualizador passou a usar ícones na barra e
deixou de confirmar recebimento dentro do PDF.

Os testes focados executados nesta revisão estão registrados em
[`../RASTREABILIDADE_BETA_11.md`](../RASTREABILIDADE_BETA_11.md). A suíte integral,
a auditoria completa de distribuição, os builds beta.11, a instalação em máquinas
físicas e a homologação comercial continuam pendentes. Portanto, o estado da
issue permanece **aguardando validação**, sem aceite comercial.

**Branch:** `feat/smartfile-studio`  
**Escopo:** investigação e correções automatizáveis dos impedimentos da homologação comercial. Este relatório não concede aprovação comercial: scanners, instalações, armazenamento remoto e política operacional exigem nova homologação pelo responsável.

## Evidências e correções

| ID | Evidência observada no código/testes | Correção aplicada | Cobertura automatizada |
|---|---|---|---|
| AUTH-01 | O papel EDITOR possuía `document.update` e `folder.*`; várias ações de UI/serviço usavam `document.update` como substituto de exclusão, permitindo alteração administrativa indevida. | EDITOR agora importa e favorita, sem editar/mover/renomear/excluir nem administrar pastas. Ações usam permissões específicas; serviços revalidam associação ativa, sessão e papel vigente. | `test_auth.py`, `test_document_service.py`, `test_document_view_responsive.py`. |
| DEL-01 | O snapshot classificatório imutável impedia a exclusão definitiva do documento e o diálogo orientava que a ação estava bloqueada. | Schema v37 registra a purga do conteúdo em `purged_at`: o arquivo gerenciado e a quota local são removidos, o snapshot imutável permanece vinculado a um tombstone oculto da lixeira e restauração é recusada. Itens não classificados continuam removidos normalmente. | `test_document_service.py` verifica conteúdo, quota/registro, snapshot preservado, lixeira e recusa de restauração. |
| DEL-03 | A reconstrução da tabela Qt podia ocorrer dentro da execução de uma ação do menu de contexto da lixeira. | A atualização após exclusão individual e esvaziamento é enfileirada para depois do retorno da ação e do fechamento do menu. | `test_document_trash_ui.py` abre um menu Qt, dispara cada operação e confirma que a atualização ocorre com o menu fechado. |
| DATA-02 | Um registro na lixeira podia bloquear a inclusão de novo documento com o mesmo conteúdo, embora não estivesse mais ativo no GED. | A verificação de duplicidade considera somente documentos `ACTIVE`; o registro anterior permanece na lixeira para rastreabilidade. | `test_document_storage.py` confirma reimportação após exclusão lógica e mantém a rejeição quando já existe cópia ativa. |
| DEL-02 | Excluir árvore de pastas podia remover destino dependente e deixar documentos sem pasta de forma pouco clara. | Bloqueia destinos referenciados por classificações/padrões ativos ou rascunhos; confirma impacto, preserva comportamento anterior de mover documentos não classificados à raiz e audita documentos movidos. | `test_organizations.py`. |
| UX-01 | Ensaio de destino válido podia apresentar `ID: None`; estados eram expostos em inglês; publicação não pedia confirmação e criação de subpasta exigia sair do Studio. | Mostra contagem de destinos, estados localizados, confirmação e criação integrada de subpastas com autorização/auditoria. | `test_document_pattern_ui.py`, `test_studio_view.py`. |
| UX-02 / HOM02-001 | A segunda homologação rejeitou a terceira modalidade “formulário amigável”; ela duplicava o fluxo sem resolver nomeação e apresentação. | Removida a terceira modalidade e preservadas somente inclusão convencional e por código. `presentation` permanece para rótulos, visibilidade e pesquisa, sem gerar outro formulário de inclusão. | `test_document_pattern_ui.py` verifica as duas modalidades e a ausência do formulário independente. |
| HOM02-002/005/006 | O código integral era usado como nome e faltava regra declarativa de nomeação tipada e localizada. | `naming.template` formata valores interpretados por tipo e região. O nome, a localização, as máscaras de entrada/saída e o resultado ficam no snapshot; a extensão é preservada. | `test_document_pattern_engine.py` verifica cinco regiões; `test_document_pattern_service.py` verifica o nome completo e o snapshot persistido. |
| HOM02-003 | A inclusão não apresentava progresso ao operador. | Worker mantém a janela responsiva, mostra janela de progresso com percentuais e etapa; a gravação usa estado indeterminado e 100% só é emitido depois do retorno da inclusão local. | Fluxos de inclusão usam `FileOperationWorker`; a suíte integral desta revisão está em execução. |
| HOM02-004 | A apresentação no GED não acompanhava um nome amigável configurado. | O ensaio e a inclusão por código exibem e gravam o título gerado, sem permitir edição arbitrária no fluxo por código. | Teste de persistência do nome e teste do ensaio do Studio. |
| DATA-01 | Metadados classificados eram persistidos, mas a busca inteligente não consultava código original nem metadados. | Schema v36 guarda chaves pesquisáveis no snapshot; busca combina código original e valores dessas chaves, restrita à organização. Campos ocultos não são indexados por padrão. | `test_document_pattern_ui.py` cobre código, campo pesquisável e exclusão de campo privado. |
| UI-01 | O painel de detalhes mostrava dados técnicos de armazenamento a perfis operacionais e não apresentava metadados amigáveis do snapshot. | Mostra campos configurados e oculta caminho/hash/IDs remotos de quem não tem permissão de atualização. | UI coberta pelos fluxos de padrão e permissões existentes; instalar e revisar visualmente continua pendente. |

## Limites de afirmação

- As hipóteses acima foram reproduzidas em código ou em banco temporário; não são afirmações de perda real de dados em produção.
- Não há evidência nesta execução de exclusão externa maliciosa, alteração de arquivo pelo sistema operacional, conflito real de OneDrive, falha de scanner ou recuperação após queda de energia. Esses vetores permanecem riscos a validar, não falhas confirmadas.
- O hash e o armazenamento gerenciado detectam/organizam integridade dentro dos fluxos do aplicativo; proteção contra processo/usuário com acesso direto ao diretório depende de ACL NTFS/POSIX, conta de execução, backup e política de infraestrutura.
- Operações remotas não foram executadas contra contas reais. As mudanças locais mantêm o comportamento de sincronização existente; conflitos de exclusão/reaparecimento precisam de teste em conta autorizada.

## Decisões técnicas

- `presentation` continua compatível para rótulos, visibilidade, valores fixos/predefinidos e pesquisa, mas não oferece uma terceira modalidade de inclusão. `naming` é opcional; padrões antigos sem essa propriedade continuam interpretados e seus documentos existentes não são renomeados.
- `document_classifications` continua imutável. Schema v36 acrescenta `searchable_fields_json` com default vazio para snapshots existentes; a inclusão nova grava a seleção. Schema v37 acrescenta `documents.purged_at`, sem modificar snapshots existentes.
- A autorização de serviço é a fonte de segurança. Controles de interface refletem as mesmas permissões para reduzir ações confusas, mas não substituem a validação na camada de serviços.
- Exclusão lógica, descarte local e restauração continuam reservados a `document.delete`. A purga local não apaga objetos já enviados ao provedor de nuvem; exclusão remota segue o fluxo próprio do provedor e requer validação no H-11.

## Validação desta entrega

Nesta revisão, os testes focados do motor, serviço, diálogo de inclusão, integração do Studio e tema concluíram com **51 passed, 1 warning, 0 failed** em 70,58 s. O aviso é a depreciação da API `fitz` fornecida pelo PyMuPDF. A suíte integral `QT_QPA_PLATFORM=offscreen .venv/bin/pytest -q` não chegou ao resumo: após cerca de 80 minutos, permaneceu em espera prolongada de I/O do disco (estado `D`/`folio_wait_bit_common`) em um teste de Captura/PDF e foi encerrada por SIGTERM. Portanto, o total integral desta revisão é **não verificado**; não se deve inferir aprovação a partir dos testes focados. `git diff --check` passou. Capturas Qt reais com banco temporário documentam inclusão, progresso e DocumentView nos três temas; não substituem a terceira homologação física.

## Requisitos ainda sem aceite comercial

Esta entrega cobre a matriz básica de documentos/pastas e o formulário/pesquisa de metadados. Permanecem fora do aceite final, entre outros: ensaio de hardware scanner/PDF em Windows/Linux; reconciliação e exclusões remotas em provedores reais; políticas de ACL/backup/EDR da instalação; ciclo de restauração e recuperação diante de falha entre filesystem e banco; auditoria completa de tentativas negadas/estados anterior-posterior; ferramentas administrativas avançadas de edição em lote; e regressão integral de todas as integrações e funcionalidades historicamente homologadas. H-01 a H-13 continuam pendentes de execução/aprovação física conforme seus pré-requisitos.

## AGUARDANDO NOVA HOMOLOGAÇÃO DO RESPONSÁVEL

- Instalar o build desta branch e executar H-01/H-02 (temas, ícones, experiência).
- Executar H-03 a H-05 com scanner e PDFs de teste, sem documentos confidenciais.
- Executar H-06 a H-10 com banco restaurável, padrões e usuários fictícios autorizados.
- Executar H-11 com conta de nuvem de teste autorizada; verificar reconexão, exclusões e não reaparecimento.
- Executar H-12/H-13 para permissões e fluxo/pesquisa de metadados.
- Fornecer a infraestrutura aprovada para ACLs, conta de execução e política de backup/recuperação; decisões de retenção/descarte seguem aprovação organizacional.

Sem esses resultados, a branch não deve ser descrita como aprovada comercialmente.
