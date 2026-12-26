# Roteiro de homologação física do SmartFile

**Beta 11 organizacional:** a versão é experimental; todos os itens específicos
de entrega e visualizador abaixo permanecem pendentes até serem executados pelo
responsável em instalação identificada. Consulte a matriz de
[rastreabilidade beta.11](../RASTREABILIDADE_BETA_11.md).

Este roteiro começa somente depois dos testes automatizados. Registre os resultados diretamente em cada item. Não marque como aprovado sem executar o procedimento no equipamento ou ambiente indicado.

**Estados:** aprovado, reprovado, bloqueado ou pendente de homologação física. Todos os itens abaixo começam pendentes.

## H-01 — Conferência visual e temas

- **Objetivo:** aprovar a aparência das interfaces e a legibilidade nos temas disponíveis.
- **Pré-requisitos:** versão desta branch instalada; usuário de teste; SmartFile Studio aberto.
- **Passo a passo:** 1. Abra Configurações → Aparência. 2. Selecione Claro, Escuro e SmartFile, um por vez. 3. Em cada tema, abra Documentos, Captura/PDF e SmartFile Studio. 4. Confira seleção, foco, controles desabilitados, contraste, divisórias e realce JSON. 5. Feche e reabra o aplicativo para conferir a preferência persistida.
- **Resultado esperado:** todas as áreas permanecem legíveis e os estados visuais acompanham o tema selecionado; a preferência continua após reiniciar.
- **Resultado observado:** foi reportada divergência visual no Studio antes desta sessão de homologação física. O layout foi alinhado às referências e recapturado nos três temas em Qt offscreen; a conferência da instalação e a aprovação visual do responsável ainda não ocorreram.
- **Evidência necessária:** capturas de tela e versão/build utilizado.
- **Responsável:** responsável pelo SmartFile.
- **Situação:** pendente de homologação física.

## H-02 — Ícones e identidade visual

- **Objetivo:** verificar os ícones do IconProvider e aprovar a identidade visual.
- **Pré-requisitos:** concluir H-01; instalação Windows ou Linux que será homologada.
- **Passo a passo:** 1. Inspecione a barra lateral, botões, árvore de pastas, ações de captura e Studio. 2. Repita nos três temas. 3. Verifique ícones ativos, selecionados e desabilitados. 4. Registre qualquer ícone vazio ou ilegível.
- **Resultado esperado:** ícones aparecem em todos os estados e mantêm contraste adequado após troca de tema.
- **Resultado observado:** ______________________________________________
- **Evidência necessária:** capturas de cada tema e sistema operacional.
- **Responsável:** responsável pelo SmartFile.
- **Situação:** pendente de homologação física.

## H-03 — Scanner: conexão e digitalização real

- **Objetivo:** validar a comunicação com o equipamento físico.
- **Pré-requisitos:** scanner ou multifuncional conectado e driver instalado; original de teste sem dados sensíveis.
- **Passo a passo:** 1. Abra Captura/PDF. 2. Selecione o dispositivo correto. 3. Abra Avançados e escolha perfil, cor, resolução, fonte e tamanho. 4. Digitalize uma página. 5. Repita em cor e escala de cinza, quando suportados.
- **Resultado esperado:** dispositivo detectado; digitalização termina sem erro e respeita as opções selecionadas.
- **Resultado observado:** ______________________________________________
- **Evidência necessária:** modelo do equipamento, opções escolhidas, captura da tela e arquivo de teste sem conteúdo confidencial.
- **Responsável:** responsável pelo SmartFile.
- **Situação:** pendente de homologação física.

## H-04 — Captura automática e bordas

- **Objetivo:** conferir identificação de bordas, recorte e captura automática.
- **Pré-requisitos:** H-03 aprovado; folhas de teste com margens claras e escuras.
- **Passo a passo:** 1. Capture uma folha com margem bem definida. 2. Confira o contorno detectado. 3. Redefina as bordas e compare. 4. Teste rotação e recorte manual. 5. Ative captura automática e digitalize uma sequência curta.
- **Resultado esperado:** bordas e recorte correspondem ao papel; redefinição restaura os limites; captura automática cria uma página por folha.
- **Resultado observado:** ______________________________________________
- **Evidência necessária:** imagens antes/depois e PDF final de teste.
- **Responsável:** responsável pelo SmartFile.
- **Situação:** pendente de homologação física.

## H-05 — Revisão e saída PDF

- **Objetivo:** verificar miniaturas, navegação e salvamento do PDF gerado.
- **Pré-requisitos:** PDF de teste de H-03/H-04.
- **Passo a passo:** 1. Navegue entre páginas e ajuste zoom. 2. Reordene, gire e remova uma página de teste. 3. Use Salvar como em uma pasta temporária. 4. Abra o arquivo salvo em um leitor PDF independente e confira tamanho, orientação e legibilidade.
- **Resultado esperado:** a prévia corresponde às páginas selecionadas e o PDF abre corretamente com o conteúdo esperado.
- **Resultado observado:** ______________________________________________
- **Evidência necessária:** PDF de teste, número de páginas e leitor utilizado.
- **Responsável:** responsável pelo SmartFile.
- **Situação:** pendente de homologação física.

## H-06 — Rascunhos documentais existentes

- **Objetivo:** confirmar que rascunhos e padrões publicados continuam acessíveis.
- **Pré-requisitos:** cópia de homologação com dados preservados e usuário administrador da organização.
- **Passo a passo:** 1. Abra SmartFile Studio. 2. Selecione cada organização autorizada. 3. Confira rascunhos e histórico publicados. 4. Abra um rascunho existente sem salvar alterações. 5. Compare campos e índices com a versão anterior aprovada.
- **Resultado esperado:** rascunhos, versões e registros de auditoria existentes permanecem disponíveis e inalterados.
- **Resultado observado:** ______________________________________________
- **Evidência necessária:** identificadores dos padrões/versões e capturas sem dados pessoais.
- **Responsável:** responsável pelo SmartFile.
- **Situação:** pendente de homologação física.

## H-07 — Ensaio RH e classificação

- **Objetivo:** confirmar interpretação, índices herdados/próprios e destino com dados reais autorizados.
- **Pré-requisitos:** H-06 concluído; código de teste autorizado; pasta de destino de homologação.
- **Passo a passo:** 1. Abra o padrão RH publicado. 2. Informe um código documental completo autorizado. 3. Execute o ensaio. 4. Compare tipagem, metadados, classificação, origem de cada índice e pasta de destino. 5. Teste também um código inválido e uma data cronologicamente inválida.
- **Resultado esperado:** metadados e tipos correspondem ao documento; validações inválidas são recusadas; cada índice mostra origem correta e destino é o esperado.
- **Resultado observado:** ______________________________________________
- **Evidência necessária:** código mascarado, resultado do ensaio e identificador de versão do padrão.
- **Responsável:** responsável pelo SmartFile.
- **Situação:** pendente de homologação física.

## H-08 — Publicação controlada e versionamento

- **Objetivo:** validar publicação de uma alteração aprovada sem afetar versões anteriores.
- **Pré-requisitos:** organização de homologação, cópia de segurança e janela de mudança autorizada.
- **Passo a passo:** 1. Duplique ou crie um rascunho de teste. 2. Valide campos, relações, índices e destino. 3. Publique com aprovação do responsável. 4. Confira número e hash da versão no histórico. 5. Interprete um código de teste usando a versão ativa.
- **Resultado esperado:** nova versão é criada e auditada; versões anteriores permanecem consultáveis; só a versão publicada é usada na classificação ativa.
- **Resultado observado:** ______________________________________________
- **Evidência necessária:** hash/versão, evento de auditoria e resultado do ensaio.
- **Responsável:** responsável pelo SmartFile.
- **Situação:** pendente de homologação física.

## H-09 — Inclusão de documento no GED

- **Objetivo:** conferir classificação automática e metadados antes da gravação definitiva.
- **Pré-requisitos:** padrão publicado de homologação; documento de teste autorizado; pasta temporária no GED.
- **Passo a passo:** 1. Use Adicionar ao GED a partir da captura ou fluxo manual. 2. Informe o código completo. 3. Confira padrão selecionado automaticamente, metadados e destino. 4. Confirme a inclusão somente após revisar os dados. 5. Abra o documento no GED e compare conteúdo, índices e auditoria.
- **Resultado esperado:** classificação é resolvida sem seleção manual de padrão; os dados conferidos são armazenados no destino correto e o evento fica auditado.
- **Resultado observado:** ______________________________________________
- **Evidência necessária:** ID do documento de teste, destino, metadados e referência de auditoria.
- **Responsável:** responsável pelo SmartFile.
- **Situação:** pendente de homologação física.

## H-10 — Permissões e isolamento organizacional

- **Objetivo:** validar acesso administrativo, isolamento e retenção de dados entre organizações.
- **Pré-requisitos:** dois usuários e duas organizações de homologação com papéis distintos.
- **Passo a passo:** 1. Acesse Studio com administrador e confirme somente as organizações autorizadas. 2. Tente abrir a administração com usuário sem permissão. 3. Faça ensaio/publicação na organização A. 4. Confirme que rascunhos, índices e documentos da organização B não foram alterados.
- **Resultado esperado:** acesso negado a usuário sem permissão e dados permanecem isolados por organização.
- **Resultado observado:** ______________________________________________
- **Evidência necessária:** papéis de teste, IDs das organizações e logs de auditoria sem credenciais.
- **Responsável:** responsável pelo SmartFile.
- **Situação:** pendente de homologação física.

## H-11 — Integração com nuvem

- **Objetivo:** verificar sincronização nos provedores realmente vinculados à instalação.
- **Pré-requisitos:** provedor configurado pelo fluxo de autorização do aplicativo; documento de teste não confidencial.
- **Passo a passo:** 1. Autorize a conta pela tela oficial do provedor. 2. Sincronize o documento de teste. 3. Confira pasta, nome e conteúdo no SmartFile e no provedor. 4. Verifique o histórico de sincronização. 5. Revogue a autorização de teste quando apropriado.
- **Resultado esperado:** documento sincroniza no destino configurado sem duplicação ou alteração de conteúdo e o resultado é auditável.
- **Resultado observado:** ______________________________________________
- **Evidência necessária:** provedor, ID do job e capturas sem tokens, segredos ou dados pessoais.
- **Responsável:** responsável pelo SmartFile.
- **Situação:** pendente de homologação física.

## H-12 — Papéis e ações destrutivas

- **Objetivo:** confirmar as permissões EDITOR/VIEWER e os bloqueios de integridade em instalação real.
- **Pré-requisitos:** banco de homologação restaurável, OWNER/ADMIN, EDITOR e VIEWER de teste.
- **Passo a passo:** como EDITOR, tente importar e favoritar; em seguida tente editar metadados, renomear, mover, excluir/restaurar documentos e criar/excluir pastas. Repita ações proibidas pela interface e por chamadas de serviço controladas no ambiente de homologação. Tente excluir destino usado por padrão publicado e excluir permanentemente documento classificado. Repita com VIEWER e após revogar papel/sessão.
- **Resultado esperado:** apenas importação e favorito permitidos ao EDITOR; destinos dependentes não podem ser removidos; exclusão definitiva remove conteúdo local classificado, mantém o snapshot de rastreabilidade e retira o tombstone da lixeira; sessão revogada não mantém acesso.
- **Resultado observado:** cenários automatizados cobrem autorização, tombstone classificado, reimportação após lixeira e atualização da tabela Qt após fechar o menu; instalação física ainda não avaliada.
- **Evidência necessária:** papéis, IDs fictícios e logs/capturas sem conteúdo documental real.
- **Responsável:** responsável pelo SmartFile.
- **Situação:** pendente de homologação física.

## H-13 — Inclusão convencional, nomeação e pesquisa de metadados

- **Objetivo:** validar somente as duas modalidades aprovadas (convencional e por código), o nome gerado, a apresentação e a busca de classificação.
- **Pré-requisitos:** padrão de homologação com apresentação aprovada e documento fictício.
- **Passo a passo:** inclua um arquivo convencionalmente e outro pelo código completo; compare código original, destino, título, extensão e metadados. No ensaio por código, confira o nome previsto e o progresso da inclusão. Pesquise por código original e por campo marcado como pesquisável; confirme que campo oculto/não pesquisável não aparece na busca nem no painel. Repita a inclusão por código em cada localização disponível.
- **Resultado esperado:** somente os dois fluxos existem; nome e extensão correspondem à regra publicada e o snapshot mantém código original, valores tipados, localização e máscaras usadas. A pesquisa respeita a configuração e o escopo organizacional.
- **Resultado observado:** motor e persistência automatizados cobrem regra tipada, cinco localizações e nome gerado com extensão; instalação física ainda não avaliada.
- **Evidência necessária:** padrão/versão fictícios e IDs de documentos de teste.
- **Responsável:** responsável pelo SmartFile.
- **Situação:** pendente de homologação física.

## Registro da sessão

- **Data/hora:** ______________________________________________
- **Build/commit:** ______________________________________________
- **Sistema operacional:** ______________________________________________
- **Responsável e revisor:** ______________________________________________
- **Resumo, pendências e links das evidências:** ______________________________________________

## H-14 — Entregas LAN e confirmação de recebimento na Beta 11

- **Objetivo:** validar em duas máquinas físicas a preparação, transferência,
  integridade, fila, repetição e confirmação formal.
- **Pré-requisitos:** instaladores beta.11 publicados e identificados; dois
  usuários fictícios da mesma organização; arquivos sem dados empresariais reais.
- **Procedimento:** criar solicitação; atender; preparar; selecionar documentos;
  enviar; observar progresso e aba Enviados; desligar/reconectar o destinatário;
  repetir a tentativa; abrir e conferir documentos; confirmar recebimento; abrir
  o comprovante no responsável. Verificar que falha e estado parcial não viram
  sucesso, que a repetição conserva protocolo e que somente o solicitante pode
  confirmar.
- **Resultado esperado:** estados e ações correspondem à transferência técnica
  e ao recebimento formal; os hashes conferem e eventos ficam auditados.
- **Sistema/build/resultado observado:** ____________________________________
- **Evidência necessária:** capturas, protocolo fictício, hashes e log sem dados
  pessoais ou documentos confidenciais.
- **Situação:** pendente de homologação física.

## H-15 — Visualizador PDF refinado da Beta 11

- **Objetivo:** conferir ícones, miniaturas, metadados, assinaturas e validação
  nos temas Claro, Escuro e SmartFile.
- **Procedimento:** abrir PDFs fictícios com e sem assinatura; testar teclado,
  zoom, navegação, rotação, busca, assinatura digital, manuscrita e validação;
  verificar resultados reais e as abas Informações/Assinaturas.
- **Resultado observado e sistema/build:** _________________________________
- **Evidência necessária:** capturas reais por tema, teste e sistema operacional.
- **Situação:** pendente de homologação física.
