(function () {
    'use strict';

    let addressData = { states: [], cities: [] };

    function getAddressData() {
        const el = document.getElementById('supplier_registration_address_data');
        if (!el) {
            return { states: [], cities: [] };
        }
        try {
            return JSON.parse(el.textContent || '{}');
        } catch (_err) {
            return { states: [], cities: [] };
        }
    }

    function rebuildSelectOptions(select, items, placeholder, currentValue) {
        if (!select) {
            return;
        }
        select.innerHTML = '';
        const emptyOption = document.createElement('option');
        emptyOption.value = '';
        emptyOption.textContent = placeholder;
        select.appendChild(emptyOption);

        for (const item of items) {
            const opt = document.createElement('option');
            opt.value = item.id;
            opt.textContent = item.name;
            if (String(item.id) === String(currentValue)) {
                opt.selected = true;
            }
            select.appendChild(opt);
        }
    }

    function rebuildStateOptions(countryId, currentValue) {
        const stateSelect = document.getElementById('state_id');
        if (!stateSelect) {
            return;
        }
        const states = countryId
            ? addressData.states.filter(
                (state) => String(state.country_id) === String(countryId),
            )
            : [];
        rebuildSelectOptions(stateSelect, states, 'Seleccione...', currentValue);
    }

    function rebuildCityOptions(stateId, currentValue) {
        const citySelect = document.getElementById('city_id');
        const countrySelect = document.getElementById('country_id');
        if (!citySelect) {
            return;
        }
        let cities = [];
        if (stateId) {
            cities = addressData.cities.filter(
                (city) => String(city.state_id) === String(stateId),
            );
            if (!cities.length && countrySelect && countrySelect.value) {
                cities = addressData.cities.filter(
                    (city) => String(city.country_id) === String(countrySelect.value),
                );
            }
        }
        rebuildSelectOptions(citySelect, cities, 'Seleccione...', currentValue);
    }

    function initSupplierRegistrationAddress() {
        const countrySelect = document.getElementById('country_id');
        const stateSelect = document.getElementById('state_id');
        const citySelect = document.getElementById('city_id');
        if (!countrySelect || !stateSelect || !citySelect) {
            return;
        }

        addressData = getAddressData();
        const savedState = stateSelect.value;
        const savedCity = citySelect.value;

        rebuildStateOptions(countrySelect.value, savedState);
        rebuildCityOptions(stateSelect.value, savedCity);

        countrySelect.addEventListener('change', function () {
            rebuildStateOptions(countrySelect.value, '');
            rebuildCityOptions('', '');
        });
        stateSelect.addEventListener('change', function () {
            rebuildCityOptions(stateSelect.value, '');
        });
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initSupplierRegistrationAddress);
    } else {
        initSupplierRegistrationAddress();
    }
})();
