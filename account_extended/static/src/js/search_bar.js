/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { AccountReportSearchBar } from "@account_reports/components/account_report/search_bar/search_bar";


patch(AccountReportSearchBar.prototype, {
    search() {
        const query = this.searchText.el.value.trim().toLowerCase();
        const linesIDsMatched = [];

        if (query.length) {
            for (const line of this.controller.lines) {
                const lineName = line.name.trim().toLowerCase();
                let match = (lineName.indexOf(query) !== -1);

                if (!match) {
                    line.columns.find((column) => {
                        if (column.expression_label === 'partner_name') {
                            const columnName = column.name.trim().toLowerCase();
                            match = (columnName.indexOf(query) !== -1);
                        }
                    });
                }

                if (match) {
                    linesIDsMatched.push(line.id);
                }
            }
            this.controller.lines_searched = linesIDsMatched;
            this.controller.updateOption("filter_search_bar", query);
        } else {
            delete this.controller.lines_searched;
            this.controller.deleteOption("filter_search_bar");
        }
    },
});
