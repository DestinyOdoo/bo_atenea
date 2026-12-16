/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { SignablePDFIframe } from "@sign/components/sign_request/signable_PDF_iframe";

const ALPHA_INK = 16;

/**
 * Slide the ink to the left edge of the same canvas.
 * The box size does not change and the strokes are not scaled.
 * Nothing is clipped: the shift stops at the right-hand empty margin.
 */
function shiftSignatureLeft(dataUrl) {
    return new Promise((resolve) => {
        const image = new Image();
        image.onload = () => {
            const width = image.width;
            const height = image.height;
            if (!width || !height) {
                resolve(dataUrl);
                return;
            }
            const canvas = document.createElement("canvas");
            canvas.width = width;
            canvas.height = height;
            const context = canvas.getContext("2d", { willReadFrequently: true });
            context.drawImage(image, 0, 0);
            const pixels = context.getImageData(0, 0, width, height).data;
            let left = width;
            let right = -1;
            for (let x = 0; x < width; x++) {
                for (let y = 0; y < height; y++) {
                    if (pixels[(y * width + x) * 4 + 3] > ALPHA_INK) {
                        if (x < left) {
                            left = x;
                        }
                        if (x > right) {
                            right = x;
                        }
                        break;
                    }
                }
            }
            const roomOnRight = right < 0 ? 0 : width - 1 - right;
            const shift = Math.min(left, roomOnRight);
            if (shift <= 1) {
                resolve(dataUrl);
                return;
            }
            context.clearRect(0, 0, width, height);
            context.drawImage(image, -shift, 0);
            resolve(canvas.toDataURL("image/png"));
        };
        image.onerror = () => resolve(dataUrl);
        image.src = dataUrl;
    });
}

patch(SignablePDFIframe.prototype, {
    fillItemWithSignature(signatureItem, image, frameData = false) {
        const alignLeft = (signatureItem.style.textAlign || "") === "left";
        if (!alignLeft || !image) {
            return super.fillItemWithSignature(signatureItem, image, frameData);
        }
        const flush = shiftSignatureLeft(image).then((shifted) => {
            super.fillItemWithSignature(signatureItem, shifted || image, frameData);
        });
        signatureItem._boHiringFlush = flush.finally(() => {
            signatureItem._boHiringFlush = null;
        });
        return signatureItem._boHiringFlush;
    },

    signDocument() {
        const pending = [];
        for (const page in this.signItems) {
            for (const item of Object.values(this.signItems[page])) {
                if (item.el && item.el._boHiringFlush) {
                    pending.push(item.el._boHiringFlush);
                }
            }
        }
        return Promise.all(pending).then(() => super.signDocument());
    },
});
