# liber_sign

## História
O Odoo Sign é Enterprise. Em 18/11/2026 entrou o `sign_oca` da OCA (vendorado
neste repositório, ver `VENDORADOS.md`), e ele instala sem dar acesso a
ninguém. A decisão foi que o acesso pleno é do Jurídico. Este módulo só faz
isso: o grupo *Sign / Administrador* entra no Jurídico/Assistente, e o
Jurídico/Gerente e a Direção o herdam. Ficou separado do `liber_roles` para que
o Sign só seja instalado onde se pedir, e não no próximo `-u liber_roles`.

## Dependências
`sign_oca`, `liber_roles`.

## Opções
Nenhuma configuração: instalar é aplicar a decisão. O signatário externo
assina pelo link do portal e não precisa de grupo.

## Testes
- `/liber_sign:TestAcessoSign` (ORM): Jurídico nos dois níveis e Direção são
  administradores do Sign; o Jurídico cria modelo e papel; os outros cinco
  departamentos e o interno comum não entram (`AccessError`).
- `/liber_sign:TestJuridicoSignTour` (tour): logado como Jurídico/Assistente,
  abre o modelo e a configuração de papéis.
