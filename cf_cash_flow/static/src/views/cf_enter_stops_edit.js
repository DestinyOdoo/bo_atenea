/** @odoo-module **/

import { ListRenderer } from "@web/views/list/list_renderer";
import { patch } from "@web/core/utils/patch";

const CF_ENTER_STOPS_EDIT = "cf.payment.plan.execute.wizard.line";

patch(ListRenderer.prototype, {
    /**
     * In the payment split, Enter only stores the amount and leaves the cell.
     * The list must not open a blank row as if the user had clicked Add a line.
     */
    onCellKeydownEditMode(hotkey, cell, group, record) {
        if (hotkey === "enter" && this.props.list.resModel === CF_ENTER_STOPS_EDIT) {
            this.props.list.leaveEditMode({ validate: true });
            return true;
        }
        return super.onCellKeydownEditMode(hotkey, cell, group, record);
    },

    cfFrozenExecuteRow(record) {
        return Boolean(
            record
            && this.props.list.resModel === CF_ENTER_STOPS_EDIT
            && record.data.cf_frozen
        );
    },

    async onDeleteRecord(record, ev) {
        if (this.cfFrozenExecuteRow(record)) {
            return;
        }
        return super.onDeleteRecord(record, ev);
    },
});
