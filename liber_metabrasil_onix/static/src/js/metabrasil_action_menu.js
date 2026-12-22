/**
 * The Meta Brasil block of the Actions / gear menu: a line, a "Meta Brasil"
 * heading, and the entries without the "Meta Brasil:" prefix (Jorge,
 * 16/12/2026).
 *
 * Kept small on purpose, to leave Odoo's menu as Odoo draws it: it uses the
 * menu's own grouping (a different groupNumber is what draws the line) and its
 * own hook for a non-clickable item (item.Component). Only the actions with
 * sequence 101-107 -- the Meta Brasil block set in metabrasil_send_views.xml --
 * are touched; everything else passes through unchanged. The stored action
 * names keep the prefix, so the command palette still finds them by
 * "Meta Brasil".
 */
import { Component, xml } from "@odoo/owl";
import { patch } from "@web/core/utils/patch";
import {
    ActionMenus,
    ACTIONS_GROUP_NUMBER,
} from "@web/search/action_menus/action_menus";

export const METABRASIL_FIRST = 101;
export const METABRASIL_LAST = 107;
export const METABRASIL_GROUP = ACTIONS_GROUP_NUMBER + 1;

class MetabrasilMenuHeading extends Component {
    static template = xml`<div class="dropdown-header o_metabrasil_menu_heading">Meta Brasil</div>`;
    static props = {};
}

function isMetabrasil(item) {
    const sequence = item.action?.sequence;
    return sequence >= METABRASIL_FIRST && sequence <= METABRASIL_LAST;
}

export function shortName(name) {
    const rest = (name || "").replace(/^Meta Brasil:\s*/i, "");
    return rest.charAt(0).toUpperCase() + rest.slice(1);
}

patch(ActionMenus.prototype, {
    async getActionItems(props) {
        const items = await super.getActionItems(props);
        const ours = items.filter(isMetabrasil);
        if (!ours.length) {
            return items;
        }
        for (const item of ours) {
            item.groupNumber = METABRASIL_GROUP;
            item.description = shortName(item.description);
        }
        return [
            ...items.filter((item) => !isMetabrasil(item)),
            {
                key: "metabrasil_menu_heading",
                groupNumber: METABRASIL_GROUP,
                Component: MetabrasilMenuHeading,
                props: {},
            },
            ...ours,
        ];
    },
});
