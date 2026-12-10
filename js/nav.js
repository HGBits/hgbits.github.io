// SPDX-License-Identifier: GPL-3.0-only
// Copyright (C) 2026 hgbits <https://github.com/HGBits>
/*
 * nav.js — Entre Bytes
 * Marca com aria-current="page" o item do menu que corresponde à página atual.
 * Regras que este arquivo segue à risca:
 *   1. Só decora: não carrega nada, não altera links nem conteúdo.
 *   2. Sem rede, sem CDN, sem dependências.
 *   3. Falha em silêncio — o menu já funciona 100% sem isto.
 */
(function () {
  "use strict";
  try {
    function norm(path) {
      return path.replace(/\/index\.html$/, "/").replace(/\.html$/, "") || "/";
    }
    var here = norm(location.pathname);
    var links = document.querySelectorAll(".site-nav > a[href]");
    Array.prototype.forEach.call(links, function (a) {
      var url = new URL(a.getAttribute("href"), location.href);
      if (url.hash) return;
      if (norm(url.pathname) === here) a.setAttribute("aria-current", "page");
    });
  } catch (e) {
    // cosmético — nunca deve quebrar a página por causa disto
  }
})();
