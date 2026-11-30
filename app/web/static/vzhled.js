// Volba platí pro tento prohlížeč. Načte se před styly, aby stránka neproblikla.
(() => {
  const klic = "autoservis-vzhled";
  const stranka = document.documentElement;

  function nactiVolbu() {
    try {
      stranka.dataset.vzhled = localStorage.getItem(klic) === "dark" ? "dark" : "light";
    } catch {
      // I bez přístupu k úložišti funguje přepínač na otevřené stránce.
    }
  }

  nactiVolbu();

  document.addEventListener("DOMContentLoaded", () => {
    const tlacitko = document.getElementById("prepinac-vzhledu");
    function zobrazStav() {
      const tmavy = stranka.dataset.vzhled === "dark";
      tlacitko.setAttribute("aria-pressed", String(tmavy));
      tlacitko.title = tmavy ? "Přepnout na světlý režim" : "Zapnout tmavý režim";
    }

    tlacitko.addEventListener("click", () => {
      const volba = stranka.dataset.vzhled === "dark" ? "light" : "dark";
      stranka.dataset.vzhled = volba;
      zobrazStav();
      try {
        localStorage.setItem(klic, volba);
      } catch {
        // Bez úložiště volba platí jen do opuštění stránky.
      }
    });

    window.addEventListener("pageshow", () => {
      nactiVolbu();
      zobrazStav();
    });
    window.addEventListener("storage", (event) => {
      if (event.key === klic || event.key === null) {
        nactiVolbu();
        zobrazStav();
      }
    });

    zobrazStav();
    tlacitko.hidden = false;
  });
})();
