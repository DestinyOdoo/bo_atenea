/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { SignablePDFIframe } from "@sign/components/sign_request/signable_PDF_iframe";

/**
 * After signing a supplier-portal document:
 * - if the request is fully signed, redirect to /my/supplier/documents
 * - if the same partner still has another role to sign, open that next item
 * - otherwise keep the standard Thank You dialog
 */
patch(SignablePDFIframe.prototype, {
    async openThankYouDialog() {
        const autoRedirectInput = document.querySelector(
            "#o_sign_supplier_portal_auto_redirect"
        );
        const redirectURL =
            autoRedirectInput?.value ||
            (this.props.redirectURL &&
            String(this.props.redirectURL).includes("/my/supplier/documents")
                ? this.props.redirectURL
                : null);

        if (!redirectURL) {
            return super.openThankYouDialog(...arguments);
        }

        try {
            const requestId =
                this.props.requestID ||
                document.querySelector("#o_sign_input_sign_request_id")?.value;
            const requestToken = document.querySelector(
                "#o_sign_input_sign_request_token"
            )?.value;
            const itemToken =
                this.props.accessToken ||
                document.querySelector("#o_sign_input_access_token")?.value;

            if (requestId && requestToken) {
                const state = await this.rpc(
                    `/sign/sign_request_state/${requestId}/${requestToken}`
                );
                if (state === "signed") {
                    window.location.assign(redirectURL);
                    return;
                }
            }

            if (requestId && itemToken) {
                const nextInfo = await this.rpc(
                    `/sign/supplier_portal_next/${requestId}/${itemToken}`
                );
                if (nextInfo?.next_url) {
                    window.location.assign(nextInfo.next_url);
                    return;
                }
                if (nextInfo?.done) {
                    window.location.assign(redirectURL);
                    return;
                }
            }
        } catch (_error) {
            // Fall back to Thank You dialog if status/next lookup fails.
        }

        return super.openThankYouDialog(...arguments);
    },
});
