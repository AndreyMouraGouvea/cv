(function () {
  "use strict";

  // Ano dinâmico no rodapé
  document.querySelectorAll("[data-current-year]").forEach(function (el) {
    el.textContent = String(new Date().getFullYear());
  });

  // Menu mobile acessível
  var toggle = document.querySelector("[data-nav-toggle]");
  var nav = document.querySelector("[data-nav]");
  if (toggle && nav) {
    var setMenu = function (open) {
      toggle.setAttribute("aria-expanded", open ? "true" : "false");
      toggle.setAttribute(
        "aria-label",
        open ? "Fechar menu de navegação" : "Abrir menu de navegação"
      );
      nav.classList.toggle("is-open", open);
    };

    toggle.addEventListener("click", function () {
      var isOpen = toggle.getAttribute("aria-expanded") === "true";
      setMenu(!isOpen);
    });

    nav.querySelectorAll("a").forEach(function (link) {
      link.addEventListener("click", function () {
        if (window.matchMedia("(max-width: 820px)").matches) {
          setMenu(false);
        }
      });
    });

    document.addEventListener("keydown", function (event) {
      if (
        event.key === "Escape" &&
        toggle.getAttribute("aria-expanded") === "true"
      ) {
        setMenu(false);
        toggle.focus();
      }
    });

    document.addEventListener("click", function (event) {
      if (
        toggle.getAttribute("aria-expanded") === "true" &&
        !nav.contains(event.target) &&
        !toggle.contains(event.target)
      ) {
        setMenu(false);
      }
    });

    window.addEventListener("resize", function () {
      if (
        window.innerWidth > 820 &&
        toggle.getAttribute("aria-expanded") === "true"
      ) {
        setMenu(false);
      }
    });
  }

  // Estado do header ao rolar
  var header = document.querySelector("[data-header]");
  if (header) {
    var onScroll = function () {
      header.classList.toggle("is-scrolled", window.scrollY > 8);
    };
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
  }

  // Reveal on scroll (respeita prefers-reduced-motion)
  var revealItems = Array.prototype.slice.call(
    document.querySelectorAll("[data-reveal]")
  );
  var reduceMotion = window.matchMedia(
    "(prefers-reduced-motion: reduce)"
  ).matches;
  if (revealItems.length) {
    if (reduceMotion || !("IntersectionObserver" in window)) {
      revealItems.forEach(function (el) {
        el.classList.add("is-visible");
      });
    } else {
      var observer = new IntersectionObserver(
        function (entries) {
          entries.forEach(function (entry) {
            if (entry.isIntersecting) {
              entry.target.classList.add("is-visible");
              observer.unobserve(entry.target);
            }
          });
        },
        { rootMargin: "0px 0px -6% 0px", threshold: 0.05 }
      );
      revealItems.forEach(function (el) {
        observer.observe(el);
      });
    }
  }

  // Busca e filtros da página de projetos (progressivo: sem JS a lista toda aparece)
  var list = document.querySelector("[data-projects-list]");
  if (list) {
    var cards = Array.prototype.slice.call(
      list.querySelectorAll("[data-project]")
    );
    var searchInput = document.querySelector("[data-filter-search]");
    var languageSelect = document.querySelector("[data-filter-language]");
    var tagSelect = document.querySelector("[data-filter-tag]");
    var status = document.querySelector("[data-filter-status]");
    var empty = document.querySelector("[data-empty]");
    var clearButtons = Array.prototype.slice.call(
      document.querySelectorAll("[data-filter-clear]")
    );
    var form = document.querySelector("[data-filter-form]");
    var total = cards.length;

    var normalize = function (text) {
      var value = String(text || "").toLowerCase();
      if (typeof value.normalize === "function") {
        value = value.normalize("NFD").replace(/[\u0300-\u036f]/g, "");
      }
      return value;
    };

    cards.forEach(function (card) {
      card.dataset.searchNormalized = normalize(card.dataset.search || "");
    });

    var applyFilters = function () {
      var query = normalize(searchInput ? searchInput.value.trim() : "");
      var language = languageSelect ? languageSelect.value : "";
      var tag = tagSelect ? tagSelect.value : "";
      var visible = 0;

      cards.forEach(function (card) {
        var matches = true;
        if (query && card.dataset.searchNormalized.indexOf(query) === -1) {
          matches = false;
        }
        if (matches && language && card.dataset.language !== language) {
          matches = false;
        }
        if (matches && tag) {
          var tags = (card.dataset.tags || "").split(/\s+/).filter(Boolean);
          if (tags.indexOf(tag) === -1) {
            matches = false;
          }
        }
        card.hidden = !matches;
        if (matches) {
          visible += 1;
        }
      });

      if (status) {
        status.textContent =
          "Mostrando " + visible + " de " + total + " projetos";
      }
      if (empty) {
        empty.hidden = visible !== 0;
      }
    };

    if (searchInput) {
      searchInput.addEventListener("input", applyFilters);
    }
    if (languageSelect) {
      languageSelect.addEventListener("change", applyFilters);
    }
    if (tagSelect) {
      tagSelect.addEventListener("change", applyFilters);
    }
    if (form) {
      form.addEventListener("submit", function (event) {
        event.preventDefault();
        applyFilters();
      });
    }
    clearButtons.forEach(function (button) {
      button.addEventListener("click", function () {
        if (searchInput) searchInput.value = "";
        if (languageSelect) languageSelect.value = "";
        if (tagSelect) tagSelect.value = "";
        applyFilters();
      });
    });

    applyFilters();
  }
})();
