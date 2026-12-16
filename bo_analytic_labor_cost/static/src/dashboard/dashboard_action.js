/** @odoo-module **/

import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import {
    Component,
    onMounted,
    onPatched,
    onWillStart,
    onWillUnmount,
    useRef,
    useState,
} from "@odoo/owl";
import { loadJS } from "@web/core/assets";

export class BoAnalyticProjectDashboard extends Component {
    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");

        this.ebitdaChartRef = useRef("ebitdaChart");
        this.projectChartRef = useRef("projectChart");
        this.thirdPartyChartRef = useRef("thirdPartyChart");
        this.thirdPartyChartBoxRef = useRef("thirdPartyChartBox");
        this.charts = [];
        this._chartsNeedRender = false;

        const ctx = this.props.action.context || {};
        this.state = useState({
            loading: true,
            filters: {
                report_id: ctx.default_report_id || false,
                partner_id: false,
                brand_id: false,
                project_id: false,
                employee_id: false,
                move_partner_id: false,
                date_from: false,
                date_to: false,
            },
            options: {
                reports: [],
                partners: [],
                brands: [],
                projects: [],
                employees: [],
                move_partners: [],
            },
            data: null,
        });

        onWillStart(async () => {
            await loadJS("/web/static/lib/Chart/Chart.js");
            await this.loadOptions();
            if (this.state.filters.report_id) {
                await this.loadDashboard();
            } else {
                this.state.loading = false;
            }
        });

        onMounted(() => {
            this._scheduleChartsRender();
        });

        // After filter reload, canvases are remounted only after OWL patches the DOM
        onPatched(() => {
            if (this._chartsNeedRender && !this.state.loading && this.state.data) {
                this._chartsNeedRender = false;
                this.renderCharts();
            }
        });

        onWillUnmount(() => {
            this.destroyCharts();
        });
    }

    _scheduleChartsRender() {
        this._chartsNeedRender = true;
        // Fallback if onPatched already ran for this cycle
        requestAnimationFrame(() => {
            if (this._chartsNeedRender && !this.state.loading && this.state.data) {
                this._chartsNeedRender = false;
                this.renderCharts();
            }
        });
    }

    async loadOptions() {
        const options = await this.orm.call(
            "bo.analytic.project.dashboard",
            "get_filter_options",
            [
                this.state.filters.report_id || false,
                this.state.filters.partner_id || false,
            ],
        );
        this.state.options = options;
        if (!this.state.filters.report_id && options.reports.length) {
            this.state.filters.report_id = options.reports[0].id;
        }
        // Drop brand if it no longer belongs to the selected customer
        if (
            this.state.filters.brand_id &&
            !options.brands.some((b) => b.id === this.state.filters.brand_id)
        ) {
            this.state.filters.brand_id = false;
        }
    }

    async loadDashboard() {
        if (!this.state.filters.report_id) {
            this.state.data = null;
            this.state.loading = false;
            this.destroyCharts();
            return;
        }
        this.destroyCharts();
        this.state.loading = true;
        try {
            const data = await this.orm.call(
                "bo.analytic.project.dashboard",
                "get_dashboard_data",
                [this.state.filters],
            );
            this.state.data = data;
            await this.loadOptions();
        } catch (error) {
            this.notification.add(error.data?.message || error.message || String(error), {
                type: "danger",
            });
            this.state.data = null;
        } finally {
            this.state.loading = false;
            this._scheduleChartsRender();
        }
    }

    async onFilterChange(field, ev) {
        let value = ev.target.value;
        if (["report_id", "partner_id", "brand_id", "project_id", "employee_id", "move_partner_id"].includes(field)) {
            value = value ? parseInt(value, 10) : false;
        }
        if (["date_from", "date_to"].includes(field)) {
            value = value || false;
        }
        this.state.filters[field] = value;
        if (field === "report_id") {
            this.state.filters.partner_id = false;
            this.state.filters.brand_id = false;
            this.state.filters.project_id = false;
            this.state.filters.employee_id = false;
            this.state.filters.move_partner_id = false;
            await this.loadOptions();
        }
        if (field === "partner_id") {
            this.state.filters.brand_id = false;
            this.state.filters.project_id = false;
            await this.loadOptions();
        }
        await this.loadDashboard();
    }

    destroyCharts() {
        for (const chart of this.charts) {
            try {
                chart.destroy();
            } catch (_err) {
                // Canvas may already be gone after OWL unmount
            }
        }
        this.charts = [];
    }

    renderCharts() {
        this.destroyCharts();
        if (!this.state.data || this.state.loading || typeof Chart === "undefined") {
            return;
        }
        // Refs are only available when the charts section is mounted
        if (!this.ebitdaChartRef.el || !this.projectChartRef.el || !this.thirdPartyChartRef.el) {
            this._chartsNeedRender = true;
            return;
        }
        this._renderEbitdaChart();
        this._renderProjectChart();
        this._renderThirdPartyChart();
    }

    _renderEbitdaChart() {
        const canvas = this.ebitdaChartRef.el;
        if (!canvas) {
            return;
        }
        const rows = this.state.data.ebitda_by_customer || [];
        const labels = rows.length ? rows.map((r) => r.name) : ["No data"];
        const values = rows.length ? rows.map((r) => r.ebitda) : [0];
        const colors = values.map((v) => (v >= 0 ? "#2ecc71" : "#e67e22"));
        const chart = new Chart(canvas, {
            type: "bar",
            data: {
                labels,
                datasets: [{
                    label: "EBITDA",
                    data: values,
                    backgroundColor: colors,
                }],
            },
            options: {
                indexAxis: "y",
                responsive: true,
                maintainAspectRatio: false,
                plugins: { legend: { display: false } },
            },
        });
        this.charts.push(chart);
    }

    _renderProjectChart() {
        const canvas = this.projectChartRef.el;
        if (!canvas) {
            return;
        }
        const rows = this.state.data.by_project || [];
        const labels = rows.length ? rows.map((r) => r.name) : ["No data"];
        const chart = new Chart(canvas, {
            type: "bar",
            data: {
                labels,
                datasets: [
                    {
                        label: "Income",
                        data: rows.length ? rows.map((r) => r.income) : [0],
                        backgroundColor: "#3498db",
                    },
                    {
                        label: "Costs",
                        data: rows.length ? rows.map((r) => r.cost) : [0],
                        backgroundColor: "#e67e22",
                    },
                    {
                        label: "Expenses",
                        data: rows.length ? rows.map((r) => r.expense) : [0],
                        backgroundColor: "#f1c40f",
                    },
                ],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                scales: {
                    x: { stacked: false },
                    y: { beginAtZero: true },
                },
            },
        });
        this.charts.push(chart);
    }

    _renderThirdPartyChart() {
        const canvas = this.thirdPartyChartRef.el;
        if (!canvas) {
            return;
        }
        const rows = this.state.data.by_third_party || [];
        const count = rows.length || 1;
        // Grow with legend items so many values do not crush the doughnut
        const boxHeight = Math.min(560, Math.max(280, 160 + count * 22));
        const box = this.thirdPartyChartBoxRef.el || canvas.parentElement;
        if (box) {
            box.style.height = `${boxHeight}px`;
        }
        const palette = ["#3498db", "#2ecc71", "#e67e22", "#9b59b6", "#1abc9c", "#e74c3c", "#34495e"];
        const labels = rows.length ? rows.map((r) => r.name) : ["No data"];
        const values = rows.length ? rows.map((r) => r.amount) : [0];
        const chart = new Chart(canvas, {
            type: "doughnut",
            data: {
                labels,
                datasets: [{
                    data: values,
                    backgroundColor: values.map((_, idx) => palette[idx % palette.length]),
                }],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                layout: {
                    padding: { top: 4, bottom: 4 },
                },
                plugins: {
                    legend: {
                        position: count > 8 ? "right" : "bottom",
                        align: "start",
                        labels: {
                            boxWidth: 12,
                            boxHeight: 12,
                            padding: 8,
                            font: { size: count > 12 ? 10 : 11 },
                        },
                    },
                },
            },
        });
        this.charts.push(chart);
    }

    async onExportExcel() {
        if (!this.state.filters.report_id) {
            return;
        }
        const action = await this.orm.call(
            "bo.analytic.project.dashboard",
            "export_excel",
            [this.state.filters],
        );
        if (action) {
            await this.action.doAction(action);
        }
    }

    async onExportPdf() {
        if (!this.state.filters.report_id) {
            return;
        }
        const action = await this.orm.call(
            "bo.analytic.project.dashboard",
            "export_pdf",
            [this.state.filters],
        );
        if (action) {
            await this.action.doAction(action);
        }
    }

    formatSeries(series) {
        if (!series || !series.length) {
            return "—";
        }
        return series.map((v) => Number(v).toFixed(0)).join(" · ");
    }
}

BoAnalyticProjectDashboard.template = "bo_analytic_labor_cost.Dashboard";
BoAnalyticProjectDashboard.props = {
    action: { type: Object },
    actionId: { type: Number, optional: true },
    className: { type: String, optional: true },
    "*": true,
};

registry.category("actions").add("bo_analytic_project_dashboard", BoAnalyticProjectDashboard);
