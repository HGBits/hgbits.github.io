/* SPDX-License-Identifier: GPL-3.0-only */
/* Persistência local das listas de tarefas Markdown. */
(() => {
  "use strict";

  const checkboxes = document.querySelectorAll("[data-task-checkbox]");
  if (!checkboxes.length) return;

  // Cada página mantém seu próprio estado; nada é enviado ao servidor.
  const storageKey = `hgbits:task-list:${window.location.pathname}`;
  let state = {};

  try {
    const saved = window.localStorage.getItem(storageKey);
    if (saved) {
      const parsed = JSON.parse(saved);
      if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
        state = parsed;
      }
    }
  } catch (_) {
    // Navegação privada ou armazenamento bloqueado: os controles continuam
    // funcionando durante a visita, apenas sem persistência.
  }

  checkboxes.forEach((checkbox) => {
    const id = checkbox.dataset.taskId;
    if (Object.prototype.hasOwnProperty.call(state, id)) {
      checkbox.checked = Boolean(state[id]);
    }

    checkbox.addEventListener("change", () => {
      state[id] = checkbox.checked;
      try {
        window.localStorage.setItem(storageKey, JSON.stringify(state));
      } catch (_) {
        // Falha de armazenamento não deve impedir a interação.
      }
    });
  });
})();
