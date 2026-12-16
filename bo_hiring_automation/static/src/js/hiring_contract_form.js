/* Plain website script: cascade country → state → city on the contract form. */

function rebuildNamedSelect(select, items, selectedId) {
    if (!select) {
        return;
    }
    const current = selectedId || select.value || '';
    select.innerHTML = '';
    const empty = document.createElement('option');
    empty.value = '';
    select.appendChild(empty);
    let matched = false;
    items.forEach((item) => {
        const opt = document.createElement('option');
        opt.value = item.id;
        opt.textContent = item.name;
        if (String(item.id) === String(current)) {
            opt.selected = true;
            matched = true;
        }
        select.appendChild(opt);
    });
    if (!matched) {
        select.value = '';
    }
    return select.value || '';
}

function jsonRpc(url, params) {
    return fetch(url, {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({
            jsonrpc: '2.0',
            method: 'call',
            params: params || {},
            id: Date.now(),
        }),
    }).then((response) => response.json()).then((data) => (data && data.result) || {});
}

function loadCities(stateSelectId, countrySelectId, citySelectId) {
    const stateSelect = document.getElementById(stateSelectId);
    const countrySelect = document.getElementById(countrySelectId);
    const citySelect = document.getElementById(citySelectId);
    if (!citySelect) {
        return Promise.resolve();
    }
    const selectedId = citySelect.value;
    return jsonRpc('/hiring/contract/cities', {
        state_id: stateSelect ? stateSelect.value || false : false,
        country_id: countrySelect ? countrySelect.value || false : false,
        selected_id: selectedId || false,
    })
        .then((result) => {
            rebuildNamedSelect(citySelect, result.cities || [], selectedId);
        })
        .catch(() => {
            /* keep current options */
        });
}

function loadStates(stateSelectId, countrySelectId, citySelectId) {
    const stateSelect = document.getElementById(stateSelectId);
    const countrySelect = document.getElementById(countrySelectId);
    if (!stateSelect || !countrySelect) {
        return loadCities(stateSelectId, countrySelectId, citySelectId);
    }
    const selectedId = stateSelect.value;
    return jsonRpc('/hiring/contract/states', {
        country_id: countrySelect.value || false,
        selected_id: selectedId || false,
    })
        .then((result) => {
            rebuildNamedSelect(stateSelect, result.states || [], selectedId);
            return loadCities(stateSelectId, countrySelectId, citySelectId);
        })
        .catch(() => {
            /* keep current options */
        });
}

function bindCascade(stateSelectId, countrySelectId, citySelectId) {
    const stateSelect = document.getElementById(stateSelectId);
    const countrySelect = document.getElementById(countrySelectId);
    if (stateSelect) {
        stateSelect.addEventListener('change', () => {
            loadCities(stateSelectId, countrySelectId, citySelectId);
        });
    }
    if (countrySelect) {
        countrySelect.addEventListener('change', () => {
            // Country changed: refresh states for that country, then cities.
            if (stateSelect) {
                stateSelect.value = '';
            }
            const citySelect = document.getElementById(citySelectId);
            if (citySelect) {
                citySelect.value = '';
            }
            loadStates(stateSelectId, countrySelectId, citySelectId);
        });
    }
}

function bindBirthdayMinAge() {
    const birthday = document.getElementById('bo_hiring_contract_birthday');
    const form = document.querySelector('.o_bo_hiring_contract_form form');
    if (!birthday || !form) {
        return;
    }
    const minAge = parseInt(birthday.dataset.minAge || '16', 10);
    const validate = () => {
        if (!birthday.value) {
            birthday.setCustomValidity('');
            return true;
        }
        const birthDate = new Date(`${birthday.value}T00:00:00`);
        if (Number.isNaN(birthDate.getTime())) {
            birthday.setCustomValidity('Invalid date of birth.');
            return false;
        }
        const limit = new Date();
        limit.setHours(0, 0, 0, 0);
        limit.setFullYear(limit.getFullYear() - minAge);
        if (birthDate > limit) {
            birthday.setCustomValidity(
                `The applicant must be at least ${minAge} years old.`,
            );
            return false;
        }
        birthday.setCustomValidity('');
        return true;
    };
    birthday.addEventListener('change', validate);
    birthday.addEventListener('input', validate);
    form.addEventListener('submit', (event) => {
        if (!validate()) {
            event.preventDefault();
            birthday.reportValidity();
        }
    });
}

function initHiringContractFormCities() {
    if (!document.querySelector('.o_bo_hiring_contract_form')) {
        return;
    }
    bindCascade(
        'bo_hiring_contract_state_id',
        'bo_hiring_contract_country_id',
        'bo_hiring_contract_city_id',
    );
    bindCascade(
        'bo_hiring_contract_state_of_birth_id',
        'bo_hiring_contract_country_of_birth_id',
        'bo_hiring_contract_city_of_birth_id',
    );
    bindBirthdayMinAge();
}

if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initHiringContractFormCities);
} else {
    initHiringContractFormCities();
}
