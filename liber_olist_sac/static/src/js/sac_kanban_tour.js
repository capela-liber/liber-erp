/** @odoo-module **/

import { registry } from "@web/core/registry";

/**
 * O atendimento do SAC pela tela, no perfil de quem atende.
 *
 * Do Acompanhamento ao quadro (a visão nova entre as outras), uma coluna
 * criada pela equipe, o cartão vermelho com o envelope, a ficha, o modelo de backorder com 2 dias úteis e o
 * e-mail montado e enviado — que apaga o envelope.
 *
 * Ao vivo, no console do navegador (modo desenvolvedor):
 *     odoo.startTour("olist_sac_kanban_tour")
 */
registry.category("web_tour.tours").add("olist_sac_kanban_tour", {
    url: "/odoo/action-liber_olist_monitor.action_olist_monitor",
    steps: () => [
        {
            trigger: ".o_list_view",
            content: "O Acompanhamento abre na lista, como sempre",
        },
        {
            trigger: ".o_switch_view.o_kanban",
            content: "O quadro está entre as visões",
            run: "click",
        },
        {
            trigger: ".o_kanban_view .o_column_quick_create.o_quick_create_folded .o_quick_create_button",
            content: "As colunas são da equipe: criar uma, como num projeto",
            run: "click",
        },
        {
            trigger: ".o_column_quick_create input",
            content: "Nome da coluna",
            run: "edit A responder",
        },
        {
            trigger: ".o_column_quick_create .o_kanban_add",
            content: "Criar a coluna",
            run: "click",
        },
        {
            trigger: ".o_kanban_group .o_column_title:contains('A responder')",
            content: "A coluna nova aparece no quadro",
        },
        {
            trigger: ".o_kanban_view .o_kanban_record.o_kanban_color_1:contains('SAC-77')",
            content: "O cartão do pedido crítico vem em vermelho",
        },
        {
            trigger: ".o_kanban_record:contains('SAC-77') [name='sac_card_pendente']",
            content: "O envelope diz que o cliente escreveu",
        },
        {
            trigger: ".o_kanban_record:contains('SAC-77')",
            content: "Abrir o pedido",
            run: "click",
        },
        {
            trigger: ".o_form_view .alert-danger:contains('aguarda resposta')",
            content: "A ficha avisa que o cliente espera",
        },
        {
            trigger: ".o_form_view button[name='action_sac_responder'].btn-primary",
            content: "Responder com modelo",
            run: "click",
        },
        {
            trigger: ".modal .o_field_widget[name='template_id'] input",
            content: "Escolher o modelo de backorder",
            run: "edit backorder",
        },
        {
            trigger: ".o-autocomplete--dropdown-item:contains('backorder')",
            content: "O modelo aparece na lista",
            run: "click",
        },
        {
            trigger: ".modal .o_field_widget[name='previsao_data']",
            content: "Modelo de backorder pede a previsão, já calculada em dias úteis",
        },
        {
            trigger: ".modal button[name='action_abrir_email']",
            content: "Montar o e-mail",
            run: "click",
        },
        {
            trigger: ".modal .o_field_widget[name='subject'] input:value(Seu pedido SAC-77 vai em duas remessas)",
            content: "O compositor abre com o assunto do modelo",
        },
        {
            trigger: ".modal button[name='action_send_mail']",
            content: "Enviar",
            run: "click",
        },
        {
            trigger: ".o_form_view:not(:has(.alert-danger:contains('aguarda resposta')))",
            content: "Respondido: o aviso some da ficha",
        },
    ],
});
