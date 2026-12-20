# Relatório técnico — issue #12

**Branch:** `feat/smartfile-studio`  
**Escopo:** investigação e correções automatizáveis dos impedimentos da homologação comercial. Este relatório não concede aprovação comercial: scanners, instalações, armazenamento remoto e política operacional exigem nova homologação pelo responsável.

## Evidências e correções

| ID | Evidência observada no código/testes | Correção aplicada | Cobertura automatizada |
|---|---|---|---|
| AUTH-01 | O papel EDITOR possuía `document.update` e `folder.*`; várias ações de UI/serviço usavam `document.update` como substituto de exclusão, permitindo alteração administrativa indevida. | EDITOR agora importa e favorita, sem editar/mover/renomear/excluir nem administrar pastas. Ações usam permissões específicas; serviços revalidam associação ativa, sessão e papel vigente. | `test_auth.py`, `test_document_service.py`, `test_document_view_responsive.py`. |
| DEL-01 | O snapshot classificatório imutável impedia a exclusão definitiva do documento e o diálogo orientava que a ação estava bloqueada. | Schema v37 registra a purga do conteúdo em `purged_at`: o arquivo gerenciado e a quota local são removidos, o snapshot imutável permanece vinculado a um tombstone oculto da lixeira e restauração é recusada. Itens não classificados continuam removidos normalmente. | `test_document_service.py` verifica conteúdo, quota/registro, snapshot preservado, lixeira e recusa de restauração. |
| DEL-02 | Excluir árvore de pastas podia remover destino dependente e deixar documentos sem pasta de forma pouco clara. | Bloqueia destinos referenciados por classificações/padrões ativos ou rascunhos; confirma impacto, preserva comportamento anterior de mover documentos não classificados à raiz e audita documentos movidos. | `test_organizations.py`. |
| UX-01 | Ensaio de destino válido podia apresentar `ID: None`; estados eram expostos em inglês; publicação não pedia confirmação e criação de subpasta exigia sair do Studio. | Mostra contagem de destinos, estados localizados, confirmação e criação integrada de subpastas com autorização/auditoria. | `test_document_pattern_ui.py`, `test_studio_view.py`. |
| UX-02 | O botão “Adicionar ao SmartFile” não usava ícone da identidade visual; o fluxo não oferecia inclusão amigável guiada. | Aplica ícone existente e formulário a partir de `presentation`, com campos fixos/ocultos validados pelo motor canônico, preview do código e título amigável. | `test_document_pattern_ui.py`. |
| DATA-01 | Metadados classificados eram persistidos, mas a busca inteligente não consultava código original nem metadados. | Schema v36 guarda chaves pesquisáveis no snapshot; busca combina código original e valores dessas chaves, restrita à organização. Campos ocultos não são indexados por padrão. | `test_document_pattern_ui.py` cobre código, campo pesquisável e exclusão de campo privado. |
| UI-01 | O painel de detalhes mostrava dados técnicos de armazenamento a perfis operacionais e não apresentava metadados amigáveis do snapshot. | Mostra campos configurados e oculta caminho/hash/IDs remotos de quem não tem permissão de atualização. | UI coberta pelos fluxos de padrão e permissões existentes; instalar e revisar visualmente continua pendente. |

## Limites de afirmação

- As hipóteses acima foram reproduzidas em código ou em banco temporário; não são afirmações de perda real de dados em produção.
- Não há evidência nesta execução de exclusão externa maliciosa, alteração de arquivo pelo sistema operacional, conflito real de OneDrive, falha de scanner ou recuperação após queda de energia. Esses vetores permanecem riscos a validar, não falhas confirmadas.
- O hash e o armazenamento gerenciado detectam/organizam integridade dentro dos fluxos do aplicativo; proteção contra processo/usuário com acesso direto ao diretório depende de ACL NTFS/POSIX, conta de execução, backup e política de infraestrutura.
- Operações remotas não foram executadas contra contas reais. As mudanças locais mantêm o comportamento de sincronização existente; conflitos de exclusão/reaparecimento precisam de teste em conta autorizada.

## Decisões técnicas

- A apresentação é uma extensão opcional do JSON já publicado; não substitui o contrato de tipos do motor nem modifica padrões antigos. `presentation.fields` controla rótulos, visibilidade, preenchimento, ajuda e pesquisa; título usa template validado.
- `document_classifications` continua imutável. Schema v36 acrescenta `searchable_fields_json` com default vazio para snapshots existentes; a inclusão nova grava a seleção. Schema v37 acrescenta `documents.purged_at`, sem modificar snapshots existentes.
- A autorização de serviço é a fonte de segurança. Controles de interface refletem as mesmas permissões para reduzir ações confusas, mas não substituem a validação na camada de serviços.
- Exclusão lógica, descarte local e restauração continuam reservados a `document.delete`. A purga local não apaga objetos já enviados ao provedor de nuvem; exclusão remota segue o fluxo próprio do provedor e requer validação no H-11.

## Validação desta entrega

Na alteração de exclusão, os testes focados de serviço documental, compatibilidade de migrações e persistência são executados com schema v37. Antes desta alteração, `QT_QPA_PLATFORM=offscreen .venv/bin/pytest -q` executou a suíte completa: 833 passaram e 11 falharam na primeira passagem; após corrigir fixtures e expectativas do schema v36, 11 casos afetados passaram em repetição focada e uma suíte focada de Studio, autorização, documentos, pastas e migrações passou: 70 testes. **A suíte completa não foi repetida após aqueles ajustes nem após a alteração v37.** A migração precisa ser exercitada em banco recém-criado e legado. Capturas Qt dos temas fazem parte das evidências de interface, mas não substituem H-01/H-02 na máquina de homologação.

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
