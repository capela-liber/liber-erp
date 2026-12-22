# -*- coding: utf-8 -*-
"""A lista de Perdas segue o seletor de empresas, como a feira.

Com só uma empresa ativada, abrir Perdas dava "Erro de acesso"
na feira de outra. A perda não tinha regra de empresa: a lista
trazia as perdas de todas, e ao escrever o nome da feira de cada linha
esbarrava na regra da feira.
"""
from datetime import date

from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install', 'liber_fairs')
class TestPerdasPorEmpresa(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # res.company.create quebra nos bancos da casa (fiscalyear_last_day):
        # usam-se as empresas que o banco já tem.
        empresas = cls.env['res.company'].search([], order='id', limit=2)
        if len(empresas) < 2:
            cls.skipTest(cls, "o banco precisa de duas empresas")
        cls.empresa_a, cls.empresa_b = empresas
        cls.produto = cls.env['product.product'].create({
            'name': 'Título das perdas por empresa',
            'type': 'consu', 'is_storable': True})
        cls.perdas = {}
        for empresa in (cls.empresa_a, cls.empresa_b):
            feira = cls.env['event.fair'].with_company(empresa).create({
                'name': 'Feira da empresa %s' % empresa.id,
                'date_start': date(2026, 11, 25),
                'date_end': date(2026, 11, 29),
                'company_id': empresa.id,
                'line_ids': [(0, 0, {
                    'product_id': cls.produto.id, 'qty_planned': 5})]})
            feira.state = 'shipped'
            cls.perdas[empresa] = cls.env['event.fair.loss'].create({
                'fair_id': feira.id, 'product_id': cls.produto.id,
                'qty': 1, 'reason': 'missing'})
        cls.usuario = cls.env['res.users'].with_context(
            no_reset_password=True).create({
                'name': 'Feiras nas duas empresas',
                'login': 'perdas_duas_empresas',
                'company_id': cls.empresa_a.id,
                'company_ids': [(6, 0, [cls.empresa_a.id, cls.empresa_b.id])],
                'group_ids': [(4, cls.env.ref('base.group_user').id),
                              (4, cls.env.ref('liber_fairs.group_fair_user').id)],
            })

    def _perdas(self, *empresas):
        return self.env['event.fair.loss'].with_user(self.usuario).with_context(
            allowed_company_ids=[e.id for e in empresas])

    def test_as_duas_empresas_ativas_mostram_as_duas_perdas(self):
        achadas = self._perdas(self.empresa_a, self.empresa_b).search(
            [('product_id', '=', self.produto.id)])
        self.assertEqual(
            achadas, self.perdas[self.empresa_a] | self.perdas[self.empresa_b])

    def test_so_uma_empresa_ativa_lista_so_as_perdas_dela(self):
        """O caso do prod: a lista abre, e escreve a feira, sem Erro de acesso."""
        achadas = self._perdas(self.empresa_a).search(
            [('product_id', '=', self.produto.id)])
        self.assertEqual(achadas, self.perdas[self.empresa_a])
        # É o que a lista faz com a coluna Feira.
        dados = achadas.read(['fair_id'])
        self.assertEqual(dados[0]['fair_id'][0],
                         self.perdas[self.empresa_a].fair_id.id)

    def test_perda_da_outra_empresa_nao_se_abre_com_ela_desativada(self):
        perda_b = self._perdas(self.empresa_a).browse(
            self.perdas[self.empresa_b].id)
        with self.assertRaises(AccessError):
            perda_b.read(['qty'])
