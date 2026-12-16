/* Portal feedback page: Chosen AI generate / regenerate. */

function boHiringFeedbackInit() {
    var form = document.querySelector('form.o_bo_hiring_card');
    var chosenWrap = document.getElementById('o_bo_hiring_chosen_feedback_wrap');
    if (!form || !chosenWrap || chosenWrap.dataset.boHiringFeedbackReady === '1') {
        return;
    }
    chosenWrap.dataset.boHiringFeedbackReady = '1';

    var radios = document.querySelectorAll('input[name="bo_hiring_selection_outcome"]');
    var discardedWrap = document.getElementById('o_bo_hiring_discarded_feedback_wrap');
    var rejectionDraftWrap = document.getElementById('o_bo_hiring_rejection_draft_wrap');
    var chosenInput = document.getElementById('bo_hiring_chosen_feedback');
    var discardedInput = document.getElementById('bo_hiring_rejection_reason');
    var chosenLoading = document.getElementById('o_bo_hiring_chosen_loading');
    var regenerateBtn = document.getElementById('o_bo_hiring_regenerate_chosen');
    var errorBox = document.getElementById('o_bo_hiring_chosen_error');
    var csrfInput = form.querySelector('input[name="csrf_token"]');
    var generateUrl = chosenWrap.getAttribute('data-generate-url') || '';
    var chosenAbort = null;
    var lastChosenOutcome = false;

    function setChosenError(message) {
        if (!errorBox) {
            return;
        }
        if (message) {
            errorBox.textContent = message;
            errorBox.hidden = false;
        } else {
            errorBox.textContent = '';
            errorBox.hidden = true;
        }
    }

    function setChosenBusy(busy) {
        if (chosenLoading) {
            chosenLoading.hidden = !busy;
        }
        if (chosenInput) {
            chosenInput.disabled = !!busy;
        }
        if (regenerateBtn) {
            regenerateBtn.disabled = !!busy;
        }
    }

    function generateChosenFeedback(force) {
        if (!chosenInput || !csrfInput || !generateUrl) {
            setChosenError('No se pudo preparar la regeneración con IA.');
            return;
        }
        if (chosenAbort) {
            chosenAbort.abort();
            chosenAbort = null;
        }
        setChosenError('');
        setChosenBusy(true);
        var controller = new AbortController();
        chosenAbort = controller;
        var body = new URLSearchParams();
        body.set('csrf_token', csrfInput.value);
        if (force) {
            body.set('force', '1');
        }
        fetch(generateUrl, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/x-www-form-urlencoded',
                'X-Requested-With': 'XMLHttpRequest',
            },
            body: body.toString(),
            credentials: 'same-origin',
            signal: controller.signal,
        }).then(function (response) {
            var contentType = response.headers.get('content-type') || '';
            if (!response.ok) {
                throw new Error('HTTP ' + response.status);
            }
            if (contentType.indexOf('application/json') === -1) {
                throw new Error('Respuesta no JSON del servidor');
            }
            return response.json();
        }).then(function (data) {
            if (data && Object.prototype.hasOwnProperty.call(data, 'chosen_feedback')) {
                chosenInput.value = data.chosen_feedback || '';
            }
            if (data && data.ok === false && data.error) {
                setChosenError(data.error);
            }
        }).catch(function (err) {
            if (err && err.name === 'AbortError') {
                return;
            }
            setChosenError(
                (err && err.message)
                    ? err.message
                    : 'No se pudo regenerar el feedback con IA.'
            );
        }).finally(function () {
            if (chosenAbort === controller) {
                chosenAbort = null;
            }
            setChosenBusy(false);
        });
    }

    function syncFeedbackFields(fromUser) {
        var selected = document.querySelector('input[name="bo_hiring_selection_outcome"]:checked');
        var outcome = selected ? selected.value : '';
        var isChosen = outcome === 'chosen';
        var isDiscarded = outcome === 'discarded' || outcome === 'other';
        if (chosenWrap) {
            chosenWrap.hidden = !isChosen;
        }
        if (discardedWrap) {
            discardedWrap.hidden = !isDiscarded;
        }
        if (rejectionDraftWrap) {
            rejectionDraftWrap.hidden = isChosen;
        }
        if (chosenInput) {
            if (isChosen) {
                chosenInput.setAttribute('required', 'required');
            } else {
                chosenInput.removeAttribute('required');
            }
        }
        if (discardedInput) {
            if (isDiscarded) {
                discardedInput.setAttribute('required', 'required');
            } else {
                discardedInput.removeAttribute('required');
            }
        }
        if (isChosen && !lastChosenOutcome) {
            var empty = !(chosenInput && chosenInput.value.trim());
            if (fromUser || empty) {
                generateChosenFeedback(true);
            }
        }
        lastChosenOutcome = isChosen;
    }

    radios.forEach(function (radio) {
        radio.addEventListener('change', function () {
            syncFeedbackFields(true);
        });
    });
    if (regenerateBtn) {
        regenerateBtn.addEventListener('click', function (ev) {
            ev.preventDefault();
            ev.stopPropagation();
            generateChosenFeedback(true);
        });
    }
    syncFeedbackFields(false);
}

if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boHiringFeedbackInit);
} else {
    boHiringFeedbackInit();
}
