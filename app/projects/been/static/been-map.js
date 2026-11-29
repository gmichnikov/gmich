(function () {
    const mapEl = document.getElementById("been-map");
    if (!mapEl || typeof maplibregl === "undefined") {
        return;
    }

    const map = new maplibregl.Map({
        container: mapEl,
        style: "https://tiles.openfreemap.org/styles/positron",
        center: [10, 20],
        zoom: 1.3,
        attributionControl: true,
    });
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-left");

    function escapeHtml(value) {
        return String(value || "")
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;");
    }

    function showMessage(text) {
        const note = document.createElement("p");
        note.className = "been-map-message";
        note.textContent = text;
        mapEl.appendChild(note);
    }

    function walkCoords(coords, bounds) {
        if (typeof coords[0] === "number") {
            bounds.extend(coords);
            return;
        }
        coords.forEach(function (part) {
            walkCoords(part, bounds);
        });
    }

    Promise.all([
        fetch(mapEl.dataset.mapUrl, { headers: { Accept: "application/json" } }).then(function (response) {
            if (!response.ok) {
                throw new Error("map");
            }
            return response.json();
        }),
        fetch(mapEl.dataset.countriesUrl).then(function (response) {
            if (!response.ok) {
                throw new Error("countries");
            }
            return response.json();
        }),
        fetch(mapEl.dataset.regionsUrl).then(function (response) {
            if (!response.ok) {
                throw new Error("regions");
            }
            return response.json();
        }),
    ])
        .then(function (results) {
            const data = results[0];
            const countries = results[1];
            const regions = results[2];
            const pins = {
                type: "FeatureCollection",
                features: (data.pins || []).map(function (pin) {
                    return {
                        type: "Feature",
                        geometry: { type: "Point", coordinates: [pin.lng, pin.lat] },
                        properties: {
                            name: pin.name,
                            label: pin.label || "",
                            water: Boolean(pin.water),
                        },
                    };
                }),
            };

            map.on("load", function () {
                map.addSource("been-countries", { type: "geojson", data: countries });
                map.addLayer({
                    id: "been-countries",
                    type: "fill",
                    source: "been-countries",
                    filter: ["in", ["get", "iso"], ["literal", data.countries || []]],
                    paint: { "fill-color": "#e6c36a", "fill-opacity": 0.55 },
                });

                map.addSource("been-regions", { type: "geojson", data: regions });
                map.addLayer({
                    id: "been-regions",
                    type: "fill",
                    source: "been-regions",
                    filter: ["in", ["get", "code"], ["literal", data.regions || []]],
                    paint: { "fill-color": "#d08a2c", "fill-opacity": 0.72 },
                });

                map.addSource("been-pins", { type: "geojson", data: pins });
                map.addLayer({
                    id: "been-pins",
                    type: "circle",
                    source: "been-pins",
                    paint: {
                        "circle-radius": ["case", ["get", "water"], 7, 5],
                        "circle-color": ["case", ["get", "water"], "#1d6fbf", "#243028"],
                        "circle-stroke-width": 2,
                        "circle-stroke-color": "#ffffff",
                    },
                });

                map.on("click", "been-pins", function (event) {
                    const feature = event.features && event.features[0];
                    if (!feature) {
                        return;
                    }
                    const props = feature.properties || {};
                    const label = props.label ? "<br>" + escapeHtml(props.label) : "";
                    new maplibregl.Popup({ offset: 12 })
                        .setLngLat(feature.geometry.coordinates)
                        .setHTML("<strong>" + escapeHtml(props.name) + "</strong>" + label)
                        .addTo(map);
                });
                map.on("mouseenter", "been-pins", function () {
                    map.getCanvas().style.cursor = "pointer";
                });
                map.on("mouseleave", "been-pins", function () {
                    map.getCanvas().style.cursor = "";
                });

                if (pins.features.length) {
                    const bounds = new maplibregl.LngLatBounds();
                    pins.features.forEach(function (feature) {
                        bounds.extend(feature.geometry.coordinates);
                    });
                    map.fitBounds(bounds, { padding: 48, maxZoom: 5, duration: 0 });
                } else {
                    const bounds = new maplibregl.LngLatBounds();
                    let any = false;
                    const regionCodes = new Set(data.regions || []);
                    const countryCodes = new Set(data.countries || []);
                    regions.features.forEach(function (feature) {
                        if (!regionCodes.has(feature.properties.code)) {
                            return;
                        }
                        walkCoords(feature.geometry.coordinates, bounds);
                        any = true;
                    });
                    if (!any) {
                        countries.features.forEach(function (feature) {
                            if (!countryCodes.has(feature.properties.iso)) {
                                return;
                            }
                            walkCoords(feature.geometry.coordinates, bounds);
                            any = true;
                        });
                    }
                    if (any) {
                        map.fitBounds(bounds, { padding: 48, maxZoom: 4, duration: 0 });
                    }
                }
            });
        })
        .catch(function () {
            showMessage("The map could not load.");
        });
})();
