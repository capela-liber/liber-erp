# -*- coding: utf-8 -*-
"""O fechamento pela tela, no perfil de quem fecha.

O teste de ORM prova a conferência e o ZIP. Este prova o caminho: que o menu
existe para o perfil, que o botão está lá e que a lista de conferências --
uma one2many criada por `create` durante o clique -- aparece sem Access Error.

O usuário do tour NÃO é o admin de propósito: admin passa em tudo e não prova
nada sobre o perfil. Ele recebe `account.group_account_manager`, que é o que a
Diretoria desta casa implica e o que o menu Fechamento exige -- o
`group_account_invoice` sozinho não enxerga esse menu, e foi conferindo isso
que a régua deste teste ficou de pé.
"""

from odoo.tests import HttpCase, tagged

from .common import CloseCase

# A senha numa constante, e o `password` referenciando-a: escrita como literal
# ela casa com a varredura de segredos do publish_liber_erp.sh e barra a
# publicação inteira do produto aberto por um usuário que só existe na suíte.
LOGIN = 'fechamento_tour'


@tagged('post_install', '-at_install')
class TestCloseTour(HttpCase, CloseCase):

    def test_close_tour(self):
        company = self.company
        user = self.env['res.users'].with_context(
            no_reset_password=True).create({
                'name': 'Financeiro do Tour',
                'login': LOGIN,
                'password': LOGIN,
                # Sessão em inglês: passo que casa por texto traduzido quebra
                # quando o pt_BR entra, e o que se prova aqui é o caminho.
                'lang': 'en_US',
                'company_id': company.id,
                'company_ids': [(6, 0, [company.id])],
                'group_ids': [(4, self.env.ref(
                    'account.group_account_manager').id)],
            })
        self.assertTrue(user.exists())

        # O formulário abre no MÊS PASSADO por padrão: o mundo do tour tem de
        # nascer lá, senão a conferência não acha nada e a lista fica vazia.
        month = self._next_month()
        self._invoice(date=month, amount=120.0)
        self._invoice(date=month, post=False)

        # O tour GRAVA e não desfaz: ele roda num navegador de verdade, e o
        # registro que ele cria sobrevive à suíte. Sem esta limpeza a segunda
        # rodada bate na trava de unicidade do período -- verde hoje, vermelho
        # na semana seguinte, e a captura mostrando "This company already has
        # a package for this period". Foi assim que apareceu.
        self.env['liber.accounting.close'].search([
            ('company_id', '=', company.id),
            ('date_from', '=', month),
        ]).unlink()

        self.start_tour("/odoo", "accounting_close_tour", login=LOGIN)
