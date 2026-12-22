/** @odoo-module **/

import { registry } from "@web/core/registry";

/**
 * A faixa VIP no contato, lida pelo perfil de todo dia: o filtro em Contatos
 * acha o cliente e a ficha dele mostra a faixa.
 *
 *     odoo.startTour("olist_vip_tour")
 */
registry.category("web_tour.tours").add("olist_vip_tour", {
    url: "/odoo/action-liber_olist_monitor.action_partner_vip",
    steps: () => [
        {
            trigger: ".o_searchview_facet:contains('VIP')",
            content: "A lista abre com o filtro VIP ligado",
        },
        {
            trigger: ".o_data_row td:contains('Cliente VIP do Tour')",
            content: "O cliente da compra especial está na lista",
            run: "click",
        },
        {
            trigger: ".o_form_view .ribbon:contains('VIP')",
            content: "A ficha dele traz a faixa VIP",
        },
    ],
});
