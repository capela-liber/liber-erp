/** @odoo-module **/

import { registry } from "@web/core/registry";

/**
 * A baixa do e-mail sem pedido, no perfil de quem atende: a pergunta que não
 * precisava de pedido sai da fila "Por vincular" sem ir para o lixo.
 *
 * Ao vivo, no console do navegador (modo desenvolvedor):
 *     odoo.startTour("olist_sac_baixa_tour")
 */
registry.category("web_tour.tours").add("olist_sac_baixa_tour", {
    url: "/odoo/action-liber_olist_sac.action_olist_sac_avulso",
    steps: () => [
        {
            trigger: ".o_data_row td.o_data_cell[name='name']:contains('Manaus')",
            content: "O e-mail sem pedido está na fila",
            run: "click",
        },
        {
            trigger: ".o_form_view button[name='action_dar_baixa']",
            content: "Atendido sem pedido: dar baixa",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_statusbar_status .o_arrow_button_current:contains('Baixado')",
            content: "Baixado, e quem deu a baixa fica registrado",
        },
        {
            trigger: ".o_form_view button[name='action_reabrir']",
            content: "Dá para reabrir, se foi engano",
        },
    ],
});
