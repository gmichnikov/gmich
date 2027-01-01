(function (root, factory) {
    if (typeof module === "object" && module.exports) {
        module.exports = factory();
    } else {
        root.Year2027 = factory();
    }
})(typeof self !== "undefined" ? self : this, function () {
    var YEAR_START_MS = Date.parse("2027-01-01T00:00:00-05:00");
    var YEAR_END_MS = Date.parse("2028-01-01T00:00:00-05:00");
    var HOUR_MS = 60 * 60 * 1000;
    var HOURS_IN_YEAR = 8760;
    var DURATION_MS = YEAR_END_MS - YEAR_START_MS;

    function formatPercent(elapsedMs) {
        if (elapsedMs <= 0) {
            return "0.000";
        }
        if (elapsedMs >= DURATION_MS) {
            return "100.000";
        }
        var thousandths = Math.floor((elapsedMs * 100000) / DURATION_MS);
        var whole = Math.floor(thousandths / 1000);
        var frac = thousandths % 1000;
        return whole + "." + String(frac).padStart(3, "0");
    }

    function getProgress(nowMs) {
        if (nowMs < YEAR_START_MS) {
            return {
                percent: "0.000",
                completedHours: 0,
                currentHour: -1,
            };
        }
        if (nowMs >= YEAR_END_MS) {
            return {
                percent: "100.000",
                completedHours: HOURS_IN_YEAR,
                currentHour: -1,
            };
        }

        var elapsedMs = nowMs - YEAR_START_MS;
        var completedHours = Math.floor(elapsedMs / HOUR_MS);
        return {
            percent: formatPercent(elapsedMs),
            completedHours: completedHours,
            currentHour: completedHours,
        };
    }

    function buildGrid(grid) {
        var cells = new Array(HOURS_IN_YEAR);
        var fragment = document.createDocumentFragment();
        for (var i = 0; i < HOURS_IN_YEAR; i += 1) {
            var cell = document.createElement("div");
            cell.className = "y27-cell";
            fragment.appendChild(cell);
            cells[i] = cell;
        }
        grid.appendChild(fragment);
        return cells;
    }

    function setCellState(cell, state) {
        cell.classList.remove("y27-cell-done", "y27-cell-now");
        if (state === "done") {
            cell.classList.add("y27-cell-done");
        } else if (state === "now") {
            cell.classList.add("y27-cell-now");
        }
    }

    function applyGrid(cells, completedHours, currentHour, previous) {
        if (
            previous &&
            previous.completedHours === completedHours &&
            previous.currentHour === currentHour
        ) {
            return;
        }

        var start = 0;
        var end = HOURS_IN_YEAR;
        if (previous) {
            start = Math.min(previous.completedHours, completedHours);
            if (previous.currentHour >= 0) {
                start = Math.min(start, previous.currentHour);
            }
            if (currentHour >= 0) {
                start = Math.min(start, currentHour);
            }
            end = Math.max(previous.completedHours, completedHours) + 1;
            if (previous.currentHour >= 0) {
                end = Math.max(end, previous.currentHour + 1);
            }
            if (currentHour >= 0) {
                end = Math.max(end, currentHour + 1);
            }
            start = Math.max(0, start);
            end = Math.min(HOURS_IN_YEAR, end);
        }

        for (var i = start; i < end; i += 1) {
            if (i < completedHours) {
                setCellState(cells[i], "done");
            } else if (i === currentHour) {
                setCellState(cells[i], "now");
            } else {
                setCellState(cells[i], "empty");
            }
        }
    }

    function startPage() {
        var percentEl = document.getElementById("y27-percent");
        var grid = document.getElementById("y27-grid");
        if (!percentEl || !grid) {
            return;
        }

        var cells = buildGrid(grid);
        var previous = null;

        function refresh() {
            var progress = getProgress(Date.now());
            percentEl.textContent = progress.percent + "%";
            applyGrid(cells, progress.completedHours, progress.currentHour, previous);
            previous = {
                completedHours: progress.completedHours,
                currentHour: progress.currentHour,
            };
        }

        refresh();
        setInterval(refresh, 1000);
        document.addEventListener("visibilitychange", function () {
            if (!document.hidden) {
                refresh();
            }
        });
    }

    if (typeof document !== "undefined") {
        if (document.readyState === "loading") {
            document.addEventListener("DOMContentLoaded", startPage);
        } else {
            startPage();
        }
    }

    return {
        YEAR_START_MS: YEAR_START_MS,
        YEAR_END_MS: YEAR_END_MS,
        HOURS_IN_YEAR: HOURS_IN_YEAR,
        DURATION_MS: DURATION_MS,
        getProgress: getProgress,
    };
});
