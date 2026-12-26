# Relatório — Solicitações e Entregas

**Issue:** [#14 — Reestruturação visual do painel Solicitações e Entregas](https://github.com/boente66/SmartFile/issues/14)  
**Rastreabilidade:** [issue #12](https://github.com/boente66/SmartFile/issues/12), que permanece aberta.  
**Branch:** `feat/smartfile-studio`

## Arquitetura investigada

O painel é implementado por `DeliveryWorkspaceView`, ligado ao
`DocumentDeliveryController`. Os fluxos de criação e transição continuam em
`DocumentRequestService`; envio, transporte, confirmação e comprovantes
continuam nos serviços de entrega existentes. A identidade de quem cria a
solicitação vem de `context.current_user.id` no serviço, nunca de um campo de
nome editável.

O controlador resolve nomes e departamentos apenas para membros da organização
ativa, usando `organization_members` e `department_members`. Remetente e
destinatário vêm de campos distintos da entrega, e responsável e solicitante
continuam separados no modelo da solicitação. Nenhuma tabela, coluna ou estado
de negócio novo foi criado para a apresentação.

## Interface implementada

- Entrada, Atendimento, Preparação, Entrega e Finalizadas mantêm contadores e
  filtragem por etapa. A busca consulta nome, departamento, documento e
  protocolo dentro das solicitações já disponibilizadas ao contexto ativo.
- Linhas de solicitação apresentam iniciais, departamento, solicitante,
  documento, data curta e situação localizada. A seleção abre detalhes
  históricos em modo somente leitura e ações autorizadas.
- A criação abre uma página própria. O formulário não aparece ao mesmo tempo
  que os controles de atendimento de um pedido existente.
- O detalhe oferece **Iniciar atendimento** para solicitações abertas e mantém
  o seletor de transições já validadas pelo serviço para as demais ações.
- Entregas mostram remetente, departamento, conteúdo documental, destinatário,
  data, protocolo e situação. A apresentação distingue um arquivo de um
  conjunto de arquivos e mantém o protocolo como identificador próprio.
- Atalhos, LAN, atualização, alertas e cesta de entrega permanecem disponíveis.
- Cores usam tokens do `ThemeManager`; ícones passam pelo `IconProvider` e os
  textos utilizam a infraestrutura de tradução existente.

## Comparação com a referência

A implementação mantém a hierarquia aprovada: cabeçalho e etapas no topo,
atalhos abaixo, caixa de entrada à esquerda, pesquisa acima das solicitações e
detalhes à direita em divisor redimensionável. O formulário de nova solicitação
ocupa uma página separada. As iniciais são usadas como avatar institucional,
sem depender de fotografia de perfil.

As capturas foram feitas em 1500 × 900 para tornar os rótulos legíveis em PDF;
a imagem de referência mede 1260 × 768. O divisor é redimensionável e os
componentes Qt ocupam o espaço disponível, então a proporção de colunas muda com
a janela. A ação **Iniciar atendimento** aparece como botão explícito no detalhe
de pedidos abertos; o seletor de transições permanece para ações posteriores.
Quando o vínculo de departamento não existe, ele fica ausente, sem criar um
departamento de demonstração para um usuário real.

## Evidências e documentação

As 27 capturas em `docs/images/solicitacoes/evidencias/` foram gravadas por
`scripts/capture_delivery_workspace_evidence.py` a partir dos widgets Qt
`DeliveryWorkspaceView`, após aplicar os temas de produção. Foram usados banco
temporário e registros de demonstração. Há nove cenários nos temas Claro,
Escuro e SmartFile: entrada, seleção, criação, atendimento, preparação, envios,
recebidos, histórico e cesta.

O [Manual do Usuário](../Manual_Usuario.md) substitui as imagens anteriores do
módulo e descreve pesquisa, criação, atendimento, entrega, estados e protocolos.
O PDF correspondente foi regenerado em `docs/Manual_Usuario.pdf`.

## Validação

`QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest
tests/test_request_notifications.py tests/test_theme_manager.py -q` concluiu com
**14 aprovados**. A suíte completa, executada em cópia temporária local fora do
OneDrive, concluiu com **855 aprovados, zero falhas e um aviso** em 21 min 17 s.
O aviso é a depreciação da API `fitz` usada pelo PyMuPDF; não impediu a execução.
`git diff --check`, validação dos catálogos JSON e compilação dos módulos
alterados também passaram.

## Homologação

Capturas e testes automatizados não equivalem a homologação física. O status
permanece **AGUARDANDO HOMOLOGAÇÃO VISUAL E OPERACIONAL DO RESPONSÁVEL PELO
SMARTFILE**. Não houve merge na `main`, e a issue #12 não foi encerrada. O
commit e o resultado do push serão associados a esta issue após a publicação.
