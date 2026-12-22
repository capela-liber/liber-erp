/** @odoo-module **/

import { registry } from "@web/core/registry";

/**
 * O Acompanhamento lido pelo perfil de todo dia.
 *
 * O ORM prova a regra; este tour prova a CHEGADA: que a tela abre para um
 * funcionário comum, agrupada por etapa, que o pedido semeado aparece na
 * etapa certa e que a ficha dele abre.
 *
 * Ao vivo, no console do navegador (modo desenvolvedor):
 *     odoo.startTour("olist_acompanhamento_tour")
 */
registry.category("web_tour.tours").add("olist_acompanhamento_tour", {
    url: "/odoo/action-liber_olist_monitor.action_olist_monitor",
    steps: () => [
        {
            trigger: ".o_list_view",
            content: "O Acompanhamento abre para o perfil comum",
        },
        {
            trigger: ".o_group_header",
            content: "Os pedidos vêm agrupados por gravidade",
            run: "click",
        },
        {
            // Esperar o grupo abrir antes do próximo clique: sem isto, o
            // clique seguinte podia cair no mesmo cabeçalho e fechá-lo.
            trigger: ".o_group_header.o_group_open",
            content: "O grupo da gravidade abriu",
        },
        {
            // Segundo nível: dentro da gravidade, a etapa. O grupo de cima já
            // está aberto; o que sobra fechado é o da etapa.
            trigger: ".o_group_header:not(.o_group_open)",
            content: "Dentro da gravidade, os pedidos vêm por etapa",
            run: "click",
        },
        {
            trigger: ".o_data_row td:contains('MON-900')",
            content: "O pedido semeado está na lista",
        },
        {
            trigger: ".o_data_row [name='monitor_gravidade'] .badge",
            content: "A gravidade aparece no badge",
        },
        {
            trigger: ".o_data_row td[name='numero']",
            content: "Abrir a ficha do pedido",
            run: "click",
        },
        {
            trigger: ".o_form_view_container [name='numero']",
            content: "A ficha abre e o número lê",
        },
        {
            trigger: ".o_form_view_container [name='monitor_gravidade']",
            content: "A ficha mostra a gravidade do acompanhamento",
        },
        {
            trigger: ".o_form_view_container [name='monitor_motivo']",
            content: "E o motivo, onde a baixa manual aparece",
        },
    ],
});
