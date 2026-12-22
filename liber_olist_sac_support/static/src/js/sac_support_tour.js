/** @odoo-module **/

import { registry } from "@web/core/registry";

/**
 * O chamado de um comprador do Olist levado ao pedido, no perfil de quem
 * atende o comercial@.
 *
 * Ao vivo, no console do navegador (modo desenvolvedor), num chamado de
 * comprador: odoo.startTour("olist_sac_support_tour")
 */
registry.category("web_tour.tours").add("olist_sac_support_tour", {
    steps: () => [
        {
            trigger: ".o_form_view .alert-info:contains('comprador do Olist')",
            content: "O chamado avisa que quem escreveu é comprador do Olist",
        },
        {
            trigger: ".o_form_view button[name='action_levar_ao_pedido']",
            content: "Levar a conversa ao pedido",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='numero']:contains('PT-1'), .o_form_view .o_breadcrumb:contains('PT-1')",
            content: "Abre o pedido, onde o atendimento continua",
        },
    ],
});
