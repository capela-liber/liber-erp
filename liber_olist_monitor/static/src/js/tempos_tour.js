/** @odoo-module **/

import { registry } from "@web/core/registry";

/**
 * Os Tempos de atendimento lidos pelo perfil de todo dia.
 *
 * O teste ORM prova a conta; este tour prova que a tabela dinâmica abre para
 * o funcionário comum e que as três médias aparecem, separadas em capital e
 * interior.
 *
 *     odoo.startTour("olist_tempos_tour")
 */
registry.category("web_tour.tours").add("olist_tempos_tour", {
    url: "/odoo/action-liber_olist_monitor.action_olist_order_tempo",
    steps: () => [
        {
            trigger: ".o_pivot",
            content: "Os Tempos abrem em tabela dinâmica para o perfil comum",
        },
        {
            trigger: ".o_pivot th:contains('Dias até a nota')",
            content: "A média até a nota está na tela",
        },
        {
            trigger: ".o_pivot th:contains('Dias até a saída')",
            content: "E a média até a saída",
        },
        {
            trigger: ".o_pivot th:contains('Pedidos')",
            content: "A medida Pedidos diz o tamanho da amostra",
        },
        {
            trigger: ".o_pivot_buttons button:contains('Measures'), .o_cp_buttons button:contains('Measures'), button.dropdown-toggle:contains('Measures')",
            content: "Abrir as Medidas",
            run: "click",
        },
        {
            trigger: ".o-dropdown--menu .dropdown-item:contains('Pedidos')",
            content: "Pedidos está entre as medidas",
        },
        {
            trigger: ".o-dropdown--menu:not(:has(.dropdown-item:contains('Count')))",
            content: "E a contagem do Odoo, que a repetia, saiu",
        },
        {
            trigger: ".o_pivot th:contains('Capital')",
            content: "Separadas em capital e interior",
        },
    ],
});
