/* @odoo-module */

import { DocumentsInspector, inspectorFields } from "@documents/views/inspector/documents_inspector";
import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";

// Add document_manage_id to inspector fields
inspectorFields.push("document_manage_id");

// Patch the DocumentsInspector
patch(DocumentsInspector.prototype, {
    setup() {
        super.setup(...arguments);
        this.state.hasDocumentManageAccess = false;
        this.setupDocumentManageField();
        this.checkUserPermissions();
    },

    async checkUserPermissions() {
        try {
            // Check if user has access to documents.manage model
            const hasAccess = await this.orm.call(
                "documents.manage",
                "check_access_rights",
                ["read"],
                { raise_exception: false }
            );
            this.state.hasDocumentManageAccess = hasAccess;
        } catch (error) {
            console.error("Error checking permissions:", error);
            this.state.hasDocumentManageAccess = false;
        }
    },

    async setupDocumentManageField() {
        if (this.props.documents.length === 1) {
            await this.loadDefaultDocument(this.props.documents[0]);
        }
    },

    async loadDefaultDocument(record) {
        if (!record || !record.resId || !this.state.hasDocumentManageAccess) {
            return;
        }

        try {
            // Ask if a document_manage record is already linked
            const manageId = await this.orm.call(
                "documents.document",
                "get_default_document_management",
                [[record.resId]]
            );

            if (!manageId) {
                // No record – open creation form
                await this.openDocumentManageForm(record.resId);
            }

            // ✅ Force re-fetch of the updated field values
            await record.load();  // this ensures UI reflects the new document_manage_id

        } catch (error) {
            console.error("Error loading document management:", error);
            this.notificationService.add(
                _t("Failed to load document management"),
                { type: "danger" }
            );
        }
    },

    async openDocumentManageForm(documentId, existingRecordId = false) {
        if (!this.state.hasDocumentManageAccess) {
            return;
        }

        const context = {
            default_document_id: documentId,
        };

        const action = {
            type: 'ir.actions.act_window',
            res_model: 'documents.manage',
            name: existingRecordId ? _t('Document Management') : _t('New Document Management'),
            views: [[false, 'form']],
            target: 'new',
            context: context,
        };

        if (existingRecordId) {
            action.res_id = existingRecordId;
            action.flags = { mode: 'edit' };
        }

        await this.action.doAction(action, {
            onClose: async () => {
                if (this.props.documents.length === 1) {
                    await this.props.documents[0].load();
                }
            },
        });
    },

    getFieldProps(fieldName, additionalProps) {
        const props = super.getFieldProps(fieldName, additionalProps);

        if (fieldName === "document_manage_id") {
            props.domain = [["is_duplicate", "=", false]];
        }
        return props;
    },

    async onWillUpdateProps(nextProps) {
        await super.onWillUpdateProps(nextProps);

        if (
            nextProps.documents.length === 1 &&
            (!this.props.documents.length || this.props.documents[0].resId !== nextProps.documents[0].resId)
        ) {
            await this.loadDefaultDocument(nextProps.documents[0]);
        }
    },
});
