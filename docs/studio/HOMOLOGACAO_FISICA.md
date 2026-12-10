# Homologação física — SmartFile Studio

Estado inicial: **pendente de execução local**. Usar cópia de desenvolvimento e banco de teste; jamais o acervo de RH real. Não considerar esta lista como evidência de teste concluído.

## Preparação

1. Conferir `git status` e salvar alterações locais com segurança antes de trocar de branch.
2. Executar `git fetch origin` e `git switch --track origin/feat/smartfile-studio` (se já existir localmente: `git switch feat/smartfile-studio`, depois `git pull --ff-only`).
3. Ativar o ambiente virtual habitual e instalar as dependências conforme o README do projeto. Confirmar Python e PyQt6.
4. Registrar sistema operacional, versão do Python, SHA (`git rev-parse HEAD`) e data.

## Testes do núcleo disponível

- `python -m pytest -q tests/test_document_pattern_engine.py tests/test_studio_service.py tests/test_studio_view.py tests/test_settings_center.py`
- `python -m compileall -q app/services/document_pattern_engine.py`
- `python -m pytest -q` (na configuração de testes existente; em ambiente sem display utilizar QT_QPA_PLATFORM=offscreen conforme necessidade).
- Conferir os exemplos: SP 65_RH_2_001058_01112026_01122026 -> sp-rh-2; MG 70_RH_3_001058_01112026_01122026 -> mg-rh-3. Matrícula mantém 001058.
- Rejeitar datas inválidas, intervalo invertido, tipo inexistente, código incompleto, separador dentro do texto, chave duplicada, ciclo, ausência de destino.

## Cenários físicos do editor e da integração

ST-F01 a ST-F05 e ST-F11 (troca de sessão) estão disponíveis para tentativa na entrega de rascunhos; publicação e GED operacional (ST-F06 a ST-F10) ainda dependem de implementação. ST-F12 exige build e instalação locais. A migração 31 deve ser testada em cópia do banco beta.11; confirme PRAGMA user_version e a persistência de rascunhos após reinício. Verifique também restauração de backup contendo rascunhos e recuperação após falha de gravação.

| ID | Cenário | Resultado esperado | Status |
|---|---|---|---|
| ST-F01 | Abrir Studio pela Central com administrador autorizado | Janela abre na organização ativa | Pendente |
| ST-F02 | Entrar como operador sem privilégio; tentar acesso direto | UI e serviço negam | Pendente |
| ST-F03 | Editar JSON, alterar tema e idioma, redimensionar janela | Editor legível, sem perda de rascunho; registrar traduções pendentes | Pendente |
| ST-F04 | Salvar, fechar e reiniciar | Rascunho persistido, GED inalterado | Pendente |
| ST-F05 | Ensaiar SP e MG e comparar banco/acervo antes e depois | Destinos corretos; sem efeitos reais | Pendente |
| ST-F06 | Publicar versão válida; tentar publicar conflito | Só versão válida é ativada atomicamente | Pendente |
| ST-F07 | Captura e PDF / inclusão manual no GED | Código resolve destino; confirmação e integridade | Pendente |
| ST-F08 | Usuário de SP tenta classificar em MG sem autorização | Sem acesso, sem vazamento de destino protegido | Pendente |
| ST-F09 | Alterar índice, mover pasta, publicar nova versão | Histórico anterior preservado | Pendente |
| ST-F10 | Backup e restauração de banco de teste com padrões | Configurações e histórico íntegros | Pendente |
| ST-F11 | Reiniciar, trocar organização e revogar privilégio | Sessão do Studio invalidada/revalidada | Pendente |
| ST-F12 | Windows/Linux, escala de tela e instalador | Interface e pacote funcionais | Pendente |

## Correções locais

Para cada falha, registrar ID do cenário, SHA, ambiente, passos, esperado, observado, traceback sanitizado e evidência sem dados pessoais. Reproduzir em teste automatizado quando possível; corrigir somente a causa na mesma branch em commit separado (fix(studio): ...). Reexecutar teste específico, suíte existente e cenário físico. Não contornar autorização, validação, auditoria ou integridade para fazer um teste passar. Marcar aprovado somente com evidência. Não fazer merge na main antes da homologação.
