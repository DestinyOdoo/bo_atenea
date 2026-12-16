/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { DocumentsInspectorField } from "@documents/views/inspector/documents_inspector_field";

debugger
patch(DocumentsInspectorField.prototype, {
    get fieldComponentProps() {
        debugger
        const props = super.fieldComponentProps;
        const record = this.props.record;

        const originalUpdate = record.update.bind(record);

        record.update = async (value) => {
            debugger
            await originalUpdate(value);

            if (value?.document_manage_id) {
                window.location.reload();
            }
        };

        return props;
    },
});
