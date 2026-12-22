# -*- coding: utf-8 -*-
"""O SAC no banco: e-mail de verdade pelo gateway, envelope, vínculo,
modelos e assistente."""
from freezegun import freeze_time

from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, TransactionCase, tagged

DOMINIO = 'sac-teste.example.com'

EMAIL = """Return-Path: <{de}>
To: {para}
From: {nome} <{de}>
Subject: {assunto}
Message-ID: <{msgid}@cliente.example.com>
Date: Tue, 15 Dec 2026 10:00:00 -0300
MIME-Version: 1.0
Content-Type: text/plain; charset="utf-8"
Content-Transfer-Encoding: 8bit

{corpo}
"""


@tagged('post_install', '-at_install')
class TestSac(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        company = cls.env.company
        cls.dominio = cls.env['mail.alias.domain'].create({
            'name': DOMINIO, 'company_ids': [(4, company.id)]})
        company.alias_domain_id = cls.dominio
        cls.env['olist.account'].search([]).write({'active': False})
        cls.account = cls.env['olist.account'].create({
            'name': "Olist SAC", 'company_id': company.id,
            'token': "TOKEN-S", 'read_only': True, 'stock_reserve': 0})
        cls.account._sac_cria_alias_padrao()
        cls.livro = cls.env['product.product'].create({
            'name': "Livro do SAC", 'barcode': "9784444444445",
            'type': 'consu', 'is_storable': True, 'list_price': 50.0})
        wh = cls.env['stock.warehouse'].search(
            [('company_id', '=', company.id)], limit=1)
        cls.env['stock.quant'].sudo().create({
            'product_id': cls.livro.id,
            'location_id': wh.lot_stock_id.id,
            'inventory_quantity': 10,
        }).action_apply_inventory()
        cls.cliente = cls.env['res.partner'].create({'name': "Comprador S"})
        cls.operador = cls.env['res.users'].with_context(
            no_reset_password=True).create({
                'name': "Operadora do SAC", 'login': 'sac_operadora',
                'email': 'operadora@edlab.example.com',
                'group_ids': [(4, cls.env.ref('base.group_user').id),
                              (4, cls.env.ref(
                                  'liber_olist.group_olist_operador').id)]})

    def _pedido(self, numero, situacao='Aprovado', email='ana@cliente.example.com',
                data='2026-12-10', nota=False):
        vals = {
            'account_id': self.account.id, 'valor': 100.0,
            'olist_id': numero, 'numero': numero, 'situacao': situacao,
            'data_pedido': data, 'cliente_nome': "ANA BEATRIZ SOUZA",
            'cliente_email': email,
            'detalhe_lido_em': '2026-12-10 12:00:00',
            'line_ids': [(0, 0, {'codigo': self.livro.barcode,
                                 'descricao': "Livro", 'quantidade': 2,
                                 'valor_unitario': 50.0,
                                 'product_id': self.livro.id})]}
        if nota:
            painel = self.env['nfe.xml.panel'].create({
                'file': b"PHhtbC8+", 'file_name': "%s.xml" % numero,
                'olist_nota_id': nota, 'olist_account_id': self.account.id,
                'partner_id': self.cliente.id, 'danfe_no': nota,
                'file_create_date': data})
            self.env['nfe.xml.items'].create({
                'soc_xml_id': painel.id, 'ks_product_id': self.livro.id,
                'ks_product_name': "Livro", 'ks_product_qty': 2,
                'ks_price': 50.0, 'ks_product_barcode': self.livro.barcode})
            vals.update(id_nota_fiscal=nota, data_faturamento=data)
        return self.env['olist.order'].create(vals)

    def _recebe(self, assunto, corpo="Olá", de='ana@cliente.example.com',
                msgid='m1'):
        mensagem = EMAIL.format(
            de=de, para='sac@%s' % DOMINIO, nome="Ana", assunto=assunto,
            corpo=corpo, msgid=msgid)
        return self.env['mail.thread'].message_process(
            None, mensagem.encode('utf-8'))

    # ------------------------------------------------------------------

    def test_conta_nasce_com_o_sac_do_dominio(self):
        self.assertEqual(self.account.alias_email, 'sac@%s' % DOMINIO)
        self.assertEqual(self.account.alias_id.alias_model_id.model,
                         'olist.order')
        self.assertIn("'account_id': %d" % self.account.id,
                      self.account.alias_id.alias_defaults)

    def test_alias_ocupado_nao_e_roubado(self):
        """Segunda conta no mesmo domínio fica sem endereço (e sem erro)."""
        outra = self.env['olist.account'].create({
            'name': "Outra", 'company_id': self.env.company.id,
            'token': "TOKEN-O", 'read_only': True, 'stock_reserve': 0,
            'active': False})
        outra._sac_cria_alias_padrao()
        self.assertFalse(outra.alias_id)
        self.assertEqual(self.account.alias_name, 'sac')

    def test_cada_empresa_ganha_o_sac_do_seu_dominio(self):
        """Duas empresas, dois domínios: dois sac@, cada um no seu."""
        outra_empresa = self.env['res.company'].create({'name': "Selo Dois"})
        outro_dominio = self.env['mail.alias.domain'].create({
            'name': 'selo-dois.example.com',
            'company_ids': [(4, outra_empresa.id)]})
        outra_empresa.alias_domain_id = outro_dominio
        conta = self.env['olist.account'].create({
            'name': "Selo Dois", 'company_id': outra_empresa.id,
            'token': "TOKEN-2", 'read_only': True, 'stock_reserve': 0})
        conta._sac_cria_alias_padrao()
        self.assertEqual(conta.alias_email, 'sac@selo-dois.example.com',
                         "o domínio é o da empresa da conta, não o da ativa")
        self.assertEqual(self.account.alias_email, 'sac@%s' % DOMINIO)

    def test_email_com_numero_cai_no_pedido(self):
        pedido = self._pedido('5150')
        outro = self._pedido('5151')
        Avulso = self.env['olist.sac.avulso']
        antes = Avulso.search_count([])
        self._recebe("Pedido 5150 não chegou", de='outra@pessoa.example.com')
        self.assertEqual(Avulso.search_count([]), antes,
                         "achado o pedido, nada de e-mail sem pedido")
        self.assertIn("Pedido 5150 não chegou",
                      pedido.message_ids.mapped('subject'))
        self.assertTrue(pedido.sac_pendente)
        self.assertTrue(pedido.sac_entrada_em)
        self.assertFalse(outro.sac_pendente)

    def test_sem_numero_vale_o_email_do_comprador(self):
        velho = self._pedido('6001', situacao='Entregue', data='2026-12-12',
                             email='bia@cliente.example.com')
        aberto = self._pedido('6002', data='2026-11-20',
                              email='bia@cliente.example.com')
        self.assertTrue(aberto.monitor_em_andamento)
        self.assertFalse(velho.monitor_em_andamento)
        self._recebe("Cadê meu livro?", de='BIA@cliente.example.com',
                     msgid='m2')
        self.assertTrue(aberto.sac_pendente,
                        "o aberto ganha do entregue, mesmo mais antigo")
        self.assertFalse(velho.sac_pendente)

    def test_responsavel_da_conta_passa_a_seguir(self):
        self.account.sac_responsavel_id = self.operador
        pedido = self._pedido('7001')
        self._recebe("Sobre o pedido 7001", msgid='m3')
        self.assertIn(self.operador.partner_id,
                      pedido.message_partner_ids)

    def test_email_sem_pedido_e_vinculo(self):
        self._recebe("Dúvida sobre frete", de='zeca@nenhum.example.com',
                     corpo="Vocês entregam em Manaus?", msgid='m4')
        avulso = self.env['olist.sac.avulso'].search(
            [('email_from', 'ilike', 'zeca@nenhum.example.com')])
        self.assertEqual(len(avulso), 1)
        self.assertEqual(avulso.name, "Dúvida sobre frete")
        self.assertEqual(avulso.account_id, self.account)
        self.assertEqual(avulso.state, 'novo')

        with self.assertRaises(UserError):
            avulso.action_vincular()

        pedido = self._pedido('8001')
        avulso.order_id = pedido
        avulso.with_user(self.operador).action_vincular()
        self.assertEqual(avulso.state, 'vinculado')
        self.assertIn("Vocês entregam em Manaus?",
                      " ".join(pedido.message_ids.mapped('body')),
                      "a conversa mudou para o histórico do pedido")
        self.assertTrue(pedido.sac_pendente)

    def test_baixa_no_email_sem_pedido(self):
        """Atendido sem pedido: baixa em lote, baixa pela resposta, e o
        cliente que volta a escrever reabre."""
        for i, de in enumerate(('a@nenhum.example.com', 'b@nenhum.example.com',
                                'c@nenhum.example.com')):
            self._recebe("Pergunta %d" % i, de=de, msgid='bx%d' % i)
        Avulso = self.env['olist.sac.avulso']
        a, b, c = [Avulso.search([('email_from', 'ilike', x)]) for x in
                   ('a@nenhum', 'b@nenhum', 'c@nenhum')]

        (a | b).with_user(self.operador).action_dar_baixa()
        self.assertEqual((a | b).mapped('state'), ['baixado', 'baixado'])
        self.assertEqual(a.baixa_por, self.operador)
        self.assertTrue(a.baixa_em)

        # Responder ao cliente daqui mesmo é a baixa; nota interna, não.
        c.with_user(self.operador).message_post(
            body="Só uma nota", message_type='comment',
            subtype_xmlid='mail.mt_note')
        self.assertEqual(c.state, 'novo')
        c.with_user(self.operador).message_post(
            body="Entregamos, sim: 5 a 8 dias úteis.",
            message_type='comment', subtype_xmlid='mail.mt_comment')
        self.assertEqual(c.state, 'baixado')
        self.assertEqual(c.baixa_por, self.operador)

        # O cliente voltou: de novo na fila.
        cliente = self.env['res.partner'].create(
            {'name': "Cliente A", 'email': 'a@nenhum.example.com'})
        a.message_post(body="E o frete?", message_type='email',
                       author_id=cliente.id, subtype_xmlid='mail.mt_comment')
        self.assertEqual(a.state, 'novo')
        self.assertFalse(a.baixa_por)

        # Spam descartado não reabre a cada propaganda nova.
        b.action_reabrir()
        b.action_descartar()
        b.message_post(body="Promoção!", message_type='email',
                       author_id=cliente.id, subtype_xmlid='mail.mt_comment')
        self.assertEqual(b.state, 'descartado')

    def test_atividades_no_pedido_e_no_email_sem_pedido(self):
        """O "job" da casa: quem atende agenda atividade no pedido e no
        e-mail sem pedido, e o filtro "Minhas atividades" acha."""
        pedido = self._pedido('ATV-1')
        pedido.with_user(self.operador).activity_schedule(
            'mail.mail_activity_data_todo', summary="Ligar para a cliente",
            user_id=self.operador.id)
        self.assertEqual(pedido.activity_ids.summary, "Ligar para a cliente")
        minhas = self.env['olist.order'].with_user(self.operador).search(
            [('activity_user_id', '=', self.operador.id)])
        self.assertIn(pedido, minhas)

        self._recebe("Pergunta", de='e@nenhum.example.com', msgid='atv')
        avulso = self.env['olist.sac.avulso'].search(
            [('email_from', 'ilike', 'e@nenhum')])
        avulso.with_user(self.operador).activity_schedule(
            'mail.mail_activity_data_todo', summary="Descobrir o pedido")
        self.assertEqual(len(avulso.activity_ids), 1)

    def test_funcionario_comum_nao_da_baixa(self):
        self._recebe("Pergunta", de='d@nenhum.example.com', msgid='bxd')
        avulso = self.env['olist.sac.avulso'].search(
            [('email_from', 'ilike', 'd@nenhum')])
        comum = self.env['res.users'].with_context(
            no_reset_password=True).create({
                'name': "Só lê", 'login': 'bx_comum',
                'group_ids': [(4, self.env.ref('base.group_user').id)]})
        with self.assertRaises(AccessError):
            avulso.with_user(comum).action_dar_baixa()

    def test_resposta_tira_o_envelope_e_a_nota_nao(self):
        pedido = self._pedido('9001')
        self._recebe("Pedido 9001", msgid='m5')
        self.assertTrue(pedido.sac_pendente)
        pedido.with_user(self.operador).message_post(
            body="Nota interna", message_type='comment',
            subtype_xmlid='mail.mt_note')
        self.assertTrue(pedido.sac_pendente, "nota interna não é resposta")
        pedido.with_user(self.operador).message_post(
            body="Já saiu!", message_type='comment',
            subtype_xmlid='mail.mt_comment')
        self.assertFalse(pedido.sac_pendente)
        self.assertTrue(pedido.sac_respondido_em)

    def test_resposta_sai_sem_moldura(self):
        pedido = self._pedido('9101')
        pedido.message_subscribe(partner_ids=self.cliente.ids)
        self.cliente.email = 'comprador@cliente.example.com'
        mensagem = pedido.with_user(self.operador).message_post(
            body="Seu livro saiu", message_type='comment',
            subtype_xmlid='mail.mt_comment', partner_ids=self.cliente.ids)
        correio = self.env['mail.mail'].sudo().search(
            [('mail_message_id', '=', mensagem.id)])
        self.assertTrue(correio)
        self.assertNotIn('o_layout', correio[0].body_html or '',
                         "a resposta do SAC é e-mail de gente")

    def test_respondido_por_fora(self):
        pedido = self._pedido('9201')
        self._recebe("Pedido 9201", msgid='m6')
        pedido.with_user(self.operador).action_sac_respondido()
        self.assertFalse(pedido.sac_pendente)
        self.assertIn("respondido fora do e-mail",
                      " ".join(pedido.message_ids.mapped('body')))

    def test_funcionario_comum_nao_vincula(self):
        comum = self.env['res.users'].with_context(
            no_reset_password=True).create({
                'name': "Só leitura", 'login': 'sac_comum',
                'group_ids': [(4, self.env.ref('base.group_user').id)]})
        avulso = self.env['olist.sac.avulso'].create({
            'name': "x", 'account_id': self.account.id})
        avulso.with_user(comum).read(['name'])
        with self.assertRaises(AccessError):
            avulso.with_user(comum).write({'state': 'descartado'})

    @freeze_time('2026-12-17')
    def test_modelo_de_backorder_com_previsao(self):
        """O caso do dono: pedido desmembrado, segunda remessa em D+2."""
        pedido = self._pedido('BO-1', nota='999', data='2026-12-15')
        pedido._import_to_odoo()
        entrega = pedido.sale_order_id.picking_ids
        entrega.move_ids.quantity = 1
        entrega.move_ids.picked = True
        res = entrega.button_validate()
        if isinstance(res, dict) and res.get('res_model'):
            self.env[res['res_model']].with_context(
                res['context']).create({}).process()
        self.assertEqual(pedido.monitor_etapa, 'saiu_parcial')
        self.assertEqual(pedido.sac_itens_pendentes, "1 × Livro do SAC",
                         "na segunda remessa vai só o que ficou")
        linha = pedido.line_ids
        self.assertEqual(linha.quantidade, 2)
        self.assertEqual(linha.sac_falta_enviar, 1,
                         "na aba Itens, o ícone vermelho: falta 1 dos 2")
        acao = linha.action_sac_previsao_estoque()
        self.assertEqual(acao['context']['active_id'], self.livro.id,
                         "o clique abre a previsão do estoque do livro")

        modelo = self.env.ref('liber_olist_sac.mail_template_sac_backorder')
        assistente = Form(self.env['olist.sac.responder'].with_user(
            self.operador).with_context(default_order_id=pedido.id))
        self.assertEqual(assistente.template_id, modelo,
                         "pedido que saiu parcial já abre no modelo de backorder")
        self.assertEqual(assistente.previsao_tipo, '2',
                         "a conta propõe D+2 por padrão")
        self.assertEqual(str(assistente.previsao_data), '2026-12-21',
                         "D+2 de quinta é segunda")
        acao = assistente.save().action_abrir_email()
        self.assertEqual(pedido.sac_previsao_dias, 2)
        self.assertEqual(str(pedido.sac_previsao_data), '2026-12-21')
        self.assertEqual(acao['res_model'], 'mail.compose.message')

        corpo = modelo._render_field('body_html', pedido.ids)[pedido.id]
        self.assertIn('BO-1', corpo)
        self.assertIn('duas remessas', corpo)
        self.assertIn('de 2 dias úteis', corpo)
        self.assertNotIn('D+', corpo, 'o cliente não lê código da casa')
        self.assertIn('Livro do SAC', corpo)
        self.assertIn('Ana', corpo, "trata o cliente pelo primeiro nome")
        assunto = modelo._render_field('subject', pedido.ids)[pedido.id]
        self.assertEqual(assunto, "Seu pedido BO-1 vai em duas remessas")

        compositor = Form(self.env['mail.compose.message'].with_user(
            self.operador).with_context(acao['context']))
        compositor.save().action_send_mail()
        self.assertFalse(pedido.sac_pendente)
        self.assertTrue(pedido.message_ids.filtered(
            lambda m: m.subject == "Seu pedido BO-1 vai em duas remessas"),
            "o e-mail montado pelo modelo ficou no histórico")

    @freeze_time('2026-12-17')
    def test_outro_prazo_e_modelo_sem_previsao(self):
        pedido = self._pedido('AT-1')
        assistente = Form(self.env['olist.sac.responder'].with_context(
            default_order_id=pedido.id))
        assistente.template_id = self.env.ref(
            'liber_olist_sac.mail_template_sac_atraso')
        assistente.previsao_tipo = 'n'
        assistente.previsao_dias = 5
        self.assertEqual(str(assistente.previsao_data), '2026-12-24')
        assistente.save().action_abrir_email()
        self.assertEqual(pedido.sac_previsao_dias, 5)

        sem = self._pedido('RT-1')
        assistente = Form(self.env['olist.sac.responder'].with_context(
            default_order_id=sem.id))
        assistente.template_id = self.env.ref(
            'liber_olist_sac.mail_template_sac_rastreio')
        assistente.save().action_abrir_email()
        self.assertFalse(sem.sac_previsao_data,
                         "modelo que não fala de prazo não promete nada")

    @freeze_time('2026-12-17')
    def test_modelo_escolhido_direto_no_email(self):
        """Pelo "Enviar mensagem" > tela cheia, sem o assistente: o modelo que
        promete prazo usa o padrão da conta, e a promessa fica gravada."""
        pedido = self._pedido('CP-1')
        self.assertFalse(pedido.sac_previsao_data)
        modelo = self.env.ref('liber_olist_sac.mail_template_sac_atraso')
        compositor = Form(self.env['mail.compose.message'].with_user(
            self.operador).with_context(
            default_model='olist.order', default_res_ids=pedido.ids,
            default_composition_mode='comment',
            default_subtype_xmlid='mail.mt_comment'))
        compositor.template_id = modelo
        self.assertIn('de 2 dias úteis', compositor.body,
                      "o padrão da conta, e não prazo zero")
        from odoo.tools import format_date
        self.assertIn(format_date(self.env, '2026-12-21'), compositor.body,
                      "com a data: D+2 de quinta é segunda")
        compositor.save().action_send_mail()
        self.assertEqual(pedido.sac_previsao_dias, 2)
        self.assertEqual(str(pedido.sac_previsao_data), '2026-12-21',
                         "o que foi prometido fica no pedido")

        # O que já estava prometido não é sobrescrito pelo padrão.
        pedido.sac_previsao_dias, pedido.sac_previsao_data = 5, '2026-12-24'
        compositor = Form(self.env['mail.compose.message'].with_user(
            self.operador).with_context(
            default_model='olist.order', default_res_ids=pedido.ids,
            default_composition_mode='comment',
            default_subtype_xmlid='mail.mt_comment'))
        compositor.template_id = modelo
        self.assertIn('de 5 dias úteis', compositor.body)
        compositor.save().action_send_mail()
        self.assertEqual(pedido.sac_previsao_dias, 5)

    def test_campo_de_modelo_a_vista_no_email_do_pedido(self):
        arch = self.env['mail.compose.message'].get_view(
            self.env.ref('mail.email_compose_message_wizard_form').id)['arch']
        self.assertIn('Modelo de resposta', arch)

    def test_previsao_padrao_negativa_e_recusada(self):
        from odoo.exceptions import ValidationError
        with self.assertRaises(ValidationError):
            self.account.sac_previsao_dias = -1

    def test_todos_os_modelos_renderizam(self):
        pedido = self._pedido('R-1')
        modelos = self.env['mail.template'].search([('olist_sac', '=', True)])
        self.assertGreaterEqual(len(modelos), 4)
        for modelo in modelos:
            corpo = modelo._render_field('body_html', pedido.ids)[pedido.id]
            self.assertIn('R-1', corpo, modelo.name)

    def test_migracao_tira_d_mais_dos_modelos_gravados(self):
        """Os modelos são noupdate: a migração troca o "D+N" já gravado
        pelo prazo por extenso, sem tocar no resto do texto da casa."""
        import importlib.util
        from odoo.modules.module import get_module_path
        caminho = get_module_path('liber_olist_sac') + \
            '/migrations/19.0.1.2.2/post-migrate.py'
        spec = importlib.util.spec_from_file_location('mig_sac_d', caminho)
        mig = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mig)

        modelo = self.env.ref('liber_olist_sac.mail_template_sac_backorder')
        velho = ('<p>Texto da casa. Previsão <strong>D+<t t-out='
                 '"object.sac_previsao_efetiva_dias"/></strong>.</p>')
        modelo.body_html = velho
        self.env.flush_all()
        mig.migrate(self.env.cr, '19.0.1.2.1')
        self.env.invalidate_all()
        self.assertNotIn('D+', modelo.body_html)
        self.assertIn('object.sac_previsao_texto', modelo.body_html)
        self.assertIn('Texto da casa.', modelo.body_html)
