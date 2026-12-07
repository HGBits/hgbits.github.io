// SPDX-License-Identifier: GPL-3.0-only
// Copyright (C) 2026 hgbits <https://github.com/HGBits>
/* Preferência local de tamanho da fonte, compartilhada por todas as páginas. */
(function () {
  "use strict";

  var LAYOUT_KEY = "hgbits-post-layout";
  var DEFAULT_LAYOUT = "blocks";
  var layout = DEFAULT_LAYOUT;
  var root = document.documentElement;

  function applyLayout(value) {
    layout = ["list", "blocks", "cards"].indexOf(value) !== -1 ? value : DEFAULT_LAYOUT;
    root.setAttribute("data-post-layout", layout);
    return layout;
  }

  try {
    var storedLayout = localStorage.getItem(LAYOUT_KEY);
    if (["list", "blocks", "cards"].indexOf(storedLayout) !== -1) {
      layout = storedLayout;
    }
  } catch (e) {
    // Armazenamento indisponível: usa blocos nesta visita.
  }
  applyLayout(layout);

  var layoutInputs = document.querySelectorAll('input[name="post-layout"]');
  layoutInputs.forEach(function (input) {
    input.checked = input.value === layout;
    input.addEventListener("change", function () {
      if (!input.checked) return;
      applyLayout(input.value);
      try {
        localStorage.setItem(LAYOUT_KEY, layout);
      } catch (e) {
        // O modo continua aplicado durante esta visita.
      }
    });
  });

  var SIDEBAR_KEY = "hgbits-sidebar-layout";
  var DEFAULT_SIDEBAR = "side";
  var sidebarLayout = DEFAULT_SIDEBAR;

  function applySidebarLayout(value) {
    sidebarLayout = value === "mosaic" ? "mosaic" : DEFAULT_SIDEBAR;
    root.setAttribute("data-sidebar-layout", sidebarLayout);
    return sidebarLayout;
  }

  try {
    var storedSidebarLayout = localStorage.getItem(SIDEBAR_KEY);
    if (storedSidebarLayout === "side" || storedSidebarLayout === "mosaic") {
      sidebarLayout = storedSidebarLayout;
    }
  } catch (e) {
    // Armazenamento indisponível: usa a disposição lateral nesta visita.
  }
  applySidebarLayout(sidebarLayout);

  var sidebarTrack = document.getElementById("sidebar-track");
  var sidebarMore = document.querySelector(".sidebar-more");
  if (sidebarTrack && sidebarMore) {
    function updateSidebarMore() {
      var hasMore = sidebarTrack.scrollWidth > sidebarTrack.clientWidth + 2;
      var atEnd = sidebarTrack.scrollLeft + sidebarTrack.clientWidth >= sidebarTrack.scrollWidth - 2;
      sidebarMore.hidden = !hasMore;
      sidebarMore.textContent = atEnd ? "Voltar ao início" : "Ver mais →";
      sidebarMore.setAttribute("aria-label", atEnd ? "Voltar ao início da sidebar" : "Ver mais cartões da sidebar");
    }

    sidebarMore.addEventListener("click", function () {
      var atEnd = sidebarTrack.scrollLeft + sidebarTrack.clientWidth >= sidebarTrack.scrollWidth - 2;
      sidebarTrack.scrollTo({
        left: atEnd ? 0 : Math.min(sidebarTrack.scrollLeft + sidebarTrack.clientWidth * 0.85, sidebarTrack.scrollWidth),
        behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth"
      });
    });
    sidebarTrack.addEventListener("scroll", updateSidebarMore, { passive: true });
    window.addEventListener("resize", updateSidebarMore);
    updateSidebarMore();
  }

  var sidebarInputs = document.querySelectorAll('input[name="sidebar-layout"]');
  sidebarInputs.forEach(function (input) {
    input.checked = input.value === sidebarLayout;
    input.addEventListener("change", function () {
      if (!input.checked) return;
      applySidebarLayout(input.value);
      try {
        localStorage.setItem(SIDEBAR_KEY, sidebarLayout);
      } catch (e) {
        // O modo continua aplicado durante esta visita.
      }
    });
  });

  var KEY = "hgbits-font-scale";
  var MIN = 80;
  var MAX = 120;
  var DEFAULT = 100;
  function clamp(value) {
    var number = Number(value);
    if (!Number.isFinite(number)) return DEFAULT;
    return Math.max(MIN, Math.min(MAX, Math.round(number / 5) * 5));
  }

  function apply(value) {
    var scale = clamp(value);
    root.style.setProperty("--font-scale", String(scale / 100));
    return scale;
  }

  var saved = DEFAULT;
  try {
    var stored = localStorage.getItem(KEY);
    if (stored !== null) saved = clamp(stored);
  } catch (e) {
    // Armazenamento indisponível: mantém o padrão nesta visita.
  }
  apply(saved);

  var slider = document.getElementById("font-size-range");
  var output = document.getElementById("font-size-value");
  var reset = document.getElementById("font-size-reset");

  if (!slider || !output) return;

  function update(value, persist) {
    var scale = apply(value);
    slider.value = String(scale);
    output.textContent = scale + "%";
    if (persist) {
      try {
        localStorage.setItem(KEY, String(scale));
      } catch (e) {
        var status = document.getElementById("font-size-status");
        if (status) status.textContent = "O navegador bloqueou o armazenamento. O ajuste vale apenas nesta página.";
      }
    }
  }

  update(saved, false);
  slider.addEventListener("input", function () {
    update(slider.value, true);
  });
  if (reset) {
    reset.addEventListener("click", function () {
      update(DEFAULT, true);
    });
  }
})();
