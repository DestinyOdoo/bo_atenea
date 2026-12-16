(function () {
    'use strict';

    const FOREIGN_NIT_CODE = 'external_id';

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

    function setFieldRequired(field, required) {
        if (!field) {
            return;
        }
        if (required) {
            field.setAttribute('required', 'required');
        } else {
            field.removeAttribute('required');
        }
    }

    function setLabelRequired(label, required, baseText) {
        if (!label) {
            return;
        }
        label.textContent = required ? `${baseText} *` : baseText;
    }

    function isForeignNitSelected() {
        const idSelect = document.getElementById('l10n_latam_identification_type_id');
        if (!idSelect || !idSelect.selectedOptions.length) {
            return false;
        }
        return idSelect.selectedOptions[0].dataset.documentCode === FOREIGN_NIT_CODE;
    }

    function toggleFiscalRequiredFields() {
        const foreignNit = isForeignNitSelected();
        const required = !foreignNit;
        setFieldRequired(document.getElementById('type_regime_id'), required);
        setFieldRequired(document.getElementById('type_liability_id'), required);
        setLabelRequired(
            document.getElementById('type_regime_label'),
            required,
            'Tipo de régimen',
        );
        setLabelRequired(
            document.getElementById('type_liability_label'),
            required,
            'Tipo de responsabilidad',
        );
    }

    function setSectionVisible(section, visible) {
        if (!section) {
            return;
        }
        section.classList.toggle('d-none', !visible);
    }

    function togglePaymentMethodSections() {
        const methodSelect = document.getElementById('payment_method');
        const bankSection = document.getElementById('bank_account_section');
        const platformSection = document.getElementById('payment_platform_section');
        const method = methodSelect ? methodSelect.value : 'colombia_bank';
        const isBank = method === 'colombia_bank';
        const isPlatform = method === 'payment_platform';

        setSectionVisible(bankSection, isBank);
        setSectionVisible(platformSection, isPlatform);

        setFieldRequired(document.getElementById('bank_id'), isBank);
        setFieldRequired(document.getElementById('acc_number'), isBank);
        setFieldRequired(document.getElementById('acc_type'), isBank);
        setFieldRequired(document.getElementById('payment_platform_id'), isPlatform);
        setFieldRequired(document.getElementById('payment_reference'), isPlatform);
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

    function initSupplierRegistrationForm() {
        initSupplierRegistrationAddress();

        const idSelect = document.getElementById('l10n_latam_identification_type_id');
        if (idSelect) {
            idSelect.addEventListener('change', toggleFiscalRequiredFields);
            toggleFiscalRequiredFields();
        }

        const methodSelect = document.getElementById('payment_method');
        if (methodSelect) {
            methodSelect.addEventListener('change', togglePaymentMethodSections);
            togglePaymentMethodSections();
        }
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initSupplierRegistrationForm);
    } else {
        initSupplierRegistrationForm();
    }
})();
