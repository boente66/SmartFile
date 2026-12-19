# SmartFile — Guia de TI e administradores da empresa

**Atualizado em:** 17/12/2026  
**Público:** TI, proprietário (`OWNER`) e administradores (`ADMIN`) da organização

Este guia cobre implantação e administração empresarial. Para tarefas cotidianas
de importação, pesquisa, captura, assinatura e recebimento, consulte o
[Manual do Usuário](Manual_Usuario.md). Para criar e publicar definições de
classificação, consulte o [Manual para desenvolvedores — Tipos documentais](Manual_Desenvolvedor_Tipos_Documentais.md).

## 1. Papéis e limites de acesso

- **Usuário final:** trabalha com documentos e recursos que o perfil e o papel
  permitem. Não precisa configurar destinos de transporte nem publicar padrões.
- **OWNER/ADMIN:** gerencia membros, recursos empresariais, solicitações,
  auditoria e destino NAS, conforme permissões da organização.
- **Administrador do sistema/TI:** instala e atualiza o aplicativo, mantém
  dependências, backup, armazenamento físico e integrações no computador ou
  servidor. Ser ADMIN de uma organização não concede acesso à configuração
  OAuth global da instalação.
- **Desenvolvedor documental:** modela, valida, ensaia e publica tipos
  documentais no Studio. A permissão para publicar é verificada pelo serviço.

## 2. Preparar uma organização empresarial

1. Crie a organização e atribua o perfil **Empresarial**. Escolha o template
   empresarial ou **Começar vazio** conforme a estrutura aprovada pela empresa.
2. Confirme a existência de pelo menos um `OWNER` e associe cada membro ao papel
   necessário. Use VIEWER para consulta, EDITOR para operações de documentos e
   ADMIN somente para administração organizacional.
3. Crie as pastas lógicas e confirme os responsáveis. O template só cria a
   estrutura inicial; mudar o perfil não remove documentos ou pastas.
4. Habilite os recursos empresariais estritamente necessários. Auditoria e
   controle de acesso podem ser habilitados independentemente de nuvem,
   transporte, solicitações e prazos.

## 3. Configurar um destino NAS

O destino NAS usa um caminho que já esteja montado e gravável pelo sistema
operacional. O SmartFile não monta SMB/NFS nem usa a credencial salva para montar
o volume.

1. Monte e teste o compartilhamento no Linux ou Windows usando a conta de
   serviço que executará o SmartFile.
2. No SmartFile, abra **Mais → Recursos empresariais → Transporte** e selecione
   **NAS**.
3. Informe o caminho local montado no Linux ou o caminho UNC acessível no
   Windows. Nunca inclua usuário ou senha na URL ou no caminho.
4. Se necessário, cadastre a credencial no cofre do sistema operacional. Depois
   de salvar, os campos são limpos; o SmartFile mostra apenas se a credencial está
   configurada.
5. Selecione **Testar conexão**. Confirme que o destino existe, é diretório e
   permite escrita para o processo do SmartFile.
6. Salve e faça uma importação de validação. Confirme o documento no GED e o
   resultado do job NAS antes de liberar o fluxo aos usuários.

Após importar, o original gerenciado continua no SmartFile e uma cópia é enviada
em segundo plano. O envio usa temporário, conclusão atômica e comparação
SHA-256. Se o NAS ficar indisponível, a fila tenta novamente e o original local
permanece acessível. A lixeira não apaga a cópia NAS; a exclusão remota só é
enfileirada após exclusão definitiva.

## 4. Atualizar e validar a instalação

1. Identifique a versão instalada e leia as notas de versão da versão de destino.
2. Agende a janela de manutenção e interrompa o uso durante a cópia do banco e
   dos arquivos gerenciados.
3. Gere e confira um backup antes de instalar. Guarde-o fora do diretório de
   dados da aplicação.
4. Instale o pacote assinado/publicado para o sistema operacional e mantenha as
   dependências requeridas pela versão. Em ambiente de desenvolvimento, siga o
   [guia Linux](BETA_LINUX.md) ou o [guia de teste Windows](GUIA_TESTE_WINDOWS_BETA.md).
5. Inicie o SmartFile e aguarde as migrações terminarem. Não interrompa o
   processo enquanto o banco estiver sendo atualizado.
6. Entre com uma conta administrativa e confira login, organização ativa,
   documentos, pastas, auditoria e integrações habilitadas.
7. Faça um teste controlado de importação, leitura e transporte. Registre a
   versão validada e comunique os usuários.

## 5. Backup e restauração

O backup administrativo ZIP e a restauração do ambiente são operações de TI.
Consulte [Backup administrativo ZIP](Manual_Usuario.md#18-backup-administrativo-zip)
para as opções disponíveis na interface. Antes de uma restauração, interrompa
gravações, preserve o estado atual e use o procedimento transacional documentado;
após restaurar, valide documentos e integrações antes de retomar o serviço.

## 6. Publicar tipos documentais

O desenvolvedor documental deve usar o Studio em uma organização de homologação,
selecionar a pasta correta, salvar e validar o JSON, executar ensaios com códigos
representativos e revisar índices, metadados e destino. Só então deve publicar e
registrar a versão aprovada. O tutorial ilustrado está em
[Manual para desenvolvedores — Tipos documentais](Manual_Desenvolvedor_Tipos_Documentais.md#passo-a-passo-no-smartfile-studio).

Capturas reais do Studio nos temas disponíveis (rascunho RH salvo e ensaio executado):

- [Tema claro](studio/studio-ensaio-tema-light.png)
- [Tema escuro](studio/studio-ensaio-tema-dark.png)
- [Tema SmartFile](studio/studio-ensaio-tema-smartfile.png)

## 7. Diagnóstico e operação

- Consulte **Logs** e auditoria com a organização e o intervalo corretos.
- Para falha NAS, valide primeiro montagem, permissões do processo, espaço livre
  e conectividade; em seguida revise o estado da fila e tente novamente.
- Para fila LAN, confira UUID do dispositivo, autorização, endereço e porta.
  Descoberta não autoriza automaticamente um dispositivo.
- Para falha de nuvem, verifique a conta vinculada e a configuração do provedor;
  transporte NAS e sincronização cloud são integrações separadas.
- Não compartilhe senhas, tokens OAuth, códigos de recuperação nem cópias de
  documentos reais em capturas de tela ou relatórios.

Consulte também [Documentação Técnica](Documentacao_Tecnica.md),
[Privacidade empresarial](PRIVACIDADE_EMPRESARIAL.md) e
[notas de versão](README.md).
