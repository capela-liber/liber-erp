/** @odoo-module **/

import { Component } from "@odoo/owl";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { ACTIONS_GROUP_NUMBER } from "@web/search/action_menus/action_menus";

/**
 * "Localizar licenças feitas fora do módulo", na ENGRENAGEM da lista de
 * licenças do contrato -- e só lá: é uma operação rara, e a caixa de botões
 * do contrato é para o de todo dia. Aparece quando a lista foi aberta pelo
 * botão Licenciamento de um contrato e o servidor disse que quem olha pode
 * vincular (gerente com Faturamento: edlab_license_can_locate). A trava de
 * verdade continua no método do contrato.
 */
export class LocateLicencesCogMenu extends Component {
    static template = "liber_copyright_contracts_licensing.LocateLicencesCogMenu";
    static props = {};
    static components = { DropdownItem };

    setup() {
        this.action = useService("action");
    }

    locate() {
        const contractId = this.env.searchModel.globalContext.default_edlab_license_contract_id;
        if (!contractId) {
            return;
        }
        this.action.doActionButton({
            type: "object",
            resModel: "edlab.contract",
            resId: contractId,
            name: "action_locate_license_invoices",
        });
    }
}

registry.category("cogMenu").add(
    "liber-copyright-locate-licences",
    {
        Component: LocateLicencesCogMenu,
        groupNumber: ACTIONS_GROUP_NUMBER,
        isDisplayed: ({ config, searchModel }) =>
            searchModel.resModel === "account.move" &&
            config.viewType === "list" &&
            Boolean(searchModel.globalContext.default_edlab_license_contract_id) &&
            Boolean(searchModel.globalContext.edlab_license_can_locate),
    },
    { sequence: 20 }
);
