# liber_sign

## História
O Odoo Sign é Enterprise. Em 18/11/2026 entrou o `sign_oca` da OCA (vendorado
neste repositório, ver `VENDORADOS.md`), e ele instala sem dar acesso a
ninguém. A decisão foi que o acesso pleno é do Jurídico. Este módulo só faz
isso: o grupo *Sign / Administrador* entra no Jurídico/Assistente, e o
Jurídico/Gerente e a Direção o herdam. Ficou separado do `liber_roles` para que
o Sign só seja instalado onde se pedir, e não no próximo `-u liber_roles`.

### Arquivo final com certificado (11/12/2026)
O `sign_oca` só gera o *Certificado de Assinatura* (signatários, hash
encadeado de inalterabilidade, log de acessos com data e IP) quando alguém o
imprime, e não o guarda. Agora, quando o último signatário assina, nasce **um
arquivo só**: o documento assinado com o certificado nas páginas finais.

- Vai anexado ao **pedido de assinatura**, com nota no chatter.
- Se o pedido aponta para um registro (campo *Objeto*, ex.: o contrato), vai
  anexado a esse registro, com nota no chatter dele.
- É o **único anexo** da cópia final por e-mail (Configurações › "enviar cópia
  do documento assinado"). Antes ela saía sem anexo quando a última
  assinatura vinha pelo portal (ver `VENDORADOS.md`).

O hash impresso no certificado é o do PDF assinado **sem** as páginas do
certificado, que continua guardado no pedido (campo `data`). O arquivo final,
com páginas a mais, tem outro hash; o certificado diz isso numa nota.

O certificado foi ajustado por herança (`reports/signature_certificate.xml`):
as tabelas ignoram o estilo do layout "Light", que zerava a margem da primeira
e da última coluna e fazia o texto encostar na borda; o log de acessos começa
numa página própria.

Pedidos assinados antes disto ganham o botão **Gerar arquivo final** no
cabeçalho do formulário.

## Dependências
`sign_oca`, `liber_roles`.

## Opções
Nenhuma configuração: instalar é aplicar a decisão. O signatário externo
assina pelo link do portal e não precisa de grupo.

## Testes
- `/liber_sign:TestAcessoSign` (ORM): Jurídico nos dois níveis e Direção são
  administradores do Sign; o Jurídico cria modelo e papel; os outros cinco
  departamentos e o interno comum não entram (`AccessError`).
- `/liber_sign:TestCertificadoAnexo` (ORM): a última assinatura, feita como
  usuário público (o portal), gera o arquivo final = PDF assinado + certificado
  (lido com PyPDF2: páginas a mais, hash do assinado e hash de
  inalterabilidade no texto); pedido e contrato recebem um arquivo só, no
  chatter; sem *Objeto* só o pedido; assinatura parcial não gera e a final gera
  uma vez; o e-mail final leva só o arquivo final; o botão recusa pedido não
  assinado e gera para o antigo.
- `/liber_sign:TestJuridicoSignTour` (tour): logado como Jurídico/Assistente,
  abre o modelo e a configuração de papéis.
