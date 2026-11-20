/** @odoo-module **/

import { registry } from "@web/core/registry";

/**
 * Licenciamento, como GERENTE de contratos com Faturamento (não admin):
 * do contrato, o botão "Licensing" abre as faturas do contrato; o New
 * padrão traz a fatura pronta (produto, conta e o analítico do autor na
 * linha); só se escolhe o licenciado e o valor, e confirma. Prova o que o
 * ORM não vê: o botão na tela, a lista abrindo com o direito do perfil e
 * a fatura nascendo com os padrões do contrato.
 */
registry.category("web_tour.tours").add("copyright_licensing_tour", {
    steps: () => [
        {
            // Com Missões e Chamados na caixa, a 1366px o "Licensing" cai
            // dentro do "More" -- o mesmo tropeço do tour das vendas legadas.
            trigger: ".o-form-buttonbox .o_button_more",
            content: "Unfold the rest of the button box",
            run: "click",
        },
        {
            trigger: "button[name='action_view_license_invoices']",
            content: "Open the contract's licensing invoices",
            run: "click",
        },
        {
            trigger: ".o_list_view .o_list_button_add",
            content: "New licensing invoice",
            run: "click",
        },
        {
            trigger: ".o_form_view div[name='invoice_line_ids'] .o_data_row td[name='product_id']:contains('Rights licensing')",
            content: "The line arrives with the licensing product",
        },
        {
            trigger: ".o_form_view div[name='partner_id'] input",
            content: "Pick the licensee",
            run: "edit Editora Didática Tour",
        },
        {
            trigger: ".o-autocomplete--dropdown-item:contains('Editora Didática Tour')",
            run: "click",
        },
        {
            trigger: "div[name='invoice_line_ids'] .o_data_row:first td[name='price_unit']",
            content: "Type the licence amount",
            run: "click",
        },
        {
            trigger: "div[name='invoice_line_ids'] .o_data_row:first td[name='price_unit'] input",
            run: "edit 1000",
        },
        {
            trigger: ".o_form_button_save",
            content: "Save",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_form_saved",
        },
        {
            trigger: ".o_form_view button[name='action_post']",
            content: "Confirm the invoice",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_statusbar_status button.o_arrow_button_current:contains('Posted')",
            content: "The licence is posted",
        },
    ],
});

/**
 * "Localizar", como GERENTE com Faturamento: do contrato, a lista das
 * faturas soltas; marcar a avulsa, "Vincular a este contrato", e na janela
 * a obra já vem (contrato de uma obra só). Prova o botão na caixa, a lista
 * própria com o botão no cabeçalho e o assistente abrindo com o direito do
 * perfil.
 */
registry.category("web_tour.tours").add("copyright_license_locate_tour", {
    steps: () => [
        {
            trigger: ".o-form-buttonbox .o_button_more",
            content: "Unfold the rest of the button box",
            run: "click",
        },
        {
            trigger: "button[name='action_view_license_invoices']",
            content: "Open the contract's licensing list",
            run: "click",
        },
        {
            trigger: ".o_control_panel .o_cp_action_menus button:has(.fa-cog)",
            content: "Open the list's cog menu",
            run: "click",
        },
        {
            trigger: ".o-dropdown--menu .dropdown-item:contains('Locate licences made outside the module')",
            content: "Locate licences made outside the module",
            run: "click",
        },
        {
            trigger: ".o_list_view .o_data_row:contains('Editora Didática') .o_list_record_selector input",
            content: "Pick the loose invoice",
            run: "click",
        },
        {
            trigger: ".o_list_view button[name='action_edlab_open_license_link']",
            content: "Link it to this contract",
            run: "click",
        },
        {
            trigger: ".modal .o_field_widget[name='line_ids'] .o_data_row td[name='work_id']:contains('Cante lá')",
            content: "The work comes filled (single-work contract)",
        },
        {
            trigger: ".modal button[name='action_link']",
            content: "Link",
            run: "click",
        },
        {
            trigger: ".o_notification:contains('linked')",
            content: "Linked",
        },
    ],
});
