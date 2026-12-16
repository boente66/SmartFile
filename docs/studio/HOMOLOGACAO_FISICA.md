# Homologação física — SmartFile Studio / GED

## Homologação inicial do motor documental

O responsável pelo projeto informa que os seguintes cinco testes iniciais foram executados e aprovados. Este registro documenta a homologação parcial comunicada; não é evidência de execução independente nesta sessão.

1. Classificação de código válido — aprovado pelo responsável.
2. Validação cronológica das datas — aprovado pelo responsável.
3. Restrição de valores permitidos — aprovado pelo responsável.
4. Rejeição de datas inexistentes — aprovado pelo responsável.
5. Rejeição de destino inexistente — aprovado pelo responsável.

## Procedimento físico das novas funções

1. Entre com OWNER/ADMIN e abra **Configurações → Configuração documental → Abrir SmartFile Studio**. Confirme também o atalho **Studio** em Documentos; com um perfil sem administração, os atalhos não devem permitir edição/publicação.
2. Em **Rascunhos e ensaios**, selecione a organização de teste, clique com o botão esquerdo em uma pasta e confira que o destino e `folder_id` foram vinculados. Crie e salve um rascunho, feche/reabra a janela e confirme que o conteúdo e a revisão foram preservados.
3. Execute ensaios com código válido, código inválido, datas impossíveis e padrão ativo conflitante. Confirme que resultados são somente prévia, sem criação de documento, e que qualquer erro deixa a publicação desabilitada até nova validação.
4. Valide e publique o rascunho. Confirme que a publicação gera versão imutável, hash e auditoria; edite o JSON e confirme que é necessário validar novamente antes de publicar. Consulte **Padrões publicados** e **Histórico e auditoria**, desative um padrão e confira que o histórico continua preservado.
5. Em uma organização de teste, crie uma pasta de destino ativa e publique um JSON com enum, número, texto e datas; confira a versão e o SHA-256 no histórico.
6. Publique outro padrão com domínios sobrepostos; confirme que é recusado. Publique domínios disjuntos e confirme que ambos podem coexistir.
7. Use **Documentos → Por código**, interprete um código aceito e confira organização, rótulos, metadados somente leitura e pasta. Edite o código e confirme que a habilitação de inclusão é invalidada.
8. Tente código inválido, data inexistente, cronologia impossível, organização diferente, pasta arquivada e usuário sem permissão; confirme rejeição sem revelar nome de pasta protegida.
9. Inclua arquivo com sincronização desabilitada e habilitada. Confirme classificação, código original, versão, índices, ator e timestamp no banco; confira SHA-256, UUID e histórico do GED.
10. Desative o padrão e confirme que novas inclusões falham enquanto documentos existentes e versões históricas permanecem legíveis.
11. Execute a inclusão manual antiga e confirme que pasta e metadados manuais permanecem operacionais.
12. Faça backup, restaure em banco isolado e compare versões, classificações e integridade dos documentos.

## Diagnóstico e correção

- **Código não resolve:** confira ordem e quantidade de `fields`, separador `_`, valores enum e existência do padrão ativo na organização selecionada.
- **Conflito na publicação:** verifique padrões ativos com o mesmo formato; reduza sobreposição de enumerações ou desative a definição obsoleta.
- **Destino indisponível:** republique uma nova versão apontando para pasta ativa correta; não altere snapshots já gravados.
- **Permissão insuficiente:** confira associação ativa e papel OWNER/ADMIN antes de publicar; inclusão exige `document.import`.
- **Falha de sincronização:** confirme o estado local e a fila de sincronização; não repita a inclusão até verificar o documento e seu SHA-256.
- **Migração ou restauração falhou:** preserve a cópia de segurança, colete o log e reproduza em cópia isolada antes de corrigir schema/dados.

Assinale data, versão do SmartFile, responsável, organização de teste, resultado e evidências de tela/log para cada execução física. Nenhum dos passos acima é declarado homologado nesta sessão.
