# -*- coding: utf-8 -*-
"""O acompanhamento no banco: compute guardado, prazos da conta, cron."""
from freezegun import freeze_time

from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestMonitor(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['olist.account'].search([]).write({'active': False})
        cls.account = cls.env['olist.account'].create({
            'name': "Olist Monitor", 'company_id': cls.env.company.id,
            'token': "TOKEN-M", 'read_only': True, 'stock_reserve': 0})
        cls.livro = cls.env['product.product'].create({
            'name': "Livro do Monitor", 'barcode': "9783333333338",
            'type': 'consu', 'is_storable': True, 'list_price': 50.0})
        cls.wh = cls.env['stock.warehouse'].search(
            [('company_id', '=', cls.env.company.id)], limit=1)
        cls.env['stock.quant'].sudo().create({
            'product_id': cls.livro.id,
            'location_id': cls.wh.lot_stock_id.id,
            'inventory_quantity': 10,
        }).action_apply_inventory()
        cls.cliente = cls.env['res.partner'].create({'name': "Comprador M"})

    def _pedido(self, olist_id, situacao, nota=False, data='2026-12-10',
                valor=100.0, frete=0.0, faturado=False):
        vals = {
            'account_id': self.account.id, 'valor': valor,
            'valor_frete': frete, 'olist_id': olist_id, 'numero': olist_id,
            'situacao': situacao, 'data_pedido': data,
            'detalhe_lido_em': '2026-12-10 12:00:00',
            'line_ids': [(0, 0, {'codigo': self.livro.barcode,
                                 'descricao': "Livro", 'quantidade': 2,
                                 'valor_unitario': 50.0,
                                 'product_id': self.livro.id})]}
        if nota:
            painel = self.env['nfe.xml.panel'].create({
                'file': b"PHhtbC8+", 'file_name': "%s.xml" % olist_id,
                'olist_nota_id': nota, 'olist_account_id': self.account.id,
                'partner_id': self.cliente.id, 'danfe_no': nota,
                'file_create_date': faturado or data})
            self.env['nfe.xml.items'].create({
                'soc_xml_id': painel.id, 'ks_product_id': self.livro.id,
                'ks_product_name': "Livro", 'ks_product_qty': 2,
                'ks_price': 50.0, 'ks_product_barcode': self.livro.barcode})
            vals.update(id_nota_fiscal=nota, data_faturamento=faturado or data)
        return self.env['olist.order'].create(vals)

    @freeze_time('2026-12-12')
    def test_caminho_do_pedido_pelas_provas(self):
        """Caminho feliz: sem nota → nota → pacote validado → entregue."""
        pedido = self._pedido('M-1', 'Aprovado', data='2026-12-11')
        self.assertEqual(pedido.monitor_etapa, 'pago_sem_nota')
        self.assertFalse(pedido.monitor_atrasado)
        self.assertTrue(pedido.monitor_em_andamento)

        com_nota = self._pedido('M-2', 'Aprovado', nota='802',
                                data='2026-12-07')
        self.assertEqual(com_nota.monitor_etapa, 'nota_sem_pacote',
                         "nota sem entrega nenhuma já é pacote por validar")
        com_nota._import_to_odoo()
        self.assertEqual(com_nota.monitor_etapa, 'nota_sem_pacote',
                         "a entrega Pronta ainda não é pacote saído")
        self.assertTrue(com_nota.monitor_atrasado,
                        "nota de segunda, sábado: passou de 1 dia útil")
        for entrega in com_nota.sale_order_id.picking_ids:
            for move in entrega.move_ids:
                move.quantity = move.product_uom_qty
                move.picked = True
            entrega.button_validate()
        self.assertEqual(com_nota.monitor_etapa, 'saiu',
                         "validar a entrega é a prova de que saiu — mesmo "
                         "com o Olist ainda dizendo Aprovado")
        self.assertFalse(com_nota.monitor_atrasado)
        self.assertEqual(com_nota.monitor_gravidade, '5_sem_confirmacao',
                         "saiu da casa: fechado, só falta o Olist confirmar")
        self.assertFalse(com_nota.monitor_em_andamento,
                         "e por isso sai da fila de quem atende")
        com_nota.situacao = 'Entregue'
        self.assertEqual(com_nota.monitor_etapa, 'entregue')
        self.assertEqual(com_nota.monitor_gravidade, '6_encerrado')
        self.assertFalse(com_nota.monitor_em_andamento)

    @freeze_time('2026-12-12')
    def test_prazo_da_conta_recalcula_os_pedidos(self):
        pedido = self._pedido('M-3', 'Aprovado', data='2026-12-09')
        self.assertTrue(pedido.monitor_atrasado, "3 dias com prazo de 1")
        self.account.monitor_prazo_nota = 5
        self.assertFalse(pedido.monitor_atrasado,
                         "mudar o prazo na conta vale na hora")

    @freeze_time('2026-12-12')
    def test_especial_pelo_valor_com_e_sem_frete(self):
        """Borda: o pedido que só passa de R$ 600 por causa do frete."""
        pedido = self._pedido('M-4', 'Aprovado', valor=620.0, frete=40.0)
        comum = self._pedido('M-5', 'Aprovado', valor=599.99)
        self.assertTrue(pedido.monitor_especial)
        self.assertFalse(comum.monitor_especial)
        self.account.monitor_especial_com_frete = False
        self.assertFalse(pedido.monitor_especial,
                         "sem o frete são R$ 580: deixa de ser especial")
        self.account.write({'monitor_especial_com_frete': True,
                            'monitor_valor_especial': 0})
        self.assertFalse(pedido.monitor_especial, "zero desliga o especial")

    def test_cron_refaz_os_dias_quando_o_calendario_anda(self):
        with freeze_time('2026-12-11'):
            pedido = self._pedido('M-6', 'Aprovado', data='2026-12-10')
            self.assertEqual(pedido.monitor_dias, 1)
            self.assertFalse(pedido.monitor_atrasado)
            entregue = self._pedido('M-7', 'Entregue', data='2026-12-01')
            self.env.flush_all()
        with freeze_time('2026-12-15'):
            self.assertEqual(pedido.monitor_dias, 1,
                             "sem o cron o número guardado fica velho")
            self.env['olist.order'].cron_monitor_refresh()
            self.assertEqual(pedido.monitor_dias, 5)
            self.assertTrue(pedido.monitor_atrasado)
            self.assertEqual(entregue.monitor_etapa, 'entregue')

    @freeze_time('2026-12-12')
    def test_gravidade_segue_a_espera_do_cliente(self):
        recente = self._pedido('M-10', 'Aprovado', data='2026-12-11')
        velho = self._pedido('M-11', 'Aprovado', data='2026-12-02')
        nao_pagou = self._pedido('M-12', 'Em aberto', data='2026-11-01')
        self.assertEqual(recente.monitor_gravidade, '3_no_prazo')
        self.assertEqual(velho.monitor_gravidade, '1_critico')
        self.assertEqual(velho.monitor_espera, 10)
        self.assertIn("10 dias", velho.monitor_motivo)
        self.assertEqual(nao_pagou.monitor_gravidade, '4_aguardando_cliente')
        self.account.monitor_critico_espera = 15
        self.assertEqual(velho.monitor_gravidade, '2_alerta',
                         "o limite do crítico é da conta e vale na hora")
        grupos = self.env['olist.order'].read_group(
            [('id', 'in', (recente + velho + nao_pagou).ids)],
            ['id'], ['monitor_gravidade'])
        self.assertEqual(
            [g['monitor_gravidade'] for g in grupos],
            ['2_alerta', '3_no_prazo', '4_aguardando_cliente'],
            "os grupos saem na ordem da urgência")

    @freeze_time('2026-12-12')
    def test_baixa_manual_tira_da_fila_e_reabre(self):
        """O carrinho que ninguém pagou: baixa, reabrir, e a volta sozinha
        quando o Olist muda a situação."""
        pedido = self._pedido('M-20', 'Em aberto', data='2026-10-01')
        self.assertEqual(pedido.monitor_gravidade, '4_aguardando_cliente')
        pedido.action_monitor_baixa()
        self.assertEqual(pedido.monitor_gravidade, '6_encerrado')
        self.assertFalse(pedido.monitor_em_andamento)
        self.assertEqual(pedido.monitor_baixa_por, self.env.user)
        self.assertIn("Baixa manual", pedido.monitor_motivo)
        self.assertEqual(pedido.monitor_etapa, 'aguardando_pagamento',
                         "a etapa continua dizendo o que o pedido é")
        self.assertTrue(pedido.active, "dar baixa não arquiva")

        pedido.action_monitor_reabrir()
        self.assertEqual(pedido.monitor_gravidade, '4_aguardando_cliente')
        self.assertTrue(pedido.monitor_em_andamento)

        pedido.action_monitor_baixa()
        pedido.write({'situacao': 'Em aberto'})
        self.assertTrue(pedido.monitor_baixa,
                        "a releitura com a MESMA situação não derruba a baixa")
        pedido.write({'situacao': 'Aprovado'})
        self.assertFalse(pedido.monitor_baixa,
                         "o cliente pagou: fato novo, o pedido volta à fila")
        self.assertEqual(pedido.monitor_gravidade, '1_critico')

    def test_baixa_pelo_menu_acoes(self):
        """A ação do menu Ações, como a tela a chama: com os ids marcados."""
        pedidos = (self._pedido('M-22', 'Em aberto', data='2026-10-01')
                   | self._pedido('M-23', 'Em aberto', data='2026-10-02'))
        acao = self.env.ref('liber_olist_monitor.action_server_monitor_baixa')
        self.assertEqual(acao.binding_view_types, 'list,form')
        acao.with_context(active_model='olist.order',
                          active_ids=pedidos.ids).run()
        self.assertEqual(pedidos.mapped('monitor_baixa'), [True, True])
        self.env.ref('liber_olist_monitor.action_server_monitor_reabrir'
                     ).with_context(active_model='olist.order',
                                    active_ids=pedidos.ids).run()
        self.assertEqual(pedidos.mapped('monitor_baixa'), [False, False])

    def test_funcionario_comum_nao_da_baixa(self):
        from odoo.exceptions import AccessError
        usuario = self.env['res.users'].with_context(
            no_reset_password=True).create({
                'name': "Leitor sem Baixa", 'login': 'monitor_sem_baixa',
                'group_ids': [(4, self.env.ref('base.group_user').id)]})
        pedido = self._pedido('M-21', 'Em aberto', data='2026-10-01')
        with self.assertRaises(AccessError):
            pedido.with_user(usuario).action_monitor_baixa()
        self.assertFalse(pedido.monitor_baixa)

    def test_prazo_negativo_e_recusado(self):
        with self.assertRaises(ValidationError):
            self.account.monitor_prazo_entrega = -1
        with self.assertRaises(ValidationError):
            self.account.monitor_valor_especial = -10
        with self.assertRaises(ValidationError):
            self.account.monitor_critico_espera = -1

    @freeze_time('2026-12-12')
    def test_funcionario_comum_le_o_acompanhamento(self):
        """Segurança: o perfil de todo dia lê os campos novos e não escreve
        os prazos da conta."""
        from odoo.exceptions import AccessError
        login = 'monitor_leitor'
        usuario = self.env['res.users'].with_context(
            no_reset_password=True).create({
                'name': "Leitor do Monitor", 'login': login,
                'group_ids': [(4, self.env.ref('base.group_user').id)]})
        pedido = self._pedido('M-8', 'Aprovado', data='2026-12-01')
        self.env.flush_all()
        self.env.invalidate_all()
        visto = self.env['olist.order'].with_user(usuario).search(
            [('monitor_atrasado', '=', True), ('id', '=', pedido.id)])
        self.assertEqual(visto.monitor_etapa, 'pago_sem_nota')
        with self.assertRaises(AccessError):
            self.account.with_user(usuario).write({'monitor_prazo_nota': 9})

    @freeze_time('2026-12-14')
    def test_despacho_com_falta_vira_saiu_parcial(self):
        """Backorder: saiu 1 de 2, o resto espera - etapa própria (14/12/2026)."""
        pedido = self._pedido('M-BO', 'Aprovado', nota='899',
                              data='2026-12-11')
        pedido._import_to_odoo()
        entrega = pedido.sale_order_id.picking_ids
        entrega.move_ids.quantity = 1
        entrega.move_ids.picked = True
        res = entrega.button_validate()
        if isinstance(res, dict) and res.get('res_model'):
            self.env[res['res_model']].with_context(
                res['context']).create({}).process()
        backorder = pedido.sale_order_id.picking_ids - entrega
        self.assertTrue(backorder.backorder_id, "a backorder nasceu")
        self.assertEqual(pedido.monitor_etapa, 'saiu_parcial')
        self.assertTrue(pedido.monitor_em_andamento)
        self.assertIn("falta enviar", pedido.monitor_motivo)
        for move in backorder.move_ids:
            move.quantity = move.product_uom_qty
            move.picked = True
        backorder.button_validate()
        self.assertEqual(pedido.monitor_etapa, 'saiu',
                         "o resto saiu: volta a ser pacote saído")

    @freeze_time('2026-12-12')
    def test_cor_no_quadro_segue_a_gravidade(self):
        """A cor guardada acompanha a gravidade, inclusive na baixa manual."""
        pedido = self._pedido('M-COR', 'Aprovado', data='2026-12-01')
        self.assertEqual(pedido.monitor_gravidade, '1_critico')
        self.assertEqual(pedido.monitor_cor, 1, "Crítico é vermelho")
        pedido.action_monitor_baixa()
        self.assertEqual(pedido.monitor_gravidade, '6_encerrado')
        self.assertEqual(pedido.monitor_cor, 0,
                         "baixa manual tira a cor junto com a urgência")
        acao = self.env.ref('liber_olist_monitor.action_olist_monitor')
        self.assertIn('kanban', acao.view_ids.mapped('view_mode'),
                      "o quadro está entre as visões do Acompanhamento")

    def test_colunas_do_quadro_sao_da_equipe(self):
        """Sem coluna de fábrica; a equipe cria, a vazia aparece, mover não
        muda etapa nem gravidade."""
        Coluna = self.env['olist.order.coluna']
        self.assertFalse(self.env['ir.model.data'].search([
            ('model', '=', 'olist.order.coluna')]),
            "o módulo não traz coluna nenhuma")
        Coluna.search([]).unlink()  # as que a equipe já criou nesta base
        operador = self.env['res.users'].with_context(
            no_reset_password=True).create({
                'name': "Operador das colunas", 'login': 'col_operador',
                'group_ids': [(4, self.env.ref('base.group_user').id),
                              (4, self.env.ref(
                                  'liber_olist.group_olist_operador').id)]})
        responder = Coluna.with_user(operador).create({'name': "A responder"})
        esperando = Coluna.with_user(operador).create({'name': "Esperando livro"})
        pedido = self._pedido('M-COL', 'Aprovado', data='2026-12-11')
        etapa, gravidade = pedido.monitor_etapa, pedido.monitor_gravidade
        pedido.with_user(operador).monitor_coluna_id = responder
        self.assertEqual(pedido.monitor_coluna_id, responder)
        self.assertEqual((pedido.monitor_etapa, pedido.monitor_gravidade),
                         (etapa, gravidade), "a coluna não mexe na regra")
        grupos = self.env['olist.order'].with_context(
            read_group_expand=True).formatted_read_group(
            [('id', '=', pedido.id)], ['monitor_coluna_id'], ['__count'])
        nomes = [g['monitor_coluna_id'] and g['monitor_coluna_id'][1]
                 for g in grupos]
        self.assertIn("Esperando livro", nomes,
                      "a coluna vazia aparece no quadro, como no Projeto")
        esperando.unlink()
        responder.unlink()
        self.assertFalse(pedido.monitor_coluna_id,
                         "apagar a coluna só solta o cartão")

    def test_funcionario_comum_nao_cria_coluna(self):
        comum = self.env['res.users'].with_context(
            no_reset_password=True).create({
                'name': "Só lê", 'login': 'col_comum',
                'group_ids': [(4, self.env.ref('base.group_user').id)]})
        with self.assertRaises(AccessError):
            self.env['olist.order.coluna'].with_user(comum).create(
                {'name': "Minha"})

    def test_quadro_abre_com_os_sem_coluna_a_mostra(self):
        """Todo pedido nasce sem coluna: o quadro não pode abrir com eles
        dobrados (o padrão do Odoo para o grupo vazio)."""
        pedido = self._pedido('M-SEMCOL', 'Aprovado', data='2026-12-11')
        self.env['olist.order.coluna'].create({'name': "A responder"})
        Pedido = self.env['olist.order'].with_context(read_group_expand=True)
        res = Pedido.web_read_group(
            [('id', '=', pedido.id)], ['monitor_coluna_id'], ['__count'],
            auto_unfold=True, unfold_read_specification={'numero': {}})
        sem = [g for g in res['groups'] if not g['monitor_coluna_id']]
        self.assertEqual(len(sem), 1)
        self.assertEqual([r['numero'] for r in sem[0]['__records']],
                         ['M-SEMCOL'])
        # Dobrado à mão, fica dobrado.
        res = Pedido.web_read_group(
            [('id', '=', pedido.id)], ['monitor_coluna_id'], ['__count'],
            auto_unfold=True, unfold_read_specification={'numero': {}},
            opening_info=[{'value': False, 'folded': True}])
        sem = [g for g in res['groups'] if not g['monitor_coluna_id']]
        self.assertNotIn('__records', sem[0])

    @freeze_time('2026-12-14')
    def test_mudar_o_prazo_na_conta_refaz_a_gravidade(self):
        """O tempo é da conta: mexer nele reclassifica os pedidos."""
        pedido = self._pedido('M-BO2', 'Aprovado', nota='898',
                              data='2026-12-01')
        pedido._import_to_odoo()
        entrega = pedido.sale_order_id.picking_ids
        entrega.move_ids.quantity = 1
        entrega.move_ids.picked = True
        res = entrega.button_validate()
        if isinstance(res, dict) and res.get('res_model'):
            self.env[res['res_model']].with_context(
                res['context']).create({}).process()
        self.assertEqual(pedido.monitor_gravidade, '3_no_prazo')
        with freeze_time('2026-12-20'):
            self.account.monitor_prazo_backorder = 3
            self.assertEqual(pedido.monitor_gravidade, '2_alerta')
            self.account.monitor_critico_backorder = 5
            self.assertEqual(pedido.monitor_gravidade, '1_critico')
