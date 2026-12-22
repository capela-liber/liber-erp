# -*- coding: utf-8 -*-
"""Os dois filtros de Livros que respondem "está na Meta Brasil?" (04/12/2026).

"Imprimível na Meta Brasil" mostra quem a gráfica cotou (etiqueta PoD).
"Fora da Meta Brasil" é o avesso, e não a negação ingênua: só quem a varredura
já consultou e voltou sem preço. O livro nunca perguntado fica de fora dos
dois, porque "sem resposta" não é "a gráfica não tem". E só livro de papel
(tipo Metabooks 'pbook') pode estar "fora": e-book não vai à gráfica (14/12/2026).

O domínio é lido da própria view de busca, para que o teste quebre se alguém
mexer no filtro e não só se mexer no teste.
"""
from lxml import etree

from odoo import fields
from odoo.tests.common import TransactionCase, tagged
from odoo.tools.safe_eval import safe_eval


@tagged('post_install', '-at_install')
class TestFiltroForaDaMetabrasil(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Tag = cls.env['product.tag']
        cls.pod = Tag.search([('name', '=', 'PoD')], limit=1) or Tag.create({'name': 'PoD'})
        outra = Tag.create({'name': 'Lançamento (teste)'})
        Template = cls.env['product.template']
        cls.tem_tipo = 'metabooks_product_type' in Template._fields
        papel, digital = {}, {}
        if cls.tem_tipo:
            BookType = cls.env['metabooks.book.type']
            pbook = (BookType.search([('name', '=', 'pbook')], limit=1)
                     or BookType.create({'name': 'pbook'}))
            ebook = (BookType.search([('name', '=', 'ebook')], limit=1)
                     or BookType.create({'name': 'ebook'}))
            papel = {'metabooks_product_type': pbook.id}
            digital = {'metabooks_product_type': ebook.id}
        agora = fields.Datetime.now()
        cls.na_meta = Template.create(dict(papel, **{
            'name': 'Livro cotado', 'metabrasil_price_check_date': agora,
            'product_tag_ids': [(4, cls.pod.id), (4, outra.id)]}))
        cls.fora = Template.create(dict(papel, **{
            'name': 'Livro sem preço', 'metabrasil_price_check_date': agora,
            'product_tag_ids': [(4, outra.id)]}))
        cls.fora_sem_etiqueta = Template.create(dict(papel, **{
            'name': 'Livro sem preço nem etiqueta',
            'metabrasil_price_check_date': agora}))
        cls.nunca = Template.create(dict(papel, name='Livro nunca consultado'))
        cls.todos = cls.na_meta | cls.fora | cls.fora_sem_etiqueta | cls.nunca
        cls.ebook = cls.sem_tipo = Template
        if cls.tem_tipo:
            cls.ebook = Template.create(dict(digital, **{
                'name': 'E-book sem preço',
                'metabrasil_price_check_date': agora}))
            cls.sem_tipo = Template.create({
                'name': 'Livro sem tipo, sem preço',
                'metabrasil_price_check_date': agora})
            cls.todos |= cls.ebook | cls.sem_tipo

    def _filtro(self, name):
        arch = self.env['product.template'].get_views(
            [(False, 'search')])['views']['search']['arch']
        node = etree.fromstring(arch).xpath("//filter[@name='%s']" % name)
        self.assertTrue(node, "o filtro %s sumiu da busca de produtos" % name)
        domain = safe_eval(node[0].get('domain'))
        return self.env['product.template'].search(
            domain + [('id', 'in', self.todos.ids)])

    def test_fora_da_metabrasil_e_quem_foi_consultado_e_nao_tem_pod(self):
        self.assertEqual(self._filtro('metabrasil_not_pod'),
                         self.fora | self.fora_sem_etiqueta)

    def test_nunca_consultado_nao_conta_como_fora(self):
        self.assertNotIn(self.nunca, self._filtro('metabrasil_not_pod'))

    def test_so_pbook_fica_fora_da_metabrasil(self):
        if not self.tem_tipo:
            self.skipTest("sem o catálogo Metabooks não há tipo de livro")
        fora = self._filtro('metabrasil_not_pod')
        self.assertNotIn(self.ebook, fora, "e-book não vai à gráfica")
        self.assertNotIn(self.sem_tipo, fora, "sem tipo não é pbook")
        self.assertFalse(self.ebook.metabrasil_pod_state,
                         "e-book não ganha a faixa de fora")

    def test_a_faixa_da_ficha_concorda_com_os_filtros(self):
        """A faixa no topo da ficha responde a mesma pergunta dos filtros."""
        self.env.company.metabrasil_pod_tag_id = self.pod
        self.assertEqual(self.na_meta.metabrasil_pod_state, 'in')
        self.assertEqual(self.fora.metabrasil_pod_state, 'out')
        self.assertEqual(self.fora_sem_etiqueta.metabrasil_pod_state, 'out')
        self.assertFalse(self.nunca.metabrasil_pod_state,
                         "nunca consultado não ganha faixa")
        self.assertEqual(
            (self.todos.filtered(lambda b: b.metabrasil_pod_state == 'in')),
            self._filtro('metabrasil_pod'))
        self.assertEqual(
            (self.todos.filtered(lambda b: b.metabrasil_pod_state == 'out')),
            self._filtro('metabrasil_not_pod'))

    def test_a_faixa_esta_na_ficha(self):
        arch = self.env['product.template'].get_views(
            [(False, 'form')])['views']['form']['arch']
        self.assertIn('metabrasil_pod_state', arch)

    def test_os_dois_filtros_nao_se_sobrepoem(self):
        dentro = self._filtro('metabrasil_pod')
        self.assertEqual(dentro, self.na_meta)
        self.assertFalse(dentro & self._filtro('metabrasil_not_pod'))
