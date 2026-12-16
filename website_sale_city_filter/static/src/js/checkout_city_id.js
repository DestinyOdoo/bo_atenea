/** @odoo-module **/

function updateCityNameInput(citySelect) {
    const cityNameInput = document.getElementById("city_name");
    if (!cityNameInput || !citySelect) {
        return;
    }
    const selected = citySelect.options[citySelect.selectedIndex];
    cityNameInput.value = selected && selected.value ? selected.text.trim() : "";
}

function rebuildCityOptions(citySelect, cities) {
    const currentValue = citySelect.value;
    citySelect.innerHTML = "";

    const emptyOption = document.createElement("option");
    emptyOption.value = "";
    emptyOption.textContent = "City...";
    citySelect.appendChild(emptyOption);

    for (const city of cities) {
        const opt = document.createElement("option");
        opt.value = city.id;
        opt.textContent = city.name;
        if (city.state_id) {
            opt.dataset.stateId = city.state_id;
        }
        if (String(city.id) === String(currentValue)) {
            opt.selected = true;
        }
        citySelect.appendChild(opt);
    }

    updateCityNameInput(citySelect);

    // If the current city_id is not part of the returned cities list,
    // clear selection to avoid saving an invalid city for the state.
    if (currentValue) {
        const stillExists = Array.from(citySelect.options).some(
            (opt) => String(opt.value) === String(currentValue),
        );
        if (!stillExists) {
            citySelect.value = "";
            updateCityNameInput(citySelect);
        }
    }
}

async function loadCitiesByCountryState() {
    const countrySelect = document.getElementById("country_id");
    const stateSelect = document.querySelector("select[name='state_id']");
    const citySelect = document.getElementById("city_id");
    if (!countrySelect || !citySelect) {
        return;
    }

    const countryId = countrySelect.value;
    if (!countryId) {
        rebuildCityOptions(citySelect, []);
        return;
    }

    const stateId = stateSelect ? stateSelect.value : "";
    const mode = countrySelect.getAttribute("mode") || "billing";
    const normalizedStateId =
        stateId && stateId !== "false" ? stateId : false;

    const payload = {
        jsonrpc: "2.0",
        method: "call",
        params: {
            state_id: normalizedStateId,
            mode,
        },
        id: null,
    };

    try {
        const response = await fetch(`/shop/city_infos/${countryId}`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload),
        });
        const data = await response.json();
        const cities = (data && data.result && data.result.cities) || [];
        rebuildCityOptions(citySelect, cities);
    } catch (_err) {
        rebuildCityOptions(citySelect, []);
    }
}

function wireCityFilter() {
    const countrySelect = document.getElementById("country_id");
    const stateSelect = document.querySelector("select[name='state_id']");
    const citySelect = document.getElementById("city_id");
    if (!citySelect) {
        return;
    }

    citySelect.addEventListener("change", () => updateCityNameInput(citySelect));

    if (countrySelect) {
        countrySelect.addEventListener("change", loadCitiesByCountryState);
    }
    if (stateSelect) {
        stateSelect.addEventListener("change", loadCitiesByCountryState);
    }

    updateCityNameInput(citySelect);
    loadCitiesByCountryState();
}

window.addEventListener("DOMContentLoaded", wireCityFilter);
