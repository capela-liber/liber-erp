/** @odoo-module **/

import { registry } from "@web/core/registry";

/**
 * Compras > Arquivos para a Meta Brasil: escolher a capa entre os arquivos do
 * próprio livro. O mundo é semeado por tests/test_tour_metabrasil_files.py.
 */
registry.category("web_tour.tours").add("metabrasil_files_tour", {
    steps: () => [
        {
            trigger: ".o_form_view .o_notebook a[name='purchase']",
            content: "Abre a aba Compras",
            run: "click",
        },
        {
            trigger: "div[name='metabrasil_cover_file_id'] input",
            content: "A capa se escolhe pelo nome",
            run: "edit CAPA_2",
        },
        {
            trigger: ".o-autocomplete--dropdown-item a:contains('TOUR_LIVRO_CAPA_2.pdf')",
            content: "A lista oferece os arquivos do livro",
            run: "click",
        },
        {
            trigger: ".o_form_button_save",
            content: "Salva",
            run: "click",
        },
        {
            trigger: ".o_form_saved",
            content: "Salvo",
        },
        {
            trigger: "div[name='metabrasil_files_state']:contains('Incomplete')",
            content: "Só a capa: incompleto",
        },
    ],
});

/**
 * Do livro à fila: menu ⚙ > Meta Brasil > Enviar arquivos > Preparar envio,
 * e o registro do envio abre na hora, na fila (o resto é em segundo plano).
 */
registry.category("web_tour.tours").add("metabrasil_send_tour", {
    steps: () => [
        {
            trigger: ".o_form_view .o_cp_action_menus button",
            content: "Abre o menu da engrenagem",
            run: "click",
        },
        {
            trigger: ".o-dropdown--menu .o_metabrasil_menu_heading ~ .dropdown-item:contains('Send files')",
            content: "A ação de envio está no bloco Meta Brasil, sem o prefixo",
            run: "click",
        },
        {
            trigger: ".modal .o_data_row:contains('9788577150000')",
            content: "A conferência mostra o livro com o ISBN",
        },
        {
            trigger: ".modal button[name='action_generate']",
            content: "Gera o pacote",
            run: "click",
        },
        {
            trigger: ".o_form_view .alert-info:contains('Being prepared in the background')",
            content: "O envio abre na hora, na fila: a tela não espera os PDFs",
        },
        {
            trigger: ".o_form_view .o_data_row:contains('9788577150000_MIOLO.pdf')",
            content: "O miolo saiu com o nome da Meta Brasil",
        },
    ],
});

/**
 * Cancelar na Meta Brasil: menu ⚙ > a janela confere o ISBN > Gerar arquivo,
 * e o envio abre com o CANCELLED_ do dia.
 */
registry.category("web_tour.tours").add("metabrasil_cancel_tour", {
    steps: () => [
        {
            trigger: ".o_form_view .o_cp_action_menus button",
            content: "Abre o menu da engrenagem",
            run: "click",
        },
        {
            trigger: ".o-dropdown--menu .o_metabrasil_menu_heading ~ .dropdown-item:contains('Cancel')",
            content: "A ação de cancelar está no menu",
            run: "click",
        },
        {
            trigger: ".modal .o_data_row:contains('9788577150000')",
            content: "A conferência mostra o livro com o ISBN",
        },
        {
            trigger: ".modal button[name='action_generate']",
            content: "Gera o arquivo",
            run: "click",
        },
        {
            trigger: ".o_form_view div[name='filename']:contains('CANCELLED_')",
            content: "O envio abre com o arquivo de cancelamento do dia",
        },
        {
            trigger: ".o_form_view button[name='action_download']",
            content: "Pronto para baixar",
        },
    ],
});
