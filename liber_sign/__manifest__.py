# -*- coding: utf-8 -*-
{
    'name': 'Liber Sign (assinatura eletrônica nas funções da casa)',
    'version': '19.0.1.0.0',
    'summary': 'O Jurídico com acesso pleno ao Sign da OCA',
    'description': """
Ponte entre o `sign_oca` (assinatura eletrônica da OCA, vendorado aqui) e o
`liber_roles` (as funções da casa).

O `sign_oca` instala sem dar grupo a ninguém: nem o admin entra no app. A
decisão de 18/11/2026 é que o acesso pleno é do JURÍDICO -- o grupo
"Sign / Administrador" (modelos, papéis, campos, todos os pedidos) entra no
Jurídico/Assistente, e o Gerente e a Direção o herdam pelo `implied_ids`
que já têm. Quem assina pelo link do portal não precisa de grupo nenhum.

Por que um módulo à parte, e não uma linha no `liber_roles`: se o
`liber_roles` dependesse do `sign_oca`, o próximo `-u liber_roles` instalaria
o Sign em toda base, inclusive no prod, sem ninguém pedir. Aqui o Sign entra
onde se instala o `liber_sign`, e só lá. E a cópia da OCA não é tocada.

Ver `_mds/PERFIS.md`, seção Jurídico.
""",
    'author': 'EdLab Press',
    'category': 'Productivity',
    'depends': ['sign_oca', 'liber_roles'],
    'data': [
        'security/liber_sign_groups.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'liber_sign/static/src/js/juridico_sign_tour.js',
        ],
        # Defeito do upstream, corrigido por herança (18/11/2026): o tour do
        # sign_oca é um `odoo.define` que pede `web_tour.tour`, módulo que não
        # existe mais no 19. Com ele no bundle de testes, TODO tour de TODO
        # módulo morre num banco com o sign_oca. Sai daqui, não da cópia
        # (VENDORADOS.md). Quando a OCA corrigir, esta linha sai.
        'web.assets_tests': [
            ('remove', 'sign_oca/static/src/tests/sign_tour.esm.js'),
        ],
    },
    'installable': True,
    'application': False,
    'license': 'AGPL-3',
}
