/** @odoo-module **/

import { registry } from "@web/core/registry";
import { SelectionField, selectionField } from "@web/views/fields/selection/selection_field";

const CF_STATE_LABELS = {
    borrador: "Borrador",
    planificado: "Planificado",
    ejecutado: "Ejecutado",
    devuelto: "Devuelto",
    pospuesto: "Pospuesto",
};

const CF_STATE_BADGE = {
    borrador: "text-bg-secondary",
    planificado: "text-bg-warning",
    ejecutado: "text-bg-success",
    devuelto: "text-bg-danger",
    pospuesto: "text-bg-primary",
    deshabilitado: "text-bg-secondary",
    generado: "text-bg-info",
    en_proceso: "text-bg-warning",
    draft: "text-bg-warning",
    pending: "text-bg-info",
    planeado: "text-bg-info",
    parcialmente_ejecutado: "text-bg-primary",
    executed: "text-bg-success",
    paid_previously: "text-bg-success",
    postponed: "text-bg-primary",
    cancelled: "text-bg-danger",
    processed_manually: "text-bg-secondary",
    complete: "text-bg-success",
    in_progress: "text-bg-info",
};

// Pospuesto lo pone Posponer; Devuelto solo el botón "Devuelto por el banco".
const CF_STATE_NOT_SELECTABLE = new Set(["pospuesto", "devuelto"]);

export class CfStateBadgeField extends SelectionField {
    static template = "cf_cash_flow.CfStateBadgeField";

    get badgeClass() {
        return CF_STATE_BADGE[this.value] || "text-bg-secondary";
    }

    get options() {
        const raw = this.props.record.data[this.props.name];
        let options = (super.options || []).filter(
            (option) => option && !CF_STATE_NOT_SELECTABLE.has(option[0])
        );
        if (
            this.type === "selection" &&
            raw &&
            !options.some((option) => option && option[0] === raw)
        ) {
            options = [...options, [raw, CF_STATE_LABELS[raw] || raw]];
        }
        return options;
    }

    get string() {
        const raw = this.props.record.data[this.props.name];
        if (!raw) {
            return "";
        }
        if (this.type === "many2one") {
            return raw[1] || "";
        }
        const option = (this.options || []).find((item) => item && item[0] === raw);
        return (option && option[1]) || CF_STATE_LABELS[raw] || raw;
    }
}

registry.category("fields").add("cf_state_badge", {
    ...selectionField,
    component: CfStateBadgeField,
});
