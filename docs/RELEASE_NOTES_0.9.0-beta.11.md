# SmartFile 0.9.0-beta.11 — Edição Organizacional

**Versão sob testes progressivos. Comercialização não autorizada.**

## Refinamentos desta revisão

- A preparação dos documentos, a validação de arquivos, a leitura de tamanhos e
  o cálculo SHA-256 da entrega agora acontecem em worker Qt.
- O progresso usa bytes efetivamente transferidos; 100% é emitido somente após
  a resposta técnica remota e a transação local de estado, solicitação e
  auditoria terminarem.
- Transferências manuais e automáticas são serializadas por protocolo. Uma
  repetição reaproveita a entrega já criada e estados já entregues não são
  reenviados.
- O envio concluído informa que a confirmação formal do destinatário ainda é
  aguardada.
- O toolbar do visualizador PDF usa ícones vetoriais, tooltips e nomes
  acessíveis; a confirmação de recebimento permanece no contexto de Entregas,
  fora do visualizador.
- A barra de progresso de envio permanece no painel Solicitações e Entregas.
- A licença MIT foi substituída por licença restrita de avaliação não
  comercial. Uso comercial depende de autorização escrita do titular dos
  direitos patrimoniais.

## Validação e limites

Os testes automatizados devem ser executados no commit identificado pela
release. Este arquivo não declara aprovação física, homologação comercial,
assinatura/notarização de instaladores nem disponibilidade de builds. Consulte
o [relatório de rastreabilidade](RASTREABILIDADE_BETA_11.md) e o
[roteiro de homologação física](studio/HOMOLOGACAO_FISICA.md).

## Distribuição

Os builds de Windows e Linux foram gerados a partir da `main` no commit
`9eb5678124ff31b4d33305ec040e594ae8bda0ea`. Os links baixam ZIPs temporários do
GitHub Actions com instaladores e checksums; exigem uma conta com acesso ao
repositório e expiram em 25/01/2027.

- [Windows x64 — Setup, Portable e checksums](https://github.com/boente66/SmartFile/actions/runs/51991176491/artifacts/17928683669)
- [Linux amd64 — `.deb` e checksum](https://github.com/boente66/SmartFile/actions/runs/51991176444/artifacts/17928683463)
- [Workflow Windows](https://github.com/boente66/SmartFile/actions/runs/51991176491) · [Workflow Linux](https://github.com/boente66/SmartFile/actions/runs/51991176444)

macOS não possui pacote nesta versão. A homologação física e a revisão de
segurança ainda estão pendentes; estes links não declaram aprovação de produção
ou comercialização. Não reutilize os instaladores da beta.10 como beta.11.
