# Comunicação entre instalações: análise preliminar

O transporte de entregas existente usa HTTP e o cabeçalho de UUID não é uma
credencial. Ele ainda não atende aos requisitos SF-001 e SF-002 e não deve ser
considerado seguro para documentos em uma rede não confiável.

O mTLS com uma autoridade corporativa local é uma opção para redes sem internet:
o servidor valida o certificado de cliente e o cliente valida a cadeia e o nome
do servidor. A CA deve emitir um certificado individual para cada instalação,
com UUID em uma extensão SAN padronizada e validada; a chave privada deve ficar
sob controle da instalação. A verificação precisa associar o UUID certificado
ao registro ativo existente e ao contexto da organização. Autenticação da
instalação não substitui a autorização da operação nem a identidade do usuário.

Antes da ativação são necessários configuração administrativa, distribuição e
proteção da CA e das chaves, emissão, renovação, verificação de expiração e
revogação (inclusive em redes isoladas), migração das instalações antigas e
testes reais de conexão. Um UUID alegado em cabeçalho, por si só, não comprova
posse de certificado. Não implementar fallback silencioso para HTTP.

O tratamento de instalações desativadas no fluxo atual é um reforço parcial;
não oferece autenticação criptográfica e não conclui SF-001 ou SF-002.

## Situação da Fase 1

SF-001 e SF-002 estão parcialmente implementados e aguardam integração e
validação em infraestrutura apropriada. A pedido do usuário, o cliente e o
servidor HTTP de entregas permanecem habilitados na LAN. O transporte não oferece
confidencialidade nem autenticação criptográfica e não é seguro para documentos
confidenciais. A CRL e os contextos preparatórios não estão integrados ao fluxo.

## Proposta futura: SmartFile Server

Uma evolução futura poderá oferecer um serviço corporativo opcional para
provisionamento e administração de confiança, políticas e auditoria entre
instalações. A implantação deverá ser independente dos fluxos locais, manter
o UUID e o cadastro existentes e definir disponibilidade offline, proteção de
chaves, revogação, migração e autorização por organização antes de sua adoção.
Essa proposta não constitui implementação nem decisão de centralizar o produto.
