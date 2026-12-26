# Rastreabilidade — SmartFile 0.9.0-beta.11 Organizacional

**Estado do registro:** beta.11 integrada à `main` no commit
`9eb5678124ff31b4d33305ec040e594ae8bda0ea`; builds e validações automatizadas
Linux/Windows concluídos. Os links dos artefatos temporários estão abaixo para
teste; expiram em 25/01/2027. **Não é aprovação comercial nem homologação física.**
Esta etapa continuou o trabalho iniciado a partir de
`2edbcf2` (25/12/2026); commits e CI estão preservados no histórico da branch.

## Resultados automatizados desta revisão

| Execução | Resultado | Evidência |
|---|---|---|
| Regressões de PDF e entregas: `tests/test_pdf_viewer.py`, `tests/test_document_delivery.py`, `tests/test_request_notifications.py`, `tests/test_delivery_document_picker.py` e `tests/test_delivery_protocol.py` | 40 passed, 1 warning, 0 failed (71,86 s) | Qt offscreen; PyMuPDF/`fitz` emite aviso de API deprecada. |
| Suíte completa (`pytest -q --maxfail=1`) | 855 passed, 1 warning, 0 failed (1403,66 s) | Executada na cópia local em `/tmp` do HEAD com as alterações rastreadas aplicadas e o novo ícone incluído. PyMuPDF/`fitz` emite aviso de API deprecada. |
| Verificações estáticas | `compileall` e `git diff --check` passaram. | `compileall` cobre `app` e `scripts`. |
| Linux CI (`51991176444`, `main`) | Build `.deb` e auditoria ABI passaram em Ubuntu 22.04; instalação e reinstalação passaram em Ubuntu 22.04 e 24.04. | [Workflow Linux](https://github.com/boente66/SmartFile/actions/runs/51991176444) · [Baixar `.deb` e checksum](https://github.com/boente66/SmartFile/actions/runs/51991176444/artifacts/17928683463). Artefato temporário, expira em 25/01/2027. |
| Windows CI (`51991176491`, `main`) | 855 testes passaram; bundle auditado e executado em smoke test; Setup e Portable foram construídos, sem smoke test individual dos pacotes. | [Workflow Windows](https://github.com/boente66/SmartFile/actions/runs/51991176491) · [Baixar Setup, Portable e checksums](https://github.com/boente66/SmartFile/actions/runs/51991176491/artifacts/17928683669). Artefato temporário, expira em 25/01/2027. |
| Baseline Linux | Auditoria passou com máximo `GLIBC_2.35` e `GLIBCXX_3.4.30`. | O limite C++ acompanha o `libstdc++6` atualizado no runner Jammy; testes de instalação confirmaram o pacote em Ubuntu 22.04 e 24.04. |
| Testes de empacotamento após ajuste de baseline | 17 passed. | `tests/test_linux_packaging.py`; valida os valores padrão dos dois scripts de build/auditoria. |

## Refinamentos REF

| ID | Arquivos/componentes | Commit | Teste/evidência | Limitação | Situação |
|---|---|---|---|---|---|
| REF-SE-001 | `app/views/delivery_workspace_view.py`; evidências em `docs/images/solicitacoes/evidencias/` | Consolidação pendente | `tests/test_request_notifications.py`; capturas Qt dos três temas existentes | Capturas são de demonstração com dados fictícios | Já existente e verificado |
| REF-SE-002 | `app/views/delivery_workspace_view.py` | Consolidação pendente | `tests/test_request_notifications.py` | Conferência instalada/física pendente | Já existente e verificado |
| REF-SE-003 | `app/views/delivery_workspace_view.py`; `app/models/request_stage.py` | Consolidação pendente | `tests/test_request_notifications.py` | Validação física pendente | Já existente e verificado |
| REF-SE-004 | `app/views/delivery_workspace_view.py` | Consolidação pendente | `tests/test_request_notifications.py` cobre busca por departamento e protocolo | A pesquisa física com cadastros reais de homologação não foi feita | Já existente e verificado |
| REF-EN-001 | `app/controllers/document_delivery_controller.py`; `app/workers/delivery_send_worker.py` | Consolidação pendente | Inspeção confirmou o sinal original e sua substituição por progresso contextual | Nenhuma janela nova criada | Implementado e testado |
| REF-EN-002 | `app/controllers/document_delivery_controller.py`; `app/views/delivery_workspace_view.py` | Consolidação pendente | Seleção programática de Enviados ao iniciar operação | Captura real de cada etapa pendente | Implementado, aguardando teste físico |
| REF-EN-003 | `app/delivery/delivery_http_client.py`; `app/coordinators/delivery_coordinator.py`; `app/views/delivery_workspace_view.py` | Consolidação pendente | `tests/test_document_delivery.py` verifica bytes reais e que o último 100% observa `DELIVERED` persistido | O protocolo atual não expõe volume agregado no sinal Qt | Implementado e testado |
| REF-EN-004 | `app/workers/delivery_send_worker.py`; `app/services/document_delivery_service.py` | Consolidação pendente | `tests/test_document_delivery.py` cobre transferência integrada | Teste específico de latência/UI da etapa de preparação pendente | Implementado, aguardando teste físico |
| REF-EN-005 | `app/coordinators/delivery_coordinator.py`; `app/services/document_delivery_service.py` | Consolidação pendente | Teste de integração verifica estado entregue antes do sinal de 100%; persistência/auditoria transacionais | Falha elétrica em máquina física permanece pendente | Implementado e testado |
| REF-EN-006 | `app/controllers/document_delivery_controller.py`; `app/views/delivery_workspace_view.py` | Consolidação pendente | Cobertura integrada de sucesso e fila offline | A padronização completa de todos os textos e traduções ainda precisa de revisão | Pendente |
| REF-EN-007 | `app/coordinators/delivery_coordinator.py`; `app/services/document_delivery_service.py` | Consolidação pendente | `tests/test_document_delivery.py` cobre fila offline, repetição e entrega entre duas instalações | Reconciliação após desligamento abrupto real não foi testada | Implementado e testado |
| REF-AC-001 | `app/controllers/document_delivery_controller.py`; `app/services/document_delivery_service.py`; `app/views/delivery_workspace_view.py` | Consolidação pendente | `tests/test_document_delivery.py` cobre acesso, entrega e recebimento formal | Teste físico de papéis e documentos indisponíveis pendente | Implementado, aguardando teste físico |
| REF-AC-002 | `app/views/delivery_workspace_view.py`; `app/services/document_delivery_service.py` | Consolidação pendente | A ação só aparece para recibo `VERIFIED`; `open_receipt` exige saída confirmada e recibo verificado | Conferência visual nos três temas pendente | Implementado e testado |
| REF-AC-003 | Componentes do fluxo de entrega | Consolidação pendente | Cobertura parcial em `tests/test_document_delivery.py` | Matriz integral de todas as transições ainda não automatizada | Pendente |
| REF-AC-004 | `app/services/document_delivery_service.py` | Consolidação pendente | `tests/test_document_delivery.py` cobre participação, estados e autorização de serviço | Auditoria de segurança independente pendente | Implementado e testado |
| REF-PDF-001 | `app/views/pdf_viewer_view.py`; `docs/images/assinaturas/visualizador-pdf.png` | Consolidação pendente | `tests/test_pdf_viewer.py` | Nova comparação visual e capturas de três temas não realizadas | Implementado, aguardando teste físico |
| REF-PDF-002 | `app/views/pdf_viewer_view.py`; `assets/icons/` | Consolidação pendente | `tests/test_pdf_viewer.py` verifica ícones, tooltip e nome acessível | Revisão de contraste e teclado em máquina física pendente | Implementado e testado |
| REF-PDF-003 | `app/views/pdf_viewer_view.py` | Consolidação pendente | `tests/test_pdf_viewer.py` cobre dimensionamento do toolbar | Leitura em escalas de exibição físicas pendente | Implementado e testado |
| REF-PDF-004 | `app/views/widgets/pdf_thumbnail_panel.py` | Consolidação pendente | `tests/test_pdf_viewer.py` | Comparação de miniaturas em diferentes escalas pendente | Já existente e verificado |
| REF-PDF-005 | `app/views/widgets/preview_widget.py`; `app/controllers/pdf_viewer_controller.py` | Consolidação pendente | `tests/test_pdf_viewer.py` | Redimensionamento em equipamentos físicos pendente | Já existente e verificado |
| REF-PDF-006 | `app/views/widgets/pdf_info_panel.py` | Consolidação pendente | `tests/test_pdf_viewer.py` e testes de validação de documento | Caminhos longos nos três temas precisam de conferência visual | Já existente e verificado |
| REF-PDF-007 | `app/services/pdf_signature_service.py`; `app/workers/pdf_signature_validation_worker.py` | Consolidação pendente | `tests/test_pdf_signature.py`; `tests/test_handwritten_signature.py` | Certificados e assinaturas de homologação física não foram usados | Já existente e verificado |
| REF-PDF-008 | `app/views/pdf_viewer_view.py`; `app/services/document_delivery_service.py` | Consolidação pendente | `tests/test_pdf_viewer.py`; `tests/test_document_delivery.py` | Comprovante com certificado real permanece pendente | Implementado e testado |
| REF-PDF-009 | `app/views/pdf_viewer_view.py` | Consolidação pendente | `tests/test_pdf_viewer.py` | Capturas atualizadas pendentes | Já existente e verificado |
| REF-UI-001 | `app/ui/theme_manager.py`; `app/ui/icon_provider.py`; `assets/i18n/` | Consolidação pendente | Temas e ícones existentes; traduções do texto novo incluídas | Auditoria visual dos três temas ainda pendente | Pendente |
| REF-UI-002 | `app/views/pdf_viewer_view.py`; `app/views/delivery_workspace_view.py` | Consolidação pendente | `tests/test_pdf_viewer.py` valida toolbar em 1160 e 1700 px | DPI, teclado e todos os estados em hardware não testados | Implementado, aguardando teste físico |
| REF-UI-003 | Controllers e services organizacionais existentes | Consolidação pendente | `tests/test_document_delivery.py`; `tests/test_pdf_viewer.py` | Regressão integral necessária antes de consolidar | Implementado e testado |

## Distribuição DIST

| ID | Arquivos/componentes | Commit | Teste/evidência | Limitação | Situação |
|---|---|---|---|---|---|
| DIST-001 | `.github/workflows/build-windows.yml`; `packaging/windows/` | Build Beta 11 via CI | Workflow `51984667750`: 855 testes passaram, bundle/instalador/portátil gerados e enviados | Teste físico em equipamento do responsável pendente | Build automatizado concluído; homologação física pendente |
| DIST-002 | Nenhum workflow macOS identificado | — | Nenhum build | Runner, assinatura e notarização não disponíveis nesta sessão | Bloqueado |
| DIST-003 | `.github/workflows/build-linux-deb.yml`; `scripts/build_linux_deb.sh` | Build Beta 11 via CI | Workflow `51986112474`: 855 testes passaram; `.deb` instalado, iniciado, reinstalado e removido com dados preservados em Ubuntu 22.04/24.04 | Mint e hardware do responsável ainda precisam de teste físico | Build automatizado concluído; homologação física pendente |
| DIST-004 | `.github/workflows/build-linux-deb.yml` | Sem build Ubuntu 26.10 | Nenhum build específico | Runner e bibliotecas-alvo não verificados | Pendente |
| DIST-005 | `.github/workflows/build-linux-deb.yml` | Sem build Debian Stable | Nenhum build específico | Release estável e dependências-alvo precisam ser fixadas e verificadas | Pendente |
| DIST-006 | `.github/workflows/`; `packaging/`; `scripts/build_linux_deb.sh` | Builds Beta 11 no CI | Artefatos temporários Linux (271 MB) e Windows (317 MB) com checksum registrados acima | Downloads do GitHub Actions expiram; não há release pública | Builds concluídos para teste |
| DIST-007 | `README.md`; `docs/LICENCA_E_DISTRIBUICAO.md` | Builds beta.11 na `main`, commit `9eb5678124ff31b4d33305ec040e594ae8bda0ea` | Links para artefatos Windows e Linux, com checksums incluídos nos ZIPs | Exigem conta com acesso ao repositório, expiram em 25/01/2027 e não substituem homologação física | Links disponíveis para avaliação; homologação física pendente |
| DIST-008 | `README.md`; `LICENSE`; `docs/LICENCA_E_DISTRIBUICAO.md`; notas beta.11 | Integrada à `main`; distribuição ainda experimental | Aviso experimental e escopo Beta 11 registrados | Não há release/tag pública permanente; aprovação comercial e revisão de segurança pendentes | Implementado e integrado |

## Segurança SEG

| ID | Arquivos/componentes | Commit | Teste/evidência | Limitação | Situação |
|---|---|---|---|---|---|
| SEG-001 | `LICENSE`; workflows e empacotamento existentes | Consolidação pendente | Revisão pontual de fluxo, dependências, autorização de entrega e repetição | Scanners de dependências, auditoria dos bundles, permissões instaladas e teste de atualização/desinstalação não foram executados | Pendente |

## Pendências antes de uma distribuição permanente

- Revisão de segurança da distribuição e verificação de dependências.
- Instalação e homologação física nos sistemas que serão anunciados.
- Capturas Qt atualizadas do visualizador e dos estados de envio nos três temas.
- Os artefatos de CI acima exigem login no GitHub e expiram; ainda não há assets
  permanentes de uma release beta.11.

O merge beta.11 para `main` já ocorreu no commit identificado acima; a
restrição de merge anterior não se aplica mais. Uma release pública permanente
continua bloqueada até que falhas impeditivas sejam resolvidas e os critérios
técnicos de consolidação sejam concluídos.
