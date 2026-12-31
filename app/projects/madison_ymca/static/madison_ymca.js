(function () {
    var search = document.getElementById("ymca-admin-search");
    if (search) {
        function filterList(listSelector, emptySelector) {
            var list = document.querySelector(listSelector);
            var empty = document.querySelector(emptySelector);
            if (!list) {
                return;
            }
            var query = search.value.trim().toLowerCase();
            var visible = 0;
            list.querySelectorAll("[data-ymca-email]").forEach(function (item) {
                var email = item.getAttribute("data-ymca-email") || "";
                var show = !query || email.indexOf(query) !== -1;
                item.hidden = !show;
                if (show) {
                    visible += 1;
                }
            });
            list.hidden = visible === 0;
            if (empty) {
                empty.hidden = visible !== 0 || !query;
            }
        }

        search.addEventListener("input", function () {
            filterList("[data-ymca-admin-available]", "[data-ymca-admin-available-empty]");
            filterList("[data-ymca-admin-current]", "[data-ymca-admin-current-empty]");
        });
    }

    var nameFilter = document.querySelector("[data-ymca-name-filter]");
    var hideCanceled = document.querySelector("[data-ymca-hide-canceled]");
    var list = document.querySelector("[data-ymca-schedule-list]");
    var empty = document.querySelector("[data-ymca-filter-empty]");
    if (!list || (!nameFilter && !hideCanceled)) {
        return;
    }

    function currentQuery() {
        return nameFilter ? nameFilter.value.trim().toLowerCase() : "";
    }

    function hidingCanceled() {
        return Boolean(hideCanceled && hideCanceled.checked);
    }

    function updateUrl() {
        var url = new URL(window.location.href);
        var query = nameFilter ? nameFilter.value.trim() : "";
        if (query) {
            url.searchParams.set("q", query);
        } else {
            url.searchParams.delete("q");
        }
        if (hidingCanceled()) {
            url.searchParams.set("hide_canceled", "1");
        } else {
            url.searchParams.delete("hide_canceled");
        }
        window.history.replaceState({}, "", url);
        document.querySelectorAll(".ymca-day").forEach(function (link) {
            var href = new URL(link.href, window.location.origin);
            if (query) {
                href.searchParams.set("q", query);
            } else {
                href.searchParams.delete("q");
            }
            if (hidingCanceled()) {
                href.searchParams.set("hide_canceled", "1");
            } else {
                href.searchParams.delete("hide_canceled");
            }
            link.href = href.pathname + href.search;
        });
    }

    function applyScheduleFilters() {
        var query = currentQuery();
        var hide = hidingCanceled();
        var visible = 0;
        list.querySelectorAll("[data-ymca-class]").forEach(function (row) {
            var name = (row.getAttribute("data-ymca-class") || "").toLowerCase();
            var canceled = row.getAttribute("data-ymca-canceled") === "1";
            var show = (!query || name.indexOf(query) !== -1) && !(hide && canceled);
            row.hidden = !show;
            if (show) {
                visible += 1;
            }
        });
        list.querySelectorAll("[data-ymca-cal-day]").forEach(function (day) {
            var dayVisible = 0;
            day.querySelectorAll("[data-ymca-class]").forEach(function (row) {
                if (!row.hidden) {
                    dayVisible += 1;
                }
            });
            day.hidden = dayVisible === 0;
        });
        list.hidden = visible === 0;
        if (empty) {
            empty.hidden = visible !== 0;
        }
        updateUrl();
    }

    if (nameFilter) {
        nameFilter.addEventListener("input", applyScheduleFilters);
    }
    if (hideCanceled) {
        hideCanceled.addEventListener("change", applyScheduleFilters);
    }
    applyScheduleFilters();
})();
