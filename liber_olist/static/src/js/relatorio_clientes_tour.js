/** @odoo-module **/

import { registry } from "@web/core/registry";

/**
 * Da barra do gráfico aos livros vendidos (11/11/2026).
 *
 * O pedido do dono: clicar na barra e ver os livros vendidos naquele dia —
 * por livro, com quantos exemplares, quanto valeu, quantos pedidos (tickets)
 * e quantos clientes.
 *
 * O ORM não prova nada disto. O agrupamento só existe se a lista que o
 * gráfico abre for a NOSSA (ele apaga `group_by` do contexto no caminho), e
 * as contagens são um componente de tela.
 *
 * A barra é desenho num canvas, sem elemento para o seletor pegar: o passo
 * pergunta ao Chart.js onde ela está e clica ali.
 *
 * Ao vivo, no console (modo desenvolvedor):
 *     odoo.startTour("olist_relatorio_clientes_tour")
 */
registry.category("web_tour.tours").add("olist_relatorio_clientes_tour", {
    url: "/odoo/action-liber_olist.action_olist_dashboard",
    steps: () => [
        {
            trigger: ".o_graph_renderer canvas",
            content: "Clicar na barra do dia",
            async run() {
                const canvas = document.querySelector(".o_graph_renderer canvas");
                // A barra cresce animada (600 ms): antes disso não há onde clicar.
                await new Promise((resolve) => setTimeout(resolve, 1500));
                const chart = window.Chart.getChart(canvas);
                const barra = chart.getDatasetMeta(0).data[0];
                const { x, y, base } = barra.getProps(["x", "y", "base"], true);
                const caixa = canvas.getBoundingClientRect();
                canvas.dispatchEvent(
                    new MouseEvent("click", {
                        bubbles: true,
                        clientX: caixa.left + x,
                        clientY: caixa.top + (y + base) / 2,
                    })
                );
            },
        },
        {
            // Livro A: três pedidos (dois da Ana, um do Bruno) — é o mais
            // vendido e vem primeiro.
            trigger: ".o_list_renderer .o_group_header:first .o_group_name:contains('Livro A do Tour')",
            content: "A lista abre por livro, o mais vendido primeiro",
        },
        {
            trigger: ".o_group_header:contains('Livro A do Tour') .o_olist_contagem_grupo:contains('3 pedidos · 2 clientes')",
            content: "O livro diz quantos pedidos e quantos clientes",
        },
        {
            trigger: ".o_group_header:contains('Livro A do Tour') .o_list_number:contains('4')",
            content: "E soma os exemplares",
        },
        {
            trigger: ".o_group_header:contains('Livro B do Tour') .o_olist_contagem_grupo:contains('1 pedido · 1 cliente')",
            content: "O segundo livro, no singular",
        },
        {
            trigger: ".o_list_footer .o_olist_contagem:contains('2 livros · 4 pedidos · 2 clientes')",
            content: "O rodapé dá o total do recorte",
        },
        {
            trigger: ".o_group_header:contains('Livro A do Tour')",
            content: "Abrir o livro",
            run: "click",
        },
        {
            trigger: ".o_data_row td:contains('Bruno do Tour')",
            content: "Lá estão os pedidos, com o cliente de cada um",
        },
        {
            // O recorte tem as outras visões no seletor: o mesmo dia, em
            // gráfico, sem voltar pela trilha.
            trigger: ".o_cp_switch_buttons .o_switch_view.o_pivot",
            content: "O pivô está no seletor de visões",
        },
        {
            trigger: ".o_cp_switch_buttons .o_switch_view.o_graph",
            content: "Trocar para o gráfico do recorte",
            run: "click",
        },
        {
            trigger: ".o_graph_renderer canvas",
            content: "O gráfico desenha o mesmo recorte",
        },
        {
            trigger: ".o_searchview_dropdown_toggler",
            content: "Abrir o Agrupar por",
            run: "click",
        },
        {
            trigger: ".o_group_by_menu .o-dropdown-item:contains('Categoria do produto')",
            content: "A categoria do produto é um agrupamento",
            run: "click",
        },
        {
            trigger: ".o_facet_values:contains('Categoria do produto')",
            content: "E o gráfico agrupa por ela",
        },
    ],
});
