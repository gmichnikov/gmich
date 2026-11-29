(function () {
    const config = JSON.parse(document.getElementById("bbt-config").textContent);
    const csrf = document.querySelector('meta[name="csrf-token"]').getAttribute("content");
    const trackEl = document.getElementById("bbt-track");
    const statsEl = document.getElementById("bbt-stats");
    const statsBody = document.getElementById("bbt-stats-body");
    const modeBtn = document.getElementById("bbt-mode-btn");
    const lastEl = document.getElementById("bbt-last-event");
    const undoBtn = document.getElementById("bbt-undo");

    let events = config.events || [];
    let sending = false;
    const queue = [];
    let lastSameTap = { key: "", at: 0 };

    function describe(event) {
        const shotNames = {
            "Layup": "Layup",
            "Paint": "Paint",
            "Mid-range": "Mid-range",
            "3": "3",
            "3-Pointer": "3",
            "Free Throw": "FT",
            "Close 2": "Close 2",
            "Far 2": "Far 2",
        };
        if (event.category === "make") {
            return (shotNames[event.subcategory] || event.subcategory) + " make";
        }
        if (event.category === "miss") {
            return (shotNames[event.subcategory] || event.subcategory) + " miss";
        }
        if (event.category === "turnover") {
            if (event.subcategory === "Traveling") return "Travel";
            if (event.subcategory === "Steal") return "Stolen";
            return event.subcategory;
        }
        if (event.category === "rebound") return "Offensive rebound";
        return event.subcategory;
    }

    function showLast() {
        if (!events.length) {
            lastEl.textContent = "No events yet";
        } else {
            lastEl.textContent = describe(events[0]);
        }
        undoBtn.disabled = events.length === 0 || sending || queue.length > 0;
    }

    function headers() {
        return {
            "Content-Type": "application/json",
            "X-CSRFToken": csrf,
        };
    }

    async function pump() {
        if (sending) return;
        if (!queue.length) {
            showLast();
            return;
        }
        sending = true;
        undoBtn.disabled = true;
        const item = queue.shift();
        try {
            const response = await fetch(config.eventUrl, {
                method: "POST",
                headers: headers(),
                body: JSON.stringify({
                    event_category: item.category,
                    event_subcategory: item.subcategory,
                }),
            });
            const data = await response.json();
            if (!response.ok || !data.success) {
                throw new Error(data.error || "Save failed");
            }
            events.unshift(data.event);
        } catch (error) {
            queue.length = 0;
            lastEl.textContent = "Didn't save. Tap it again.";
            sending = false;
            undoBtn.disabled = events.length === 0;
            return;
        }
        sending = false;
        pump();
    }

    function enqueue(category, subcategory) {
        const key = category + "|" + subcategory;
        const now = Date.now();
        if (lastSameTap.key === key && now - lastSameTap.at < 350) {
            return;
        }
        lastSameTap = { key: key, at: now };
        queue.push({ category: category, subcategory: subcategory });
        lastEl.textContent = describe({ category: category, subcategory: subcategory });
        undoBtn.disabled = true;
        pump();
    }

    trackEl.addEventListener("click", function (event) {
        const button = event.target.closest("button[data-category]");
        if (!button) return;
        button.classList.add("bbt-tapped");
        setTimeout(function () {
            button.classList.remove("bbt-tapped");
        }, 180);
        enqueue(button.getAttribute("data-category"), button.getAttribute("data-sub"));
    });

    undoBtn.addEventListener("click", async function () {
        if (!events.length || sending || queue.length) return;
        sending = true;
        undoBtn.disabled = true;
        try {
            const response = await fetch(config.undoUrl, {
                method: "DELETE",
                headers: { "X-CSRFToken": csrf },
            });
            const data = await response.json();
            if (!response.ok || !data.success) {
                throw new Error(data.error || "Undo failed");
            }
            events.shift();
        } catch (error) {
            lastEl.textContent = "Couldn't undo.";
        }
        sending = false;
        showLast();
    });

    function shotText(row) {
        if (!row.attempts) return "0/0";
        const pct = Math.round((100 * row.makes) / row.attempts);
        return row.makes + "/" + row.attempts + " · " + pct + "%";
    }

    function addRow(parent, label, value) {
        const row = document.createElement("div");
        row.className = "bbt-stat-line";
        const name = document.createElement("span");
        name.textContent = label;
        const number = document.createElement("span");
        number.textContent = value;
        row.appendChild(name);
        row.appendChild(number);
        parent.appendChild(row);
    }

    function renderBlock(name, summary) {
        const section = document.createElement("section");
        section.className = "bbt-stats-block";
        if (name) {
            const heading = document.createElement("h2");
            heading.textContent = name;
            section.appendChild(heading);
        }
        const shots = document.createElement("div");
        shots.className = "bbt-stats-rows";
        summary.shots.concat(summary.legacy_shots).forEach(function (row) {
            addRow(shots, row.label, shotText(row));
        });
        section.appendChild(shots);

        const turnHeading = document.createElement("h3");
        turnHeading.textContent = "Turnovers";
        section.appendChild(turnHeading);
        const turns = document.createElement("div");
        turns.className = "bbt-stats-rows";
        summary.turnovers.forEach(function (row) {
            addRow(turns, row.label, String(row.count));
        });
        section.appendChild(turns);

        if (summary.rebounds) {
            const extra = document.createElement("div");
            extra.className = "bbt-stats-rows";
            addRow(extra, "Offensive rebounds", String(summary.rebounds));
            section.appendChild(extra);
        }
        return section;
    }

    async function showStats() {
        trackEl.hidden = true;
        statsEl.hidden = false;
        modeBtn.textContent = "Track";
        statsBody.textContent = "Loading…";
        while (sending || queue.length) {
            await new Promise(function (resolve) { setTimeout(resolve, 40); });
        }
        try {
            const response = await fetch(config.statsUrl);
            const data = await response.json();
            if (!response.ok) throw new Error(data.error || "Stats failed");
            statsBody.textContent = "";
            const title = document.createElement("h1");
            title.className = "bbt-stats-title";
            title.textContent = data.game_label;
            statsBody.appendChild(title);
            if (data.opponent) {
                statsBody.appendChild(renderBlock(data.your_name, data.your_team));
                statsBody.appendChild(renderBlock(data.opponent_name, data.opponent));
            } else {
                statsBody.appendChild(renderBlock(null, data.your_team));
            }
        } catch (error) {
            statsBody.textContent = "Couldn't load stats.";
        }
    }

    function showTrack() {
        statsEl.hidden = true;
        trackEl.hidden = false;
        modeBtn.textContent = "Stats";
    }

    modeBtn.addEventListener("click", function () {
        if (trackEl.hidden) showTrack();
        else showStats();
    });

    document.getElementById("bbt-delete").addEventListener("click", async function () {
        if (!window.confirm("Delete this game and every event in it?")) return;
        try {
            const response = await fetch(config.deleteUrl, {
                method: "DELETE",
                headers: { "X-CSRFToken": csrf },
            });
            const data = await response.json();
            if (!response.ok || !data.success) throw new Error(data.error || "Delete failed");
            window.location.href = config.gamesUrl;
        } catch (error) {
            statsBody.insertAdjacentHTML(
                "beforeend",
                '<p class="bbt-stats-error">Couldn\'t delete the game.</p>'
            );
        }
    });

    showLast();
})();
