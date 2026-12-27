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
        renderStars();
        renderHomeFavorites();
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

    if (window.location.hash) {
        openTarget(window.location.hash.replace("#", ""));
    }

    renderStars();
    renderHomeFavorites();
})();
