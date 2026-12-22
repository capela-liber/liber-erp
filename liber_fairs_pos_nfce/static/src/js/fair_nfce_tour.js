/** @odoo-module **/
import { registry } from "@web/core/registry";

/* O caixa da feira nascendo com a NFC-e, na tela.
 *
 * O ORM prova que o caixa herda a marca. O que ele não vê é a ficha: a
 * caixinha "Emite NFC-e" aparecendo já marcada para quem monta a feira, e o
 * botão dos caixas funcionando com ela lá. Seletores por NOME de campo e de
 * aba, e não por rótulo: o rótulo muda com o idioma. */
registry.category("web_tour.tours").add("fair_nfce_register_tour", {
    url: "/odoo/action-liber_fairs.action_event_fair",
    steps: () => [
        {
            trigger: ".o_data_row .o_data_cell:contains('Feira do Cupom')",
            content: "Abrir a feira",
            run: "click",
        },
        {
            trigger: ".o_form_view div[name='nfce_enabled'] input:checked",
            content: "A feira já nasceu emitindo NFC-e, como a casa decidiu",
        },
        {
            trigger: ".o_notebook a.nav-link[name='cashiers']",
            content: "Ir para a aba dos caixas",
            run: "click",
        },
        {
            trigger: ".o_field_x2many_list_row_add a",
            content: "Somar um operador",
            run: "click",
        },
        {
            trigger: ".o_field_x2many_list .o_selected_row div[name='partner_id'] input",
            content: "Quem vai estar no balcão",
            run: "edit Clara do Cupom",
        },
        {
            trigger: ".o-autocomplete--dropdown-item:contains('Clara do Cupom')",
            content: "Escolher o contato",
            run: "click",
        },
        {
            trigger: "button[name='action_open_pos']",
            content: "Abrir os caixas",
            run: "click",
        },
        {
            trigger: ".o_kanban_renderer:contains('Clara'), .o_list_view:contains('Clara')",
            content: "O caixa da Clara existe",
        },
    ],
});
