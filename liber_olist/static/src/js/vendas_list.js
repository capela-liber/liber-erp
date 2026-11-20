/** @odoo-module **/

import { onWillStart, onWillUpdateProps, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { listView } from "@web/views/list/list_view";
import { ListRenderer } from "@web/views/list/list_renderer";

/**
 * A lista dos livros vendidos, com pedidos e clientes CONTADOS (11/11/2026).
 *
 * O clique na barra do Relatório abre as linhas daquele dia agrupadas por
 * livro. Exemplares e valor o Odoo já soma. O que ele não sabe dizer é
 * "quantos pedidos" e "quantos clientes": o "(N)" do grupo conta LINHAS, e
 * agregado de lista só existe para número. Um `count_distinct` no servidor,
 * com o mesmo domínio da lista, responde as duas — por livro e no total.
 *
 * Distinto, e não o "(N)": o mesmo cliente que volta no mês é um cliente,
 * e o mesmo livro duas vezes num pedido (acontece no Olist) é um pedido.
 */
const AGREGADOS = ["order_id:count_distinct", "cliente:count_distinct"];

function rotulo(n, um, varios) {
    return `${n} ${n === 1 ? um : varios}`;
}

export class OlistVendasListRenderer extends ListRenderer {
    static template = "liber_olist.VendasListRenderer";
    static groupRowTemplate = "liber_olist.VendasListRenderer.GroupRow";

    setup() {
        super.setup();
        this.contagem = useState({ chave: null, porGrupo: {}, total: null });
        onWillStart(() => this.contar(this.props));
        onWillUpdateProps((props) => this.contar(props));
    }

    async contar(props) {
        const { list } = props;
        const campo = list.isGrouped ? list.groupByField.name : null;
        const chave = JSON.stringify([list.domain, campo]);
        if (chave === this.contagem.chave) {
            return;
        }
        this.contagem.chave = chave;
        const [total, porGrupo] = await Promise.all([
            this.orm.call(list.resModel, "formatted_read_group", [], {
                domain: list.domain, groupby: [], aggregates: AGREGADOS,
            }),
            campo
                ? this.orm.call(list.resModel, "formatted_read_group", [], {
                      domain: list.domain, groupby: [campo], aggregates: AGREGADOS,
                  })
                : Promise.resolve([]),
        ]);
        const mapa = {};
        for (const g of porGrupo) {
            mapa[String(g[campo])] = g;
        }
        this.contagem.porGrupo = mapa;
        this.contagem.total = total[0] || null;
    }

    _texto(g, comClientes) {
        const partes = [rotulo(g["order_id:count_distinct"], "pedido", "pedidos")];
        if (comClientes) {
            partes.push(rotulo(g["cliente:count_distinct"], "cliente", "clientes"));
        }
        return partes.join(" · ");
    }

    /** O "(N)" do cabeçalho, trocado por pedidos · clientes do grupo. */
    contagemDoGrupo(group) {
        // Só no primeiro nível: num subgrupo o domínio é outro e o número
        // do primeiro nível estaria errado ali.
        if (this.getGroupLevel(group) !== 0) {
            return null;
        }
        const g = this.contagem.porGrupo[String(group.value)];
        if (!g) {
            return null;
        }
        // Agrupado por cliente, "1 cliente" em cada linha não diz nada.
        return this._texto(g, group.groupByField.name !== "cliente");
    }

    get contagemDoRodape() {
        const { list } = this.props;
        const t = this.contagem.total;
        if (!t) {
            return "";
        }
        const partes = [];
        if (list.isGrouped && list.groupByField.name === "livro") {
            partes.push(rotulo(list.count, "livro", "livros"));
        }
        partes.push(this._texto(t, true));
        return partes.join(" · ");
    }
}

registry.category("views").add("olist_vendas_list", {
    ...listView,
    Renderer: OlistVendasListRenderer,
});
