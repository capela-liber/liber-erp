/** @odoo-module **/
import { registry } from "@web/core/registry";

/* OS DOIS PERFIS DE QUEM ESTÁ NA PRAÇA, cada um na tela dele.
 *
 * O que se prova aqui não é o que o ORM já sabe -- que grupo tem que direito
 * --, e sim o que só a tela responde: qual menu aparece dentro do aplicativo,
 * qual botão de cabeçalho existe, qual aba do formulário foi desenhada. Foi um
 * tour que pegou o Access Error do Editorial nas compras, e é a mesma ideia:
 * o ORM mede o que o teste pediu, a tela mede o que a tela pede.
 *
 * Os rótulos estão em PORTUGUÊS porque os usuários do tour nascem em pt_BR --
 * é assim que a tela chega para quem trabalha o evento. */

registry.category("web_tour.tours").add("fair_operator_tour", {
    url: "/odoo",
    steps: () => [
        {
            // A HOME DA ATENDENTE é o balcão (14/11/2026, pedido do dono: "a
            // atendente nem deveria ver o ícone Eventos, somente o Ponto de
            // Venda"). Nem o Eventos, nem o app aberto da casa. Positivo e
            // negativo no mesmo gatilho, para o "não" não passar com a home
            // ainda vazia.
            trigger: "body:has(.o_app[data-menu-xmlid='point_of_sale.menu_point_root']):not(:has(.o_app[data-menu-xmlid='liber_fairs.menu_fairs_root'])):not(:has(.o-app-menu-item__name[title='App da casa']))",
            content: "Na home da atendente, o Ponto de Venda e mais nada da feira",
        },
        {
            trigger: ".o_app[data-menu-xmlid='point_of_sale.menu_point_root']",
            content: "Ela entra pelo balcão",
            run: "click",
        },
        {
            // Só o caixa dela, entre os caixas da casa.
            trigger: ".o_kanban_record:contains('Operadora da Praça')",
            content: "O caixa dela está lá",
        },
        {
            trigger: ".o_kanban_view:not(:has(.o_kanban_record:contains('Gerente da Praça')))",
            content: "O do supervisor, não",
        },
    ],
});

registry.category("web_tour.tours").add("fair_lead_tour", {
    url: "/odoo",
    steps: () => [
        {
            // A HOME DA PRAÇA (14/11/2026): o app aberto a todo usuário
            // interno, criado pelo teste, não aparece para quem só trabalha
            // a feira. Positivo e negativo no mesmo gatilho, para o "não"
            // não passar com a home ainda vazia.
            trigger: "body:has(.o_app[data-menu-xmlid='liber_fairs.menu_fairs_root']):not(:has(.o-app-menu-item__name[title='App da casa']))",
            content: "Na home, só os aplicativos da praça",
        },
        {
            trigger: ".o_app[data-menu-xmlid='liber_fairs.menu_fairs_root']",
            content: "O supervisor entra pelo mesmo aplicativo",
            run: "click",
        },
        {
            // Perdas e Recebimentos moram na ficha do evento desde 27/11/2026:
            // ele chega a eles pela feira em que está escalado.
            trigger: ".o_menu_sections a:contains('Eventos')",
            content: "Abrir os eventos dele",
            run: "click",
        },
        {
            trigger: ".o_data_row .o_data_cell:contains('Feira dos Dois Perfis')",
            content: "O evento em que ele está escalado",
            run: "click",
        },
        {
            trigger: ".o_form_view button[name='action_view_losses']",
            content: "Ele vê as perdas: é ele que sabe o que sumiu da mesa",
        },
        {
            trigger: ".o_form_view button[name='action_view_receipts']",
            content: "A carga chegou: conferir é dele",
            run: "click",
        },
        {
            // A FICHA DA CHEGADA (14/11/2026). O gerente de teste no dev
            // clicou na linha e levou "Erro de acesso": o bloco de entrega da
            // ficha do núcleo lia transportadora e coleta. Agora a chegada
            // abre numa ficha própria, só de leitura.
            trigger: ".o_list_view .o_data_row .o_data_cell:contains('Feira dos Dois Perfis')",
            content: "Abrir a ficha da chegada",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_form_sheet",
            content: "A ficha abre, sem erro de acesso",
        },
        {
            trigger: ".o_form_view:not(:has(.o_field_widget[name='user_id'])):not(:has(button[name='action_cancel']))",
            content: "Nada de responsável nem de cancelar a carga",
        },
        {
            // Na ficha se CONTA: o botão abre a conferência título a título,
            // já preenchida com o que foi enviado.
            trigger: ".o_form_view .o_form_statusbar button[name='action_open_fair_check']",
            content: "Abrir a conferência",
            run: "click",
        },
        {
            trigger: ".modal .o_list_renderer td.o_fair_input",
            content: "A coluna Chegou, para corrigir o que faltar",
        },
        {
            trigger: ".modal footer button[name='action_confirm']",
            content: "Chegou tudo: confirmar",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_statusbar_status button.o_arrow_button_current[data-value='done']",
            content: "A chegada está concluída",
        },
        {
            // O planejamento não é dele. O evento foi montado antes de ele
            // existir para o sistema, e a grade se lê, não se refaz.
            trigger: ".o_menu_sections:not(:has(a:contains('Modelos de grade')))",
            content: "Os modelos de grade continuam sendo de quem planeja",
        },
        {
            trigger: ".o_menu_sections a:contains('Eventos')",
            content: "Abrir o evento dele",
            run: "click",
        },
        {
            trigger: ".o_data_row .o_data_cell:contains('Feira dos Dois Perfis')",
            content: "O evento em que ele está escalado",
            run: "click",
        },
        {
            trigger: ".o_form_view_container",
            content: "A ficha do evento abriu",
        },
        {
            trigger: ".o_form_view:not(:has(button[name='action_plan']))",
            content: "Planejar não é com ele",
        },
        {
            trigger: ".o_form_view:not(:has(button[name='action_ship']))",
            content: "Nem despachar: a remessa sai do depósito",
        },
        {
            // A aba inteira some. Decidir quanto cada um ganha -- inclusive
            // ele -- é de quem monta o evento; supervisor circunstancial não é
            // juiz em causa própria.
            trigger: ".o_notebook:not(:has(.nav-link:contains('Comissões')))",
            content: "A aba de comissões não existe para ele",
        },
        {
            // O botão se chama Fechamento desde 29/11/2026. A feira do tour
            // vai até amanhã, então o que aparece é o que abre a janela de
            // confirmação, e não o que fecha direto.
            trigger: "button[name='action_ask_early_closing'].btn-danger",
            content: "O que ele faz é fechar a feira quando acaba",
        },
        {
            // Fechamentos diários saiu do menu em 27/11/2026: o dia se fecha
            // pela ficha do evento, no botão Dias.
            trigger: ".o_form_view button[name='action_view_days']",
            content: "E fechar o dia, que é trabalho de praça",
            run: "click",
        },
        {
            trigger: ".o_list_view",
            content: "Os fechamentos do evento dele",
        },
    ],
});
