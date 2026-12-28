(function () {
    var STORAGE_KEY = "jbl-favorites";

    function loadFavorites() {
        try {
            var raw = window.localStorage.getItem(STORAGE_KEY);
            var parsed = raw ? JSON.parse(raw) : [];
            return Array.isArray(parsed) ? parsed : [];
        } catch (err) {
            return [];
        }
    }

    function saveFavorites(items) {
        window.localStorage.setItem(STORAGE_KEY, JSON.stringify(items));
    }

    function favoriteKey(item) {
        return item.type + ":" + item.id;
    }

    function isFavorite(items, type, id) {
        return items.some(function (item) {
            return item.type === type && item.id === id;
        });
    }

    function favoriteTeamIds(items) {
        return items
            .filter(function (item) {
                return item.type === "team";
            })
            .map(function (item) {
                return item.id;
            });
    }

    function renderStars() {
        var items = loadFavorites();
        document.querySelectorAll(".jbl-star").forEach(function (button) {
            var active = isFavorite(
                items,
                button.getAttribute("data-jbl-fav-type"),
                button.getAttribute("data-jbl-fav-id")
            );
            button.setAttribute("aria-pressed", active ? "true" : "false");
            button.classList.toggle("jbl-star-on", active);
            button.textContent = active ? "★" : "☆";
        });
    }

    function renderHomeFavorites() {
        var section = document.getElementById("favorites");
        var list = document.getElementById("jbl-favorites-list");
        if (!section || !list) {
            return;
        }
        var items = loadFavorites();
        list.innerHTML = "";
        items.forEach(function (item) {
            var li = document.createElement("li");
            li.className = "jbl-league-item";
            var link = document.createElement("a");
            link.href = item.href;
            link.textContent = item.name;
            li.appendChild(link);
            list.appendChild(li);
        });
        section.hidden = items.length === 0;
        updateHomeJump();
    }

    function loadFavoriteGames() {
        var node = document.getElementById("jbl-favorite-games");
        if (!node) {
            return {};
        }
        try {
            return JSON.parse(node.textContent || "{}");
        } catch (err) {
            return {};
        }
    }

    function gameCard(game, showScore) {
        var li = document.createElement("li");
        li.className = "jbl-game";
        li.setAttribute("data-jbl-home-team", game.home_slug);
        li.setAttribute("data-jbl-away-team", game.away_slug);

        var meta = document.createElement("div");
        meta.className = "jbl-game-meta";
        if (game.division_slug) {
            var division = document.createElement("a");
            division.href = "/jbl/leagues/" + game.division_slug;
            division.textContent = game.division;
            meta.appendChild(division);
            meta.appendChild(document.createTextNode(" · " + game.when));
        } else {
            meta.textContent = (game.division || "") + " · " + game.when;
        }
        li.appendChild(meta);

        if (showScore && game.played) {
            li.appendChild(scoreLine(game.away_team, game.away_slug, game.away_score, game.away_score > game.home_score, game.away_record));
            li.appendChild(scoreLine(game.home_team, game.home_slug, game.home_score, game.home_score > game.away_score, game.home_record));
        } else {
            var teams = document.createElement("div");
            teams.className = "jbl-game-teams";
            teams.appendChild(teamLink(game.away_team, game.away_slug, game.away_record));
            var at = document.createElement("span");
            at.className = "jbl-at";
            at.textContent = "at";
            teams.appendChild(at);
            teams.appendChild(teamLink(game.home_team, game.home_slug, game.home_record));
            li.appendChild(teams);
        }

        if (game.location || game.sub_site) {
            var gym = document.createElement("div");
            gym.className = "jbl-game-gym";
            if (game.location && game.gym_slug) {
                var gymLink = document.createElement("a");
                gymLink.className = "jbl-gym";
                gymLink.href = "/jbl/gyms/" + game.gym_slug;
                gymLink.textContent = game.location;
                gym.appendChild(gymLink);
                if (game.sub_site) {
                    gym.appendChild(document.createTextNode(" · " + game.sub_site));
                }
            } else {
                gym.textContent = game.gym || game.sub_site || "";
            }
            li.appendChild(gym);
        }
        return li;
    }

    function teamLink(name, slug, record) {
        var link = document.createElement("a");
        link.className = "jbl-team";
        link.href = "/jbl/teams/" + slug;
        link.setAttribute("data-jbl-team", slug);
        link.textContent = name;
        if (record) {
            var recordNode = document.createElement("span");
            recordNode.className = "jbl-record";
            recordNode.textContent = " (" + record + ")";
            link.appendChild(recordNode);
        }
        return link;
    }

    function scoreLine(name, slug, score, winner, record) {
        var row = document.createElement("div");
        row.className = "jbl-scoreline";
        var link = teamLink(name, slug, record);
        if (winner) {
            link.classList.add("jbl-winner");
        }
        var scoreNode = document.createElement("span");
        scoreNode.className = "jbl-score";
        scoreNode.textContent = score;
        row.appendChild(link);
        row.appendChild(scoreNode);
        return row;
    }

    function uniqueGames(games) {
        var seen = {};
        var unique = [];
        games.forEach(function (game) {
            if (!game || seen[game.id]) {
                return;
            }
            seen[game.id] = true;
            unique.push(game);
        });
        return unique;
    }

    function renderFavoriteGames() {
        var scoresSection = document.getElementById("favorite-scores");
        var upcomingSection = document.getElementById("favorite-upcoming");
        var scoresList = document.getElementById("jbl-favorite-scores");
        var upcomingList = document.getElementById("jbl-favorite-upcoming");
        if (!scoresSection || !upcomingSection || !scoresList || !upcomingList) {
            return;
        }
        var teamIds = favoriteTeamIds(loadFavorites());
        var index = loadFavoriteGames();
        var lastGames = [];
        var nextGames = [];
        teamIds.forEach(function (id) {
            var entry = index[id];
            if (!entry) {
                return;
            }
            if (entry.last) {
                lastGames.push(entry.last);
            }
            if (entry.next) {
                nextGames.push(entry.next);
            }
        });
        lastGames = uniqueGames(lastGames).sort(function (a, b) {
            return a.starts_at < b.starts_at ? 1 : -1;
        });
        nextGames = uniqueGames(nextGames).sort(function (a, b) {
            return a.starts_at > b.starts_at ? 1 : -1;
        });

        scoresList.innerHTML = "";
        lastGames.forEach(function (game) {
            scoresList.appendChild(gameCard(game, true));
        });
        upcomingList.innerHTML = "";
        nextGames.forEach(function (game) {
            upcomingList.appendChild(gameCard(game, false));
        });
        scoresSection.hidden = lastGames.length === 0;
        upcomingSection.hidden = nextGames.length === 0;
        updateHomeJump();
    }

    function updateHomeJump() {
        document.querySelectorAll("[data-jbl-jump-for]").forEach(function (link) {
            var section = document.getElementById(link.getAttribute("data-jbl-jump-for"));
            link.hidden = !section || section.hidden;
        });
    }

    function highlightFavoriteTeams() {
        if (document.getElementById("jbl-favorite-games")) {
            return;
        }
        if (document.querySelector("[data-jbl-page='team']")) {
            return;
        }
        var teamIds = favoriteTeamIds(loadFavorites());
        document.querySelectorAll(".jbl-fav-team, .jbl-fav-game").forEach(function (node) {
            node.classList.remove("jbl-fav-team");
            node.classList.remove("jbl-fav-game");
        });
        if (!teamIds.length) {
            return;
        }
        document.querySelectorAll("[data-jbl-team]").forEach(function (node) {
            if (teamIds.indexOf(node.getAttribute("data-jbl-team")) !== -1) {
                node.classList.add("jbl-fav-team");
            }
        });
        document.querySelectorAll(".jbl-game").forEach(function (node) {
            var home = node.getAttribute("data-jbl-home-team");
            var away = node.getAttribute("data-jbl-away-team");
            if (teamIds.indexOf(home) !== -1 || teamIds.indexOf(away) !== -1) {
                node.classList.add("jbl-fav-game");
            }
        });
    }

    function applyTownFilter(mode) {
        var list = document.getElementById("jbl-town-upcoming");
        var empty = document.getElementById("jbl-town-upcoming-empty");
        if (!list) {
            return;
        }
        list.classList.toggle("jbl-town-upcoming-home", mode === "home");
        document.querySelectorAll("[data-jbl-town-filter]").forEach(function (button) {
            button.classList.toggle("jbl-toggle-on", button.getAttribute("data-jbl-town-filter") === mode);
        });
        if (!empty) {
            return;
        }
        var visible = Array.prototype.filter.call(list.querySelectorAll(".jbl-game"), function (node) {
            return mode !== "home" || node.getAttribute("data-jbl-in-town") === "1";
        });
        empty.hidden = visible.length !== 0;
        list.hidden = visible.length === 0;
    }

    function toggleFavorite(button) {
        var entry = {
            type: button.getAttribute("data-jbl-fav-type"),
            id: button.getAttribute("data-jbl-fav-id"),
            name: button.getAttribute("data-jbl-fav-name"),
            href: button.getAttribute("data-jbl-fav-href"),
        };
        var items = loadFavorites();
        if (isFavorite(items, entry.type, entry.id)) {
            items = items.filter(function (item) {
                return favoriteKey(item) !== favoriteKey(entry);
            });
        } else {
            items.push(entry);
        }
        saveFavorites(items);
        renderAll();
    }

    function openTarget(id) {
        if (!id) {
            return;
        }
        var target = document.getElementById(id);
        if (target && target.tagName === "DETAILS") {
            target.open = true;
        }
    }

    function renderAll() {
        renderStars();
        renderHomeFavorites();
        renderFavoriteGames();
        highlightFavoriteTeams();
    }

    document.querySelectorAll(".jbl-star").forEach(function (button) {
        button.addEventListener("click", function () {
            toggleFavorite(button);
        });
    });

    document.querySelectorAll(".jbl-jump a").forEach(function (link) {
        link.addEventListener("click", function () {
            var href = link.getAttribute("href") || "";
            openTarget(href.replace("#", ""));
        });
    });

    document.querySelectorAll("[data-jbl-town-filter]").forEach(function (button) {
        button.addEventListener("click", function () {
            applyTownFilter(button.getAttribute("data-jbl-town-filter"));
        });
    });

    function standingsCellValue(row, index, type) {
        var cell = row.children[index];
        var raw = cell.getAttribute("data-jbl-sort-value") || cell.textContent || "";
        if (type === "number") {
            return parseFloat(raw);
        }
        return raw.toLowerCase();
    }

    function sortStandings(table, index, type, direction) {
        var tbody = table.tBodies[0];
        var rows = Array.prototype.slice.call(tbody.rows);
        rows.sort(function (a, b) {
            var left = standingsCellValue(a, index, type);
            var right = standingsCellValue(b, index, type);
            if (left < right) {
                return direction === "asc" ? -1 : 1;
            }
            if (left > right) {
                return direction === "asc" ? 1 : -1;
            }
            return 0;
        });
        rows.forEach(function (row) {
            tbody.appendChild(row);
        });
    }

    document.querySelectorAll(".jbl-standings").forEach(function (table) {
        table.querySelectorAll(".jbl-sort").forEach(function (button, index) {
            button.addEventListener("click", function () {
                var header = button.parentNode;
                var type = button.getAttribute("data-jbl-sort-type") || "text";
                var current = header.getAttribute("aria-sort");
                var direction;
                if (current === "ascending") {
                    direction = "desc";
                } else if (current === "descending") {
                    direction = "asc";
                } else {
                    direction = button.getAttribute("data-jbl-sort-start") || "asc";
                }
                table.querySelectorAll("th").forEach(function (cell) {
                    cell.setAttribute("aria-sort", "none");
                });
                header.setAttribute("aria-sort", direction === "asc" ? "ascending" : "descending");
                sortStandings(table, index, type, direction);
            });
        });
    });

    document.querySelectorAll(".jbl-copy-refresh").forEach(function (button) {
        button.addEventListener("click", function () {
            var league = button.getAttribute("data-jbl-copy-league") || "";
            var command = "heroku run 'flask jbl pull --league \"" + league + "\"' -a gmich";
            var original = button.textContent;
            function markCopied() {
                button.textContent = "Copied";
                window.setTimeout(function () {
                    button.textContent = original;
                }, 1500);
            }
            if (navigator.clipboard && navigator.clipboard.writeText) {
                navigator.clipboard.writeText(command).then(markCopied);
            } else {
                window.prompt("Copy this command", command);
            }
        });
    });

    if (window.location.hash) {
        openTarget(window.location.hash.replace("#", ""));
    }

    applyTownFilter("home");
    renderAll();
})();
