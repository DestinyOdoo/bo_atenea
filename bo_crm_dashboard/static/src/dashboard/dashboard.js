/** @odoo-module **/

import { Component, onWillStart, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

export class BoCrmDashboard extends Component {
    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.months = [
            ["1", "Enero"],
            ["2", "Febrero"],
            ["3", "Marzo"],
            ["4", "Abril"],
            ["5", "Mayo"],
            ["6", "Junio"],
            ["7", "Julio"],
            ["8", "Agosto"],
            ["9", "Septiembre"],
            ["10", "Octubre"],
            ["11", "Noviembre"],
            ["12", "Diciembre"],
        ];
        this.state = useState({
            data: null,
            loading: false,
            filters: {
                year: "",
                month: "",
                partnerId: "",
                stageId: "",
                projectId: "",
            },
        });
        onWillStart(() => this.load());
    }

    async load() {
        this.state.loading = true;
        const filters = this.state.filters;
        try {
            this.state.data = await this.orm.call(
                "sale.order",
                "get_bo_crm_dashboard_data",
                [],
                {
                    year: filters.year ? Number(filters.year) : false,
                    month: filters.month ? Number(filters.month) : false,
                    partner_id: filters.partnerId ? Number(filters.partnerId) : false,
                    stage_id: filters.stageId ? Number(filters.stageId) : false,
                    project_id: filters.projectId ? Number(filters.projectId) : false,
                },
            );
        } finally {
            this.state.loading = false;
        }
    }

    isSelected(current, value) {
        return String(current) === String(value);
    }

    onFilter(ev) {
        this.state.filters[ev.currentTarget.name] = ev.currentTarget.value;
        this.load();
    }

    clearFilters() {
        this.state.filters.year = "";
        this.state.filters.month = "";
        this.state.filters.partnerId = "";
        this.state.filters.stageId = "";
        this.state.filters.projectId = "";
        this.load();
    }

    hasFilters() {
        const filters = this.state.filters;
        return Boolean(
            filters.year || filters.month || filters.partnerId || filters.stageId || filters.projectId
        );
    }

    formatAmount(amount) {
        const value = Number(amount) || 0;
        const sign = value < 0 ? "-" : "";
        const abs = Math.abs(value);
        let number = abs;
        let suffix = "";
        if (abs >= 1e9) {
            number = abs / 1e9;
            suffix = " mM";
        } else if (abs >= 1e6) {
            number = abs / 1e6;
            suffix = " M";
        }
        const digits = suffix && number < 100 ? 2 : 0;
        const text = number.toLocaleString("es-CO", {
            minimumFractionDigits: digits,
            maximumFractionDigits: digits,
        });
        return `${sign}$${text}${suffix}`;
    }

    formatInt(value) {
        return Math.round(Number(value) || 0).toLocaleString("es-CO");
    }

    formatPercent(value) {
        return `${Math.round(Number(value) || 0)}%`;
    }

    donutStyle() {
        const buckets = this.state.data.buckets;
        const colors = {
            approved: "#8fd14f",
            hot: "#f0a04b",
            active: "#3d8bfd",
            lost: "#d5d0c8",
        };
        let cursor = 0;
        const stops = [];
        for (const key of ["approved", "hot", "active", "lost"]) {
            const pct = buckets[key].percent || 0;
            stops.push(`${colors[key]} ${cursor}% ${cursor + pct}%`);
            cursor += pct;
        }
        if (!stops.length || cursor === 0) {
            return "conic-gradient(#e6e2da 0% 100%)";
        }
        return `conic-gradient(${stops.join(", ")})`;
    }

    openOrder(line) {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "sale.order",
            res_id: line.id,
            views: [[false, "form"]],
            target: "current",
        });
    }
}

BoCrmDashboard.template = "bo_crm_dashboard.Dashboard";

registry.category("actions").add("bo_crm_dashboard", BoCrmDashboard);
