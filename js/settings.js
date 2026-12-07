// SPDX-License-Identifier: GPL-3.0-only
// Copyright (C) 2026 hgbits <https://github.com/HGBits>
/* Preferência local de tamanho da fonte, compartilhada por todas as páginas. */
(function () {
  "use strict";

  var KEY = "hgbits-font-scale";
  var MIN = 80;
  var MAX = 120;
  var DEFAULT = 100;
  var root = document.documentElement;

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
