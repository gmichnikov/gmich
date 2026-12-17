(function () {
  var STORAGE_KEY = "watch-now-weights";
  var POLL_MS = 60000;
  var weightsEl = document.getElementById("wn-weights");
  var listEl = document.getElementById("wn-list");
  var updatedEl = document.getElementById("wn-updated");
  var errorEl = document.getElementById("wn-error");
  var bootstrapEl = document.getElementById("wn-bootstrap");
  if (!weightsEl || !listEl || !bootstrapEl) return;

  var inputs = Array.prototype.slice.call(weightsEl.querySelectorAll(".wn-weight-input"));
  var keys = inputs.map(function (input) { return input.getAttribute("data-league"); });
  var moreButton = document.getElementById("wn-more-leagues");
  var board = JSON.parse(bootstrapEl.textContent);
  var quietOpen = false;
  var showAllLeagues = false;
  var lastFetchAt = Date.now();

  function clampWeight(value) {
    var n = Number(value);
    if (!isFinite(n)) return 1;
    var stepped = Math.round(n * 4) / 4;
    if (stepped < 0) return 0;
    if (stepped > 3) return 3;
    return stepped;
  }

  function formatWeight(n) {
    var q = Math.round(n * 4) / 4;
    if (Math.abs(q - Math.round(q)) < 0.001) return String(Math.round(q));
    return String(q);
  }

  function weightsFromUrl() {
    var params = new URLSearchParams(window.location.search);
    var present = keys.some(function (key) { return params.has(key); });
    if (!present) return null;
    var weights = {};
    keys.forEach(function (key) {
      weights[key] = clampWeight(params.has(key) ? params.get(key) : 1);
    });
    return weights;
  }

  function weightsFromStorage() {
    try {
      var raw = JSON.parse(localStorage.getItem(STORAGE_KEY));
      if (!raw || typeof raw !== "object") return null;
      var weights = {};
      keys.forEach(function (key) {
        weights[key] = clampWeight(raw[key] == null ? 1 : raw[key]);
      });
      return weights;
    } catch (err) {
      return null;
    }
  }

  function currentWeights() {
    var weights = {};
    inputs.forEach(function (input) {
      weights[input.getAttribute("data-league")] = clampWeight(input.value);
    });
    return weights;
  }

  function setLeagueLabel(key, value) {
    var label = weightsEl.querySelector('[data-value-for="' + key + '"]');
    if (label) label.textContent = formatWeight(value);
  }

  function applyWeights(weights) {
    inputs.forEach(function (input) {
      var key = input.getAttribute("data-league");
      var value = clampWeight(weights[key]);
      input.value = String(value);
      setLeagueLabel(key, value);
    });
  }

  function liveLeagues() {
    var live = {};
    (board.games || []).forEach(function (game) { live[game.league] = true; });
    return live;
  }

  function updateVisibility() {
    var weights = currentWeights();
    var live = liveLeagues();
    var anyHidden = false;
    weightsEl.querySelectorAll(".wn-sport").forEach(function (sport) {
      var anyShown = false;
      sport.querySelectorAll(".wn-weight").forEach(function (row) {
        var key = row.getAttribute("data-league");
        var show = showAllLeagues || weights[key] !== 1 || !!live[key];
        row.hidden = !show;
        if (!show) anyHidden = true;
        if (show) anyShown = true;
      });
      sport.hidden = !anyShown;
    });
    if (moreButton) {
      moreButton.hidden = !anyHidden && !showAllLeagues;
      moreButton.textContent = showAllLeagues ? "Fewer leagues" : "More leagues";
    }
  }

  function persistWeights() {
    var weights = currentWeights();
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(weights));
    } catch (err) {
      /* private mode can block storage; the URL still holds the weights */
    }
    var url = new URL(window.location.href);
    var custom = keys.some(function (key) { return weights[key] !== 1; });
    keys.forEach(function (key) {
      if (custom) url.searchParams.set(key, String(weights[key]));
      else url.searchParams.delete(key);
    });
    window.history.replaceState(null, "", url);
  }

  function teamLabel(name, rank) {
    return rank ? "#" + rank + " " + name : name;
  }

  function scoreClass(score) {
    if (score >= 70) return "wn-score wn-score--hot";
    if (score >= 40) return "wn-score wn-score--warm";
    return "wn-score";
  }

  function makeCard(game, displayScore) {
    var heat = displayScore >= 70 ? "hot" : (displayScore >= 40 ? "warm" : "cool");
    var card = game.espnUrl ? document.createElement("a") : document.createElement("div");
    card.className = "wn-card wn-card--" + heat + (game.league ? " wn-card--" + game.league : "");
    if (game.espnUrl) {
      card.href = game.espnUrl;
      card.target = "_blank";
      card.rel = "noopener noreferrer";
    }

    var scoreWrap = document.createElement("div");
    scoreWrap.className = "wn-score-wrap";
    var score = document.createElement("div");
    score.className = scoreClass(displayScore);
    score.textContent = String(displayScore);
    var meter = document.createElement("div");
    meter.className = "wn-meter";
    var fill = document.createElement("span");
    fill.style.width = Math.max(displayScore, 6) + "%";
    meter.appendChild(fill);
    scoreWrap.appendChild(score);
    scoreWrap.appendChild(meter);

    var body = document.createElement("div");
    var league = document.createElement("div");
    league.className = "wn-league" + (game.league ? " wn-league--" + game.league : "");
    league.textContent = game.leagueLabel || game.league;

    function addTeam(name, rank, points) {
      var row = document.createElement("div");
      row.className = "wn-team";
      var team = document.createElement("span");
      team.className = "wn-team-name";
      team.textContent = teamLabel(name, rank);
      var value = document.createElement("span");
      value.className = "wn-team-score";
      value.textContent = String(points);
      row.appendChild(team);
      row.appendChild(value);
      body.appendChild(row);
    }

    var reason = document.createElement("div");
    reason.className = "wn-reason";
    reason.textContent = game.reason || "";

    body.appendChild(league);
    addTeam(game.awayTeam, game.awayRank, game.awayScore);
    addTeam(game.homeTeam, game.homeRank, game.homeScore);
    body.appendChild(reason);
    card.appendChild(scoreWrap);
    card.appendChild(body);
    return card;
  }

  function ranked(weights) {
    var quietBelow = board.quietBelow == null ? 20 : board.quietBelow;
    var rows = (board.games || []).map(function (game) {
      var weight = weights[game.league] == null ? 1 : weights[game.league];
      var raw = (game.excitement || 0) * weight;
      return {
        game: game,
        weight: weight,
        raw: raw,
        display: Math.round(Math.min(100, raw)),
      };
    }).filter(function (row) { return row.weight > 0; });

    rows.sort(function (a, b) {
      if (b.raw !== a.raw) return b.raw - a.raw;
      if (b.game.excitement !== a.game.excitement) return b.game.excitement - a.game.excitement;
      return (a.game.awayTeam || "").localeCompare(b.game.awayTeam || "");
    });

    return {
      featured: rows.filter(function (row) { return row.raw >= quietBelow; }),
      quiet: rows.filter(function (row) { return row.raw < quietBelow; }),
    };
  }

  function render() {
    var split = ranked(currentWeights());
    listEl.textContent = "";

    if (!split.featured.length && !split.quiet.length) {
      var empty = document.createElement("p");
      empty.className = "wn-empty";
      empty.textContent = (board.errors && board.errors.length)
        ? "Scores are unavailable right now."
        : "Nothing is live right now.";
      listEl.appendChild(empty);
    } else {
      var featured = document.createElement("div");
      featured.className = "wn-list";
      split.featured.forEach(function (row) {
        featured.appendChild(makeCard(row.game, row.display));
      });
      listEl.appendChild(featured);

      if (split.quiet.length) {
        var quiet = document.createElement("div");
        quiet.className = "wn-quiet";
        var toggle = document.createElement("button");
        toggle.type = "button";
        toggle.className = "wn-quiet-toggle";
        toggle.textContent = split.quiet.length + (split.quiet.length === 1 ? " quiet game" : " quiet games");
        var quietList = document.createElement("div");
        quietList.className = "wn-quiet-list";
        quietList.hidden = !quietOpen;
        split.quiet.forEach(function (row) {
          quietList.appendChild(makeCard(row.game, row.display));
        });
        toggle.addEventListener("click", function () {
          quietOpen = !quietOpen;
          quietList.hidden = !quietOpen;
        });
        quiet.appendChild(toggle);
        quiet.appendChild(quietList);
        listEl.appendChild(quiet);
      }
    }

    updateVisibility();
    if (updatedEl) updatedEl.textContent = board.updated || "Checking ESPN…";
    if (errorEl) {
      if (board.errors && board.errors.length) {
        errorEl.hidden = false;
        errorEl.textContent = "Couldn't refresh " + board.errors.join(", ") + ". Showing the last snapshot.";
      } else {
        errorEl.hidden = true;
        errorEl.textContent = "";
      }
    }
  }

  function poll() {
    if (document.hidden) return;
    lastFetchAt = Date.now();
    fetch("/watch-now/api/games", { headers: { "Accept": "application/json" } })
      .then(function (response) {
        if (!response.ok) throw new Error("refresh failed");
        return response.json();
      })
      .then(function (next) {
        board = next;
        render();
      })
      .catch(function () {
        if (errorEl) {
          errorEl.hidden = false;
          errorEl.textContent = "Couldn't refresh. Showing the last snapshot.";
        }
      });
  }

  applyWeights(weightsFromUrl() || weightsFromStorage() || currentWeights());
  persistWeights();
  render();

  weightsEl.addEventListener("input", function (event) {
    var input = event.target;
    if (!input.classList.contains("wn-weight-input")) return;
    setLeagueLabel(input.getAttribute("data-league"), clampWeight(input.value));
    persistWeights();
    updateVisibility();
    render();
  });

  weightsEl.addEventListener("click", function (event) {
    var toggle = event.target.closest(".wn-sport-toggle");
    if (!toggle) return;
    var panel = toggle.closest(".wn-sport").querySelector(".wn-sport-leagues");
    var open = toggle.getAttribute("aria-expanded") === "true";
    toggle.setAttribute("aria-expanded", open ? "false" : "true");
    if (panel) panel.hidden = open;
  });

  if (moreButton) {
    moreButton.addEventListener("click", function () {
      showAllLeagues = !showAllLeagues;
      updateVisibility();
    });
  }

  setInterval(poll, POLL_MS);
  document.addEventListener("visibilitychange", function () {
    if (!document.hidden && Date.now() - lastFetchAt >= POLL_MS) poll();
  });
})();
