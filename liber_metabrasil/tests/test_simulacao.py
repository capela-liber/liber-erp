# -*- coding: utf-8 -*-
"""Simulated orders: the switch that makes dev and staging safe to test in.

Meta Brasil has no sandbox -- its testing URL is the live API -- so these
tests guard the one promise that matters: with the switch on, an order NEVER
reaches the network, while freight quotes still do. The mock sits one level
below the client (requests.request), because _request itself is what is
under test.
"""
import json
from unittest.mock import MagicMock, patch

from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged

REQUESTS = 'odoo.addons.liber_metabrasil.models.metabrasil_api.requests.request'


def _http(status=200, body=None):
    response = MagicMock()
    response.status_code = status
    response.json.return_value = body or {}
    response.text = json.dumps(body or {})
    return response


@tagged('post_install', '-at_install')
class TestMetabrasilSimulacao(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.printer = cls.env['res.partner'].create({
            'name': "Meta Brasil (simulação)", 'company_type': 'company'})
        cls.company.write({
            'metabrasil_enabled': True,
            'metabrasil_mode': 'test',
            'metabrasil_test_api_url': 'https://api.invalid/pod-api',
            'metabrasil_access_key': 'chave-teste',
            'metabrasil_partner_id': cls.printer.id,
            'metabrasil_simulate_orders': True,
            'metabrasil_auto_validate_picking': False,
            'metabrasil_send_status_mails': True,
        })
        cls.company.partner_id.write({
            'street': "Av. do Trabalho, 450", 'zip': '06700-930',
            'street2': "Vila Guilherme", 'city': "São Paulo"})
        cls.customer = cls.env['res.partner'].create({
            'name': "Leitora", 'street': "Rua A, 10", 'zip': '06730-000',
            'street2': "Centro", 'city': "Cotia"})
        cls.book = cls.env['product.product'].create({
            'name': "Livro Simulado", 'type': 'consu', 'is_storable': True,
            'list_price': 50.0, 'barcode': '9786583400111'})
        cls.api = cls.env['metabrasil.api']

    def _purchase(self, dest=None):
        return self.env['purchase.order'].create({
            'partner_id': self.printer.id,
            'company_id': self.company.id,
            'dest_address_id': dest and dest.id or False,
            'order_line': [(0, 0, {'product_id': self.book.id,
                                   'product_qty': 2, 'price_unit': 12.0})],
        })

    # -- the promise: orders never leave, reads still do -----------------
    def test_order_post_never_touches_the_network(self):
        with patch(REQUESTS) as net:
            code, data = self.api.post_order(
                self.company, {'codigoEncomenda': 'P00042'})
        net.assert_not_called()
        self.assertEqual(code, 200)
        self.assertTrue(data['simulado'])
        self.assertEqual(data['codigoEncomenda'], 'SIM-P00042')
        self.assertEqual(data['payload'], {'codigoEncomenda': 'P00042'})

    def test_unknown_write_is_simulated_by_default(self):
        """Allowlist, not blocklist: a write nobody thought of yet (the
        fiscal PATCH) is held back too."""
        with patch(REQUESTS) as net:
            code, data = self.api._request(
                self.company, 'PATCH', '/pedidos', {'danfe': 'x'})
        net.assert_not_called()
        self.assertEqual(code, 200)
        self.assertTrue(data['simulado'])

    def test_freight_quote_still_reaches_meta(self):
        with patch(REQUESTS, return_value=_http(200, {'shippingCarrier': []})) as net:
            code, _data = self.api.freight_rates(
                self.company, '06730-000',
                [{'preco': 1.0, 'quantidade': 1, 'referenciaISBN': 'x'}])
        self.assertEqual(code, 200)
        net.assert_called_once()
        self.assertIn('/fretes/06730000/rates/isbn', net.call_args.args[1])

    def test_switch_off_sends_for_real(self):
        self.company.metabrasil_simulate_orders = False
        with patch(REQUESTS, return_value=_http(200, {'codigoEncomenda': 'MB-9'})) as net:
            code, data = self.api.post_order(self.company, {'codigoEncomenda': 'P1'})
        net.assert_called_once()
        self.assertEqual((code, data.get('codigoEncomenda')), (200, 'MB-9'))

    def test_simulated_reference_is_never_queried(self):
        """Asking Meta about SIM-... would come back 'not found' and paint
        the order as an error."""
        with patch(REQUESTS) as net:
            code, _data = self.api.get_order(self.company, 'SIM-P00042')
        net.assert_not_called()
        self.assertEqual(code, 0)

    # -- the purchase order side -----------------------------------------
    def test_send_marks_order_and_keeps_payload(self):
        po = self._purchase(dest=self.customer)
        with patch(REQUESTS) as net:
            po._metabrasil_send()
        net.assert_not_called()
        self.assertTrue(po.metabrasil_simulated)
        self.assertTrue(po.metabrasil_sent)
        self.assertEqual(po.metabrasil_status, 'included')
        self.assertEqual(po.metabrasil_order_ref, 'SIM-' + po.name)
        attachment = self.env['ir.attachment'].search([
            ('res_model', '=', 'purchase.order'), ('res_id', '=', po.id)])
        self.assertEqual(len(attachment), 1)
        payload = json.loads(attachment.raw)
        self.assertEqual(payload['pedidoType'], 'DROP_SHIP')
        self.assertEqual(payload['cep_entrega'], '06730-000')

    def test_simulate_next_walks_the_ladder(self):
        po = self._purchase(dest=self.customer)
        with patch(REQUESTS):
            po._metabrasil_send()
        seen = []
        for _step in range(4):  # one more click than rungs: must stop, not fail
            po.action_metabrasil_simulate_next()
            seen.append(po.metabrasil_status)
        self.assertEqual(seen, ['printing', 'shipped', 'delivered', 'delivered'])

    def test_simulated_order_mails_nobody(self):
        """Status e-mails go to the real customer of a dropship; a simulated
        run must not reach them even with the e-mail switch on."""
        po = self._purchase(dest=self.customer)
        with patch(REQUESTS):
            po._metabrasil_send()
        template_cls = type(self.env['mail.template'])
        with patch.object(template_cls, 'send_mail') as send:
            po.action_metabrasil_simulate_next()  # -> printing
        send.assert_not_called()

    def test_simulate_next_refuses_a_real_order(self):
        self.company.metabrasil_simulate_orders = False
        po = self._purchase()
        with patch(REQUESTS, return_value=_http(200, {'codigoEncomenda': 'MB-1'})):
            po._metabrasil_send()
        self.assertFalse(po.metabrasil_simulated)
        with self.assertRaises(UserError):
            po.action_metabrasil_simulate_next()
