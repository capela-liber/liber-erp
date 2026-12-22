# -*- coding: utf-8 -*-
"""O filtro "Imprimível na Meta Brasil" deixa de fora quem foi cancelado lá
(18/12/2026). O domínio é lido da própria view de busca."""
from lxml import etree

from odoo.tests.common import TransactionCase, tagged
from odoo.tools.safe_eval import safe_eval


@tagged('post_install', '-at_install')
class TestFiltroImprimivel(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Tag = cls.env['product.tag']
        pod = (Tag.search([('name', '=', 'PoD')], limit=1)
               or Tag.create({'name': 'PoD'}))
        Template = cls.env['product.template']

        def livro(name, state=False, tag=True):
            return Template.create({
                'name': name, 'metabrasil_state': state,
                'product_tag_ids': [(4, pod.id)] if tag else []})
        cls.nunca_enviado = livro('Nunca enviado')
        cls.ativo = livro('Ativo na Meta', 'active')
        cls.indisponivel = livro('Indisponível na Meta', 'unavailable')
        cls.cancelado = livro('Cancelado na Meta', 'cancelled')
        cls.sem_pod = livro('Sem PoD', 'active', tag=False)
        cls.todos = (cls.nunca_enviado | cls.ativo | cls.indisponivel
                     | cls.cancelado | cls.sem_pod)

    def _filtro(self, name):
        arch = self.env['product.template'].get_views(
            [(False, 'search')])['views']['search']['arch']
        node = etree.fromstring(arch).xpath("//filter[@name='%s']" % name)
        self.assertTrue(node, "o filtro %s sumiu da busca de produtos" % name)
        return self.env['product.template'].search(
            safe_eval(node[0].get('domain')) + [('id', 'in', self.todos.ids)])

    def test_cancelado_na_meta_nao_e_imprimivel(self):
        self.assertNotIn(self.cancelado, self._filtro('metabrasil_pod'))

    def test_os_demais_com_pod_continuam(self):
        # inclusive o nunca enviado (situação vazia) e o indisponível
        self.assertEqual(self._filtro('metabrasil_pod'),
                         self.nunca_enviado | self.ativo | self.indisponivel)
