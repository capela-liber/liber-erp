# -*- coding: utf-8 -*-
"""A NFC-e do caixa entra no painel de notas.

A afirmação: cupom fiscal autorizado em PRODUÇÃO vira linha do painel de XML,
como nota de venda da casa, no canal do caixa -- é de lá que o painel de
Vendas soma o faturamento. Até aqui o XML ficava só anexado ao pedido, e uma
feira inteira com cupom não apareceria em "Faturas".
"""
from unittest.mock import patch

from odoo.tests import tagged

from .common import AUTORIZADA, BalcaoNfceCase, FocusFalsa

CHAVE = AUTORIZADA['chave_nfe'][3:]


def nfce_xml(chave=CHAVE, cnpj='03004307000159', valor='50.00'):
    """Um cupom como a SEFAZ devolve: modelo 65, sem destinatário."""
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<nfeProc xmlns="http://www.portalfiscal.inf.br/nfe" versao="4.00">'
        '<NFe xmlns="http://www.portalfiscal.inf.br/nfe">'
        f'<infNFe versao="4.00" Id="NFe{chave}"><ide><cUF>35</cUF>'
        '<natOp>Venda de mercadoria adquirida de terceiros</natOp>'
        '<mod>65</mod><serie>1</serie><nNF>1</nNF>'
        '<dhEmi>2026-11-27T14:24:43-03:00</dhEmi><tpNF>1</tpNF><tpAmb>1</tpAmb>'
        '</ide>'
        f'<emit><CNPJ>{cnpj}</CNPJ><xNome>EDITORA DO TESTE LTDA</xNome>'
        '<xFant>Editora do Teste</xFant></emit>'
        '<det nItem="1"><prod><cProd>9780000000002</cProd>'
        '<cEAN>9780000000002</cEAN><xProd>Livro do Balcão</xProd>'
        '<NCM>49019900</NCM><CFOP>5102</CFOP><uCom>UN</uCom>'
        f'<qCom>1.0000</qCom><vUnCom>{valor}</vUnCom><vProd>{valor}</vProd>'
        '<indTot>1</indTot></prod></det>'
        f'<total><ICMSTot><vProd>{valor}</vProd><vFrete>0</vFrete>'
        f'<vDesc>0</vDesc><vNF>{valor}</vNF></ICMSTot></total>'
        '</infNFe></NFe>'
        '<protNFe versao="4.00"><infProt>'
        f'<chNFe>{chave}</chNFe><nProt>135260000000001</nProt>'
        '<cStat>100</cStat></infProt></protNFe></nfeProc>').encode()


def cancelamento_xml(chave=CHAVE):
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<procEventoNFe xmlns="http://www.portalfiscal.inf.br/nfe" versao="1.00">'
        '<evento><infEvento>'
        f'<chNFe>{chave}</chNFe><tpEvento>110111</tpEvento>'
        '<nSeqEvento>1</nSeqEvento>'
        '<dhEvento>2026-11-27T14:40:00-03:00</dhEvento>'
        '<detEvento><descEvento>Cancelamento</descEvento>'
        '<xJust>Venda desfeita no balcao</xJust></detEvento>'
        '</infEvento></evento>'
        '<retEvento><infEvento><nProt>135260000000002</nProt>'
        '</infEvento></retEvento></procEventoNFe>').encode()


class FocusComXml(FocusFalsa):
    """A Focus de mentira, devolvendo XML que o painel sabe ler."""

    def baixar(self, caminho):
        return cancelamento_xml() if 'canc' in caminho else nfce_xml()


@tagged('post_install', '-at_install', 'liber_pos_nfce')
class TestNfceNoPainel(BalcaoNfceCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Produção: é só o cupom de verdade que conta como faturamento.
        cls.company.write({'focus_ambiente': 'producao',
                           'focus_token_producao': 'tok-teste'})
        Cfop = cls.env['nfe.cfop']
        cls.cfop = Cfop.search([('code', '=', '5102')], limit=1) \
            or Cfop.create({'code': '5102', 'document_kind': 'sale'})

    def _venda_com_cupom(self, focus=None):
        focus = focus or FocusComXml()
        pedido = self._pagar(self._pedido([(self.livro, 1, 50.0, 50.0)],
                                          [(self.dinheiro, 50.0)]), focus)
        return pedido, focus

    def _painel(self):
        return self.env['nfe.xml.panel'].search([('key', '=', CHAVE)])

    def test_cupom_autorizado_vira_nota_de_venda_no_painel(self):
        """Caminho feliz: do balcão ao recorte que o painel de Vendas soma."""
        pedido, _focus = self._venda_com_cupom()
        self.assertEqual(pedido.nfce_status, 'autorizado')
        nota = self._painel()
        self.assertEqual(len(nota), 1)
        self.assertEqual(nota.pos_order_id, pedido)
        self.assertEqual(nota.company_id, self.company)
        self.assertEqual(nota.xml_type, 'internal')
        self.assertEqual(nota.status, 'imported',
                         "quem lê o XML é o cron do painel, não o balcão")

        nota.action_import_xml_file()
        self.assertEqual(nota.status, 'valid')
        self.assertEqual(nota.nfe_direction, 'out')
        self.assertEqual(nota.cfop_id.code, '5102')
        self.assertEqual(nota.cfop_id.document_kind, 'sale')
        self.assertAlmostEqual(nota.net_value, 50.0)
        # O recorte do cartão "Faturas" do painel de Vendas.
        self.assertTrue(self.env['nfe.xml.panel'].search_count([
            ('id', '=', nota.id),
            ('nfe_direction', 'in', ['out', 'internal']),
            ('cfop_id.document_kind', 'in', ['sale', 'settlement']),
            ('is_cancelled', '=', False)]))

    def test_a_nota_fica_no_canal_do_caixa(self):
        """A leitura do XML não pode tirar a venda do canal da feira."""
        if 'crm_team_id' not in self.env['pos.order']._fields:
            self.skipTest("sem pos_sale não há canal no caixa")
        canal = self.env['crm.team'].create({'name': 'Feiras do cupom'})
        self.config.crm_team_id = canal
        pedido, _focus = self._venda_com_cupom()
        pedido.crm_team_id = canal
        nota = pedido._nfce_registrar_no_painel(nfce_xml())
        self.assertEqual(nota.team_id, canal)
        nota.action_import_xml_file()
        self.assertEqual(nota.team_id, canal)

    def test_cupom_de_homologacao_nao_entra(self):
        """Edge: cupom de teste não é venda, e não pode virar faturamento."""
        self.company.focus_ambiente = 'homologacao'
        pedido, _focus = self._venda_com_cupom()
        self.assertEqual(pedido.nfce_status, 'autorizado')
        self.assertFalse(self._painel())

    def test_consultar_de_novo_nao_duplica(self):
        pedido, focus = self._venda_com_cupom()
        with self._com_focus(focus):
            pedido.action_nfce_consultar()
            pedido.action_nfce_consultar()
        self.assertEqual(len(self._painel()), 1)

    def test_cancelamento_marca_a_nota_no_painel(self):
        pedido, focus = self._venda_com_cupom()
        self._painel().action_import_xml_file()
        assistente = self.env['liber.pos.nfce.cancel.wizard'].create({
            'order_id': pedido.id,
            'justificativa': 'Venda desfeita no balcão, cliente desistiu'})
        with self._com_focus(focus):
            assistente.action_cancelar()
        self.assertEqual(pedido.nfce_status, 'cancelado')
        nota = self._painel()
        self.assertTrue(nota.is_cancelled)
        self.assertFalse(self.env['nfe.xml.panel'].search_count([
            ('id', '=', nota.id), ('is_cancelled', '=', False)]))

    def test_falha_do_painel_nao_derruba_a_venda(self):
        """Erro: o painel quebrado não pode custar o cupom nem a venda."""
        Painel = type(self.env['nfe.xml.panel'])
        with patch.object(Painel, 'create',
                          side_effect=ValueError("painel fora do ar")), \
                self.assertLogs('odoo.addons.liber_pos_nfce.models.pos_order',
                                level='ERROR'):
            pedido, _focus = self._venda_com_cupom()
        self.assertEqual(pedido.nfce_status, 'autorizado')
        self.assertEqual(pedido.state, 'paid')
        self.assertFalse(self._painel())
