/** @odoo-module **/
import { registry } from "@web/core/registry";

/* GENTE DA CASA ESCALADA NUMA FEIRA (27/11/2026).
 *
 * A gerente comercial se pôs na equipe de um lançamento e a tela dela
 * encolheu: 2 transferências de 12 mil, 1 evento de 10, e o acerto não abria.
 * Os testes de ORM diziam que "o Comercial da casa continua vendo tudo" --
 * com um Comercial que NÃO estava na equipe. Aqui a pessoa entra escalada, e
 * a tela mostra o que ela vê.
 *
 * Rótulos em português: os usuários do tour nascem em pt_BR. */

registry.category("web_tour.tours").add("fair_house_manager_tour", {
    url: "/odoo",
    steps: () => [
        {
            // O app aberto a todo usuário interno: a home da praça o
            // esconderia. O NOME do aplicativo não mora dentro de `.o_app`
            // (que é só o ícone): mora no vizinho `.o-app-menu-item__name`.
            trigger: ".o-app-menu-item__name[title='App da casa']",
            content: "A home dela continua a da casa",
        },
        {
            trigger: ".o_app[data-menu-xmlid='liber_fairs.menu_fairs_root']",
            content: "Abrir o Eventos",
            run: "click",
        },
        {
            trigger: ".o_menu_sections a:contains('Eventos')",
            content: "A lista dos eventos",
            run: "click",
        },
        {
            trigger: ".o_list_view .o_data_row .o_data_cell:contains('Lançamento da Casa')",
            content: "O evento em que ela está escalada",
        },
        {
            trigger: ".o_list_view .o_data_row .o_data_cell:contains('Feira de Outra Equipe')",
            content: "O evento em que ela NÃO está escalada continua na lista",
            run: "click",
        },
        {
            trigger: ".o_breadcrumb:contains('Feira de Outra Equipe')",
            content: "E abre, sem Erro de acesso",
        },
    ],
});

registry.category("web_tour.tours").add("fair_house_editor_tour", {
    url: "/odoo",
    steps: () => [
        {
            trigger: ".o-app-menu-item__name[title='App da casa']",
            content: "A home dele continua a da casa",
        },
        {
            trigger: ".o_app[data-menu-xmlid='point_of_sale.menu_point_root']",
            content: "Abrir o Ponto de Venda",
            run: "click",
        },
        {
            trigger: ".o_kanban_record:contains('Editor da Casa')",
            content: "O caixa dele está lá",
        },
        {
            // UM cartão, e só um: CSS puro, sem `:contains` dentro de
            // `:has()`. O caixa da outra equipe seria o segundo.
            trigger: ".o_kanban_renderer:not(:has(.o_kanban_record:not(.o_kanban_ghost) ~ .o_kanban_record:not(.o_kanban_ghost)))",
            content: "O da outra equipe, não: ele não virou gerente de feiras",
        },
    ],
});

/* A TRANSFERÊNCIA DA CASA, aberta pelo endereço dela. O teste passa o id na
 * URL: a lista tem centenas de linhas e a do acerto não cai na primeira
 * página. O que se prova é a ficha abrir -- com a regra antiga, aqui vinha
 * "Erro de acesso". */
registry.category("web_tour.tours").add("fair_house_pickings_tour", {
    steps: () => [
        {
            trigger: ".o_form_view .o_field_widget[name='picking_type_id']",
            content: "A transferência que não é de feira nenhuma abre",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='origin']",
            content: "É por aqui que passa o acerto",
        },
    ],
});
