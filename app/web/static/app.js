// Ovládání aplikace: okna, potvrzení, klávesnice, kopírování, hlášky (přesunuto z base.html, #233).
// ---- Potvrzení a upozornění v okně aplikace (místo systémového confirm / alert).
// potvrd(text, {ano: "Smazat"}) → Promise<boolean>; s ne: null jen tlačítko OK (upozornění).
// ---- Datum jako text 20.11.2026 (#94, bez kalendáře prohlížeče). Zkrácené zápisy: 20.11. = letošní rok,
// 20.11.26, 20112026, 201126; ISO 2026-11-20 (registr vozidel). Server přijímá stejné tvary.
function ctiDatum(text) {
  let t = String(text || "").trim().replace(/\s+/g, "");
  let m = t.match(/^(\d{4})-(\d{2})-(\d{2})$/);
  if (m) t = `${m[3]}.${m[2]}.${m[1]}`;
  else if (/^\d{8}$/.test(t) || /^\d{6}$/.test(t)) t = `${t.slice(0, 2)}.${t.slice(2, 4)}.${t.slice(4)}`;
  m = t.match(/^(\d{1,2})\.(\d{1,2})\.(\d{2}|\d{4})?$/);
  if (!m) return null;
  const rok = m[3] === undefined ? new Date().getFullYear() : m[3].length === 2 ? 2000 + +m[3] : +m[3];
  const d = new Date(rok, +m[2] - 1, +m[1], 12);
  return d.getDate() === +m[1] && d.getMonth() === +m[2] - 1 ? d : null;
}
const dvemi = (n) => String(n).padStart(2, "0");
const pisDatum = (d) => `${dvemi(d.getDate())}.${dvemi(d.getMonth() + 1)}.${d.getFullYear()}`;
function upravDatum(pole) {
  const text = pole.value.trim();
  if (!text) { pole.setCustomValidity(""); return; }
  const sCasem = pole.classList.contains("vstup-datum-cas");
  const m = text.match(/^(\S+?)(?:[\sT]+(\d{1,2})[:.](\d{2}))?$/);
  const d = m && ctiDatum(m[1]);
  if (!d) { pole.setCustomValidity("Zadejte datum jako 20.11.2026" + (sCasem ? " 14:30" : "")); return; }
  pole.setCustomValidity("");
  pole.value = pisDatum(d) + (sCasem ? " " + (m[2] ? `${dvemi(m[2])}:${m[3]}` : "00:00") : "");
}
document.addEventListener("change", (e) => { if (e.target.matches?.("input.vstup-datum")) upravDatum(e.target); }, true);

// hx-confirm (HTMX) přes okno aplikace místo systémového confirm (#126)
document.addEventListener("htmx:confirm", (e) => {
  if (!e.detail.question) return;
  e.preventDefault();
  potvrd(e.detail.question, {ano: "Spustit"}).then((ano) => { if (ano) e.detail.issueRequest(true); });
});
function potvrd(text, {ano = "Ano", ne = "Zrušit", nebezpecne = false} = {}) {
  const d = document.getElementById("okno-potvrzeni");
  d.querySelector(".potvrzeni-text").textContent = text;
  const bAno = d.querySelector(".potvrzeni-ano"), bNe = d.querySelector(".potvrzeni-ne");
  bAno.textContent = ano; bAno.classList.toggle("nebezpecne", nebezpecne);
  bNe.hidden = ne === null; bNe.textContent = ne || "";
  return new Promise((hotovo) => {
    const konec = (vysledek) => { d.close(); bAno.onclick = bNe.onclick = d.oncancel = null; hotovo(vysledek); };
    bAno.onclick = () => konec(true);
    bNe.onclick = () => konec(false);
    d.oncancel = (e) => { e.preventDefault(); konec(false); };  // Esc = Ne
    d.showModal();
    (ne === null ? bAno : bNe).focus();
  });
}
const upozorni = (text) => potvrd(text, {ano: "OK", ne: null});
// Formulář s data-potvrdit="text" se odešle až po potvrzení (data-potvrdit-ano = text tlačítka).
// Skryté pole name="zpet" s data-aktualni dostane adresu stránky, odkud se akce spustila (zachová filtr seznamu).
// Kontrola SPZ před uložením (#33): česká SPZ = A–Z a číslice, 5–8 znaků (mezery a pomlčky se vynechají).
// Jiný tvar (zahraniční, s diakritikou…) se uloží až po potvrzení. Zachytává se před HTMX (fáze capture).
document.addEventListener("submit", async (e) => {
  const f = e.target, pole = f.querySelector?.("input[data-kontrola-spz]");
  if (!pole || f.dataset.spzPotvrzena === pole.value) return;
  const spz = pole.value.replace(/[\s-]/g, "").toUpperCase();
  if (!spz || /^[A-Z0-9]{5,8}$/.test(spz)) return;
  e.preventDefault(); e.stopImmediatePropagation();
  if (await potvrd(`SPZ „${pole.value.trim()}“ nemá obvyklý tvar české SPZ (písmena A–Z a číslice, 5–8 znaků). ` +
                   "Je to zahraniční nebo neobvyklá SPZ a chcete ji uložit takto?",
                   {ano: "Uložit takto", ne: "Opravit"})) {
    f.dataset.spzPotvrzena = pole.value; f.requestSubmit();
  } else pole.focus();
}, true);
document.addEventListener("submit", async (e) => {
  const f = e.target;
  f.querySelectorAll("input[name=zpet][data-aktualni]").forEach((p) => { p.value = location.pathname + location.search; });
  if (!f.dataset.potvrdit) return;
  e.preventDefault();
  if (await potvrd(f.dataset.potvrdit, {ano: f.dataset.potvrditAno || "Ano", nebezpecne: true})) f.submit();
});

// ---- Krátká hláška po uložení („Uloženo“) – server ji předá cookie `zprava` (viz routes._se_zpravou).
// Text začínající „!“ = chyba (červeně a déle).
function ukazZpravu(text) {
  const z = document.getElementById("zprava");
  const chyba = text.startsWith("!");
  z.querySelector(".zprava-text").textContent = chyba ? text.slice(1) : text;
  z.hidden = false; z.classList.remove("mizi");
  z.classList.toggle("zprava-chyba", chyba);
  z.setAttribute("role", chyba ? "alert" : "status");
  clearTimeout(z._casovac);
  z._casovac = setTimeout(() => { z.classList.add("mizi"); setTimeout(() => { z.hidden = true; }, 400); },
                          chyba ? 8000 : 3000);
}

function otevriUdajePole(pole) {
  for (let oddil = pole.closest?.("details"); oddil; oddil = oddil.parentElement.closest("details")) oddil.open = true;
}
document.addEventListener("invalid", (e) => otevriUdajePole(e.target), true);

// ---- Chyba ve formuláři: kurzor do pole, kterého se týká (server ho pošle v data-pole), a zvýraznit ho.
function oznacChybnePole(koren) {
  const hlaska = (koren || document).querySelector(".chyba[data-pole]");
  if (!hlaska) return;
  const jmeno = hlaska.dataset.pole;
  const rozsah = hlaska.closest("#okno-formular-obsah") || document;
  const pole = rozsah.querySelector(`[name="${jmeno}"]`) ||
               rozsah.querySelector(`[name$="_${jmeno}"]`);  // pole s předponou (v_rok_vyroby, k_nazev…)
  if (!pole) return;
  otevriUdajePole(pole);
  pole.setAttribute("aria-invalid", "true");
  pole.addEventListener("input", () => pole.removeAttribute("aria-invalid"), {once: true});
  pole.focus();
  if (pole.select) pole.select();
}
document.addEventListener("DOMContentLoaded", () => oznacChybnePole());
// až po ostatních obsluhách (ty vracejí kurzor do pole, kde uživatel byl)
document.addEventListener("htmx:afterSettle", (e) => setTimeout(() => oznacChybnePole(e.detail.target)));

// ---- Klávesy: Ctrl+Enter = uložit formulář (stránka i okno), Delete = odebrat vybraný řádek mřížky.
document.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
    if (document.querySelector("dialog[open]:not(#okno-formular)")) return;
    const okno = document.getElementById("okno-formular");
    const form = e.target.closest?.("form.prijem") ||
                 (okno.open ? okno.querySelector("form.prijem") : document.querySelector(".obsah form.prijem, .obsah form.formular"));
    if (form) { e.preventDefault(); form.requestSubmit(); }
    return;
  }
  if (e.key === "Delete" && vybranyRadek && !e.target.closest("input, textarea, select, [contenteditable]")
      && !document.querySelector("dialog[open]")) {
    const tlacitko = document.querySelector(".akce [data-radek=odebrat]:not(:disabled)");
    if (tlacitko) { e.preventDefault(); tlacitko.click(); }
    else if (vybranyRadek.dataset.odebrat) {  // položky zakázky: tlačítka jsou přímo v řádku, Delete se zeptá
      e.preventDefault();
      const cil = vybranyRadek.dataset.odebrat;
      potvrd(vybranyRadek.dataset.odebratText || "Odebrat vybraný řádek?", {ano: "Odebrat", nebezpecne: true})
        .then((ano) => { if (ano) odesliPost(cil); });
    }
  }
});
document.addEventListener("DOMContentLoaded", () => {
  const c = document.cookie.split("; ").find((x) => x.startsWith("zprava="));
  if (!c) return;
  document.cookie = "zprava=; Max-Age=0; path=/";
  ukazZpravu(decodeURIComponent(c.slice(7)).replace(/^"|"$/g, ""));
});

// Chyba HTMX požadavku (např. neaktuální server) nesmí tiše zmizet.
document.addEventListener("htmx:responseError", (e) => {
  upozorni("Akci se nepodařilo provést (chyba " + e.detail.xhr.status + "). " +
           "Zkuste obnovit stránku (F5). Pokud chyba trvá, dejte vědět správci aplikace.");
});
document.addEventListener("htmx:sendError", () => upozorni("Aplikace neodpovídá – je spuštěná?"));

// Datová mřížka: klik vybere řádek, v seznamech (table.klik-otevre) ho rovnou otevře (#39, #89)
// (řádek s atributem data-otevrit, nebo první odkaz v řádku).
// Tlačítka v pravém sloupci s data-radek="otevrit|upravit" pracují s vybraným řádkem.
// data-radek="X": adresa z atributu data-X vybraného řádku (upravit, odebrat, zakazka…);
// "otevrit" bez data-otevrit = první odkaz v řádku.
// data-radek="odebrat": POST na data-odebrat vybraného řádku po potvrzení (text v data-odebrat-text).
const cilRadku = (tr, akce) => akce !== "otevrit" ? tr.dataset[akce]
  : tr.dataset.otevrit || tr.querySelector("a[href]:not([href='#'])")?.getAttribute("href");
function odesliPost(url) {
  const f = document.createElement("form");
  f.method = "post"; f.action = url;
  document.body.appendChild(f); f.submit();
}
let vybranyRadek = null;
const obnovTlacitkaRadku = () => {
  document.querySelectorAll(".akce [data-radek]").forEach((b) => {
    b.disabled = !(vybranyRadek && cilRadku(vybranyRadek, b.dataset.radek));
  });
  obnovAkciPrijmu();
};
// Příjem vozidel – tlačítko vlevo podle vybraného řádku (Nová zakázka / Otevřít zakázku /
// Založit vozidlo), nad ním SPZ řádku. Řádek bez akce (konflikt SPZ / VIN) tlačítko skryje a ukáže poznámku.
function obnovAkciPrijmu() {
  const odkaz = document.querySelector(".akce [data-akce-prijmu]");
  const tr = vybranyRadek && document.contains(vybranyRadek) && "prijem" in vybranyRadek.dataset ? vybranyRadek : null;
  if (!odkaz || !tr) return;
  const spz = document.querySelector(".akce [data-spz-vybraneho]");
  if (spz) spz.textContent = tr.dataset.spz || "–";
  const url = tr.dataset.akce;
  odkaz.hidden = !url;
  const bez = document.querySelector(".akce [data-bez-akce]");
  if (bez) bez.hidden = !!url;
  if (!url) return;
  odkaz.href = url;
  odkaz.textContent = tr.dataset.akceText;
  odkaz.toggleAttribute("data-formular", tr.dataset.akceOkno === "1");
}
document.addEventListener("DOMContentLoaded", obnovTlacitkaRadku);
// seznam vyměněný přes HTMX (hledání, řazení): vybraný řádek už neplatí
document.addEventListener("htmx:afterSettle", (e) => {
  if (vybranyRadek && !document.contains(vybranyRadek)) { vybranyRadek = null; obnovTlacitkaRadku(); }
});
// změna řazení kliknutím na hlavičku se propíše do formuláře filtru (hledání pak řazení zachová)
document.addEventListener("htmx:pushedIntoHistory", () => {
  const razeni = new URLSearchParams(location.search).get("razeni") || "";
  document.querySelectorAll(".filtr input[name=razeni]").forEach((p) => { p.value = razeni; p.disabled = !razeni; });
});
document.addEventListener("click", (e) => {
  const tlacitko = e.target.closest(".akce [data-radek]");
  if (tlacitko && vybranyRadek) {
    const cil = cilRadku(vybranyRadek, tlacitko.dataset.radek);
    if (cil && tlacitko.dataset.radek === "odebrat") {
      potvrd(vybranyRadek.dataset.odebratText || "Odebrat vybraný řádek?", {ano: "Odebrat", nebezpecne: true})
        .then((ano) => { if (ano) odesliPost(cil); });
    }
    else if (cil && tlacitko.hasAttribute("data-okno")) otevriOkno(cil);
    else if (cil) window.location.href = cil;
    return;
  }
  const tr = e.target.closest(".obsah tbody tr");
  if (!tr) return;
  tr.parentElement.querySelectorAll("tr.vybrany").forEach((r) => r.classList.remove("vybrany"));
  tr.classList.add("vybrany");
  vybranyRadek = tr;
  obnovTlacitkaRadku();
  // seznamy (#39): jeden klik na řádek otevře (odkazy a tlačítka v řádku fungují samy, Ctrl+klik = nová karta)
  if (tr.closest("table.klik-otevre") && !e.target.closest("a, button, input, select, textarea, label")) {
    const cil = cilRadku(tr, "otevrit");
    if (!cil) return;
    if (e.ctrlKey || e.metaKey) window.open(cil, "_blank");
    else window.location.href = tr.hasAttribute("data-formular") ? sNavratem(cil) : cil;
  }
});
document.addEventListener("dblclick", (e) => {
  const tr = e.target.closest(".obsah tbody tr");
  if (!tr || e.target.closest("a, button, input, select, textarea, label")) return;
  if (tr.hasAttribute("data-pridat")) { pridejRadek(tr); return; }  // okno Přidat z ceníku
  if (tr.hasAttribute("data-historie")) { prepniOznaceni(tr); return; }  // okno Z historie (#188)
  const cil = cilRadku(tr, "otevrit");
  // řádek s data-formular (materiál, práce) otevře stránku úpravy s návratem do seznamu (#268)
  if (cil) window.location.href = tr.hasAttribute("data-formular") ? sNavratem(cil) : cil;
});

// ---- Návrh 11, etapa 6 (#268): formuláře jsou stránky místo oken.
// Odkaz nebo řádek s data-formular otevře stránku formuláře a přidá `zpet` = aktuální stránka
// (seznam i s hledáním a řazením). Zrušit / Esc a u úprav i Uložit se pak vrátí sem.
function sNavratem(url) {
  const adresa = new URL(url, window.location.href);
  if (adresa.origin !== window.location.origin || adresa.searchParams.has("zpet")) return url;
  adresa.searchParams.set("zpet", window.location.pathname + window.location.search);
  return adresa.pathname + adresa.search + adresa.hash;
}
document.addEventListener("click", (e) => {
  const odkaz = e.target.closest("a[data-formular]");
  if (!odkaz || e.defaultPrevented || e.ctrlKey || e.shiftKey || e.metaKey || e.button) return;
  e.preventDefault();
  window.location.href = sNavratem(odkaz.getAttribute("href"));
});

// ---- Formulář jako okno (nová zakázka, úprava zakázky) – jako okna ve starém systému.
// Odkaz / tlačítko s atributem data-okno otevře formulář v dialogu nad aktuální stránkou.
// Server s parametrem okno=1 vrátí jen obsah okna; po uložení stránku přesměruje nebo obnoví.
const oknoFormulare = () => document.getElementById("okno-formular");
let oknoZmeneno = false;
let obnovitPoZavreni = false;  // zůstane platné, i když se v okně otevře jiné okno
function otevriOkno(url) {
  if (document.querySelector("#okno-formular-obsah [data-obnovit-po-zavreni]")) obnovitPoZavreni = true;
  const adresa = new URL(url, window.location.href);
  adresa.searchParams.set("okno", "1");
  htmx.ajax("GET", adresa.pathname + adresa.search, {target: "#okno-formular-obsah", swap: "innerHTML"})
    .then(() => {
      const okno = oknoFormulare();
      oknoZmeneno = false;
      if (!okno.open) okno.showModal();
      okno.querySelector("[autofocus]")?.focus();
    });
}
// data-s-hledanim="kod" (okno Přidat z ceníku, #68/#69): do adresy přidá text z hledání okna jako parametr
function adresaSpoustece(a) {
  const url = a.getAttribute("href");
  const text = a.closest("#okno-formular .okno-cenik")?.querySelector("input[type=search]")?.value.trim();
  if (!a.dataset.sHledanim || !text) return url;
  const adresa = new URL(url, window.location.href);
  adresa.searchParams.set(a.dataset.sHledanim, text);
  return adresa.pathname + adresa.search;
}
// na stránce, která už formulář zobrazuje celý, se okno neotvírá (duplicitní pole)
const formularNaStrance = () =>
  [...document.querySelectorAll("form.prijem")].some((f) => !f.closest("#okno-formular"));
async function zavriOkno() {
  if (oknoZmeneno && !(await potvrd("Zavřít okno bez uložení změn?",
                                    {ano: "Zavřít bez uložení", ne: "Pokračovat v úpravách", nebezpecne: true}))) return;
  const obsah = document.getElementById("okno-formular-obsah");
  // okno, které už něco uložilo (např. přidání z ceníku), po zavření obnoví stránku pod sebou
  const obnovit = obnovitPoZavreni || obsah.querySelector("[data-obnovit-po-zavreni]");
  obnovitPoZavreni = false;
  oknoFormulare().close();
  obsah.innerHTML = "";  // uvolní id polí formuláře
  if (obnovit) window.location.reload();
}
document.addEventListener("click", async (e) => {
  const spoustec = e.target.closest("a[data-okno]");
  if (spoustec && !formularNaStrance() && !e.ctrlKey && !e.shiftKey && !e.metaKey) {
    e.preventDefault();
    otevriOkno(adresaSpoustece(spoustec));
  }
  if (e.target.closest("[data-zavrit-okno]")) zavriOkno();
});
// hledání a okna s data-bez-potvrzeni (výběr z ceníku) nejsou „neuložené změny“
document.addEventListener("input", (e) => {
  if (e.target.closest("#okno-formular") && e.target.type !== "search" && !e.target.closest("[data-bez-potvrzeni]"))
    oknoZmeneno = true;
});
document.addEventListener("DOMContentLoaded", () => {
  // Esc: stejné jako Zrušit (zeptá se, pokud jsou neuložené změny)
  oknoFormulare().addEventListener("cancel", (e) => { e.preventDefault(); zavriOkno(); });
});

// ---- Dvojice cen bez DPH / s DPH (ceník): psát jde do kteréhokoli pole, druhé se přepočítá podle sazby DPH.
// Skryté pole data-cena="zdroj" říká serveru, které pole uživatel psal naposledy („s“ = s DPH).
const cisloZPole = (t) => { const c = parseFloat(String(t).replace(/\s/g, "").replace(",", ".")); return isNaN(c) ? null : c; };
const naPole = (c) => (Math.round(c * 100) / 100).toFixed(2).replace(".", ",").replace(/,00$/, "");
function prepocitejDvojici(dvojice, zdroj) {
  const sazbaPole = dvojice.closest("form")?.querySelector("[data-sazba-dph]");
  const sazba = cisloZPole(sazbaPole ? sazbaPole.value : "0") || 0;
  const bez = dvojice.querySelector('[data-cena="bez"]'), s = dvojice.querySelector('[data-cena="s"]');
  const pole = dvojice.querySelector('[data-cena="zdroj"]');
  if (!bez || !s) return;
  zdroj = zdroj || (pole.value === "s" ? "s" : "bez");
  pole.value = zdroj === "s" ? "s" : "";
  const z = zdroj === "s" ? s : bez, cil = zdroj === "s" ? bez : s;
  const c = cisloZPole(z.value);
  cil.value = c === null ? "" : naPole(zdroj === "s" ? c / (1 + sazba / 100) : c * (1 + sazba / 100));
}
document.addEventListener("input", (e) => {
  const druh = e.target.dataset?.cena;
  if (druh === "bez" || druh === "s") prepocitejDvojici(e.target.closest(".dvojice-cen"), druh);
  if (e.target.matches?.("[data-sazba-dph]"))
    e.target.closest("form").querySelectorAll(".dvojice-cen").forEach((d) => prepocitejDvojici(d));
  if (e.target.closest?.("form")) hlidejProdejPodNakupem(e.target.closest("form"));
});
// Prodejní cena pod nákupní (#33): jen upozornění pod cenami, uložit jde dál (porovnává ceny bez DPH).
function hlidejProdejPodNakupem(form) {
  const hlaska = form.querySelector("[data-pod-nakupem]");
  if (!hlaska) return;
  const prodej = cisloZPole(form.querySelector("[name=cena]")?.value ?? "");
  const nakup = cisloZPole(form.querySelector("[name=nakupni_cena]")?.value ?? "");
  hlaska.hidden = !(prodej !== null && nakup !== null && prodej < nakup);
}
document.addEventListener("DOMContentLoaded", () => document.querySelectorAll("form").forEach(hlidejProdejPodNakupem));
document.addEventListener("htmx:afterSettle", (e) => e.detail.target.querySelectorAll?.("form").forEach(hlidejProdejPodNakupem));

// ---- Formuláře s třídou enter-dalsi: Enter v poli přejde na další pole (formulář neodešle), jako ve starém systému.
document.addEventListener("keydown", (e) => {
  const pole = e.target, form = pole.closest && pole.closest("form.enter-dalsi");
  if (!form || e.key !== "Enter" || pole.tagName === "TEXTAREA" || pole.type === "submit" || pole.tagName === "BUTTON" || pole.tagName === "SUMMARY") return;
  e.preventDefault();
  const prvky = [...form.querySelectorAll("input:not([type=hidden]):not([readonly]), select, textarea")]
    .filter((p) => !p.disabled && p.offsetParent !== null && p.type !== "checkbox" && p.type !== "radio");
  const dalsi = prvky[prvky.indexOf(pole) + 1];
  if (dalsi) dalsi.focus();
});
// Po doplnění panelu (HTMX) vrátit kurzor do pole, kde uživatel právě byl.
let fokus = null;
document.addEventListener("htmx:beforeSwap", () => {
  const a = document.activeElement;
  fokus = a && a.name && a.closest("form.enter-dalsi") ? {form: a.closest("form").id, name: a.name} : null;
});
document.addEventListener("htmx:afterSettle", () => {
  const pole = fokus && document.querySelector(`#${fokus.form} [name="${fokus.name}"]`);
  if (pole && document.activeElement !== pole && !document.getElementById("okno-databaze").open) pole.focus();
  fokus = null;
});

// ---- Tlačítko Načti u VIN: údaje vozidla z Registru silničních vozidel (GET /vozidla/registr).
// Vyplní pole formuláře s předponou `predpona` (v_ na příjmu); pole z `jen_prazdne` jen když jsou prázdná.
async function nactiZRegistru(tlacitko, predpona) {
  const form = tlacitko.closest("form");
  const pole = (jmeno) => form.querySelector(`[name="${predpona}${jmeno}"]`);
  const vin = pole("vin").value.replace(/\s/g, "");
  if (!vin) { upozorni("Nejdřív zadejte VIN vozidla."); pole("vin").focus(); return; }
  tlacitko.disabled = true; tlacitko.setAttribute("aria-busy", "true");
  try {
    const odpoved = await fetch("/vozidla/registr?vin=" + encodeURIComponent(vin));
    if (!odpoved.ok) throw new Error(odpoved.status);
    const v = await odpoved.json();
    if (v.chyba) { upozorni(v.chyba); return; }
    let zmeneno = 0;
    for (let [jmeno, hodnota] of Object.entries(v.pole)) {
      const p = pole(jmeno);
      if (p && p.classList.contains("vstup-datum") && ctiDatum(hodnota)) hodnota = pisDatum(ctiDatum(hodnota));
      if (!p || p.value === hodnota || (v.jen_prazdne.includes(jmeno) && p.value.trim())) continue;
      p.value = hodnota; zmeneno++;
      p.classList.add("doplneno-z-registru");
      p.dispatchEvent(new Event("input", {bubbles: true}));  // okno pozná neuložené změny
    }
    ukazZpravu(`Registr vozidel: ${zmeneno ? "doplněno polí: " + zmeneno : "údaje se shodují"}` +
               (v.souhrn ? ` (${v.souhrn})` : "") + ". Nezapomeňte uložit.");
  } catch (e) {
    upozorni("Načtení z registru vozidel se nepovedlo (" + e.message + ").");
  } finally {
    tlacitko.disabled = false; tlacitko.removeAttribute("aria-busy");
  }
}

// ---- Tlačítko Načti u IČO (#11): název, adresa a DIČ firmy z ARES; doplněná pole zeleně, uloží se až Uložit.
async function nactiZAres(tlacitko, predpona) {
  const form = tlacitko.closest("form");
  const pole = (jmeno) => form.querySelector(`[name="${predpona}${jmeno}"]`);
  const ico = pole("ico").value.replace(/\s/g, "");
  if (!ico) { upozorni("Nejdřív zadejte IČO."); pole("ico").focus(); return; }
  tlacitko.disabled = true; tlacitko.setAttribute("aria-busy", "true");
  try {
    const odpoved = await fetch("/zakaznici/ares?ico=" + encodeURIComponent(ico));
    if (!odpoved.ok) throw new Error(odpoved.status);
    const v = await odpoved.json();
    if (v.chyba) { upozorni(v.chyba); pole("ico").focus(); return; }
    let zmeneno = 0;
    for (const [jmeno, hodnota] of Object.entries(v.pole)) {
      const p = pole(jmeno);
      if (!p || p.value === hodnota) continue;
      p.value = hodnota; zmeneno++;
      p.classList.add("doplneno-z-registru");
      p.dispatchEvent(new Event("input", {bubbles: true}));  // okno pozná neuložené změny
    }
    ukazZpravu(`ARES: ${zmeneno ? "doplněno polí: " + zmeneno : "údaje se shodují"} (${v.pole.nazev || ico}). Nezapomeňte uložit.`);
  } catch (e) {
    upozorni("Načtení z ARES se nepovedlo (" + e.message + ").");
  } finally {
    tlacitko.disabled = false; tlacitko.removeAttribute("aria-busy");
  }
}

// ---- #185: ovládání šipkami. Seznamy: ↑/↓ výběr řádku, Enter otevře, ←/→ další / předchozí záložka
// hlavního menu (dokola), Insert = nový záznam, písmeno/číslice skočí do hledání, ↓ z hledání zpět
// do seznamu, Esc z hledání ven. Detail zakázky: ↑/↓ položky materiálu i práce, Enter upraví, Insert = ceník.
// Nic z toho neplatí při psaní do pole, v rozbalovací nabídce, v otevřeném okně ani s Ctrl/Alt.
const mrizkaPolozek = () => document.querySelector(".obsah table.mrizka-polozek");
function radkyKlavesnici() {
  if (mrizkaPolozek()) return [...document.querySelectorAll(".obsah table.mrizka-polozek tbody tr")];
  const t = document.querySelector("#seznam table.klik-otevre, .obsah table.klik-otevre, .obsah table.klik-vybere");
  return t ? [...t.querySelectorAll("tbody tr")].filter((tr) => cilRadku(tr, "otevrit")) : [];
}
function vyberRadekKlavesnici(tr, posun = "nearest") {
  if (!tr) return;
  document.querySelectorAll(".obsah tbody tr.vybrany").forEach((r) => r.classList.remove("vybrany"));
  tr.classList.add("vybrany");
  vybranyRadek = tr;
  obnovTlacitkaRadku();
  tr.scrollIntoView({block: posun});
}
const poleHledani = () => document.querySelector(".obsah .filtr input[type=search]");
function otevriRadekKlavesnici(tr) {
  if (mrizkaPolozek()) {
    if (tr.dataset.upravit) { tr.hasAttribute("data-okno") ? otevriOkno(tr.dataset.upravit) : (location.href = tr.dataset.upravit); }
    return;
  }
  const cil = cilRadku(tr, "otevrit");
  if (!cil) return;
  location.href = tr.hasAttribute("data-formular") ? sNavratem(cil) : cil;
}
// ←/→ na seznamu: sousední záložka hlavního menu, za poslední zase první (jen na těchto seznamech)
const ZALOZKY_MENU = ["/zakazky", "/vozidla", "/zakaznici", "/cenik", "/prace", "/faktury", "/prijem"];
function prepniZalozku(smer) {
  const i = ZALOZKY_MENU.indexOf(location.pathname);
  if (i < 0) return false;
  location.href = ZALOZKY_MENU[(i + smer + ZALOZKY_MENU.length) % ZALOZKY_MENU.length];
  return true;
}
document.addEventListener("DOMContentLoaded", () => {
  if (vybranyRadek || mrizkaPolozek()) return;
  const radky = radkyKlavesnici();
  const id = new URLSearchParams(location.search).get("vybrat");
  const puvodni = id && radky.find((tr) => tr.id === `radek-${id}`);
  if (puvodni) vyberRadekKlavesnici(puvodni, "center");
  else vyberRadekKlavesnici(radky[0]);
});
document.addEventListener("htmx:afterSettle", (e) => {
  if (e.detail.target.id === "seznam" && !vybranyRadek) {
    const r = radkyKlavesnici();
    if (r.length) { r[0].classList.add("vybrany"); vybranyRadek = r[0]; obnovTlacitkaRadku(); }
  }
});
function otevriInsert() {
  // Detail zakázky: ceník oddílu vybraného řádku (materiál nebo práce). Bez výběru ceník materiálu.
  const material = document.getElementById("polozky-material");
  if (material) {
    const sekce = vybranyRadek && document.contains(vybranyRadek)
      ? vybranyRadek.closest(".sekce-polozek") : null;
    document.querySelector(`.akce [data-insert-sekce="${(sekce || material).id}"]`)?.click();
    return;
  }
  document.querySelector(".obsah [data-insert], .akce [data-insert]")?.click();
}
// Nápověda v liště: klávesy jen té obrazovky (nebo otevřeného okna), ne nová stránka.
const RADKY_NAPOVEDY = {
  seznam: [
    ["↑  ↓", "vybere řádek"],
    ["Enter", "otevře vybraný řádek"],
    ["←  →", "další a předchozí záložka menu, dokola"],
    ["Insert", "otevře stránku nového záznamu"],
    ["Ctrl+N", "totéž co Insert"],
    ["Home / End", "první a poslední řádek"],
    ["Page Up / Page Down", "o deset řádků"],
    ["psaní", "písmeno nebo číslice skočí do hledání; ↓ zpět do seznamu, Esc z hledání ven"],
  ],
  seznamBez: [
    ["↑  ↓", "vybere řádek"],
    ["Enter", "otevře vybraný řádek"],
    ["←  →", "další a předchozí záložka menu, dokola"],
    ["Home / End", "první a poslední řádek"],
    ["Page Up / Page Down", "o deset řádků"],
    ["psaní", "písmeno nebo číslice skočí do hledání; ↓ zpět do seznamu, Esc z hledání ven"],
  ],
  zakazka: [
    ["↑  ↓", "položky materiálu a práce"],
    ["Enter", "otevře úpravu vybrané položky"],
    ["Insert", "otevře stránku Přidat z ceníku pro oddíl vybraného řádku (materiál, nebo práce); bez výběru materiál"],
    ["Delete", "odebere položku, až po dotazu"],
    ["Ctrl+←  Ctrl+→", "množství o 1; pod 1 jen ručně"],
    ["Home / End", "první a poslední řádek"],
    ["Page Up / Page Down", "o deset řádků"],
    ["Esc", "zpět na seznam zakázek (tlačítko Zpět vlevo nahoře); z pole nejdřív vyskočí"],
  ],
  mrizka: [
    ["↑  ↓", "vybere řádek"],
    ["Enter", "otevře vybraný řádek"],
    ["Home / End", "první a poslední řádek"],
    ["Page Up / Page Down", "o deset řádků"],
  ],
  karta: [
    ["↑  ↓", "vybere řádek"],
    ["Enter", "otevře vybraný řádek"],
    ["Home / End", "první a poslední řádek"],
    ["Page Up / Page Down", "o deset řádků"],
    ["Esc", "zpět na seznam (tlačítko Zpět vlevo nahoře); z pole nejdřív vyskočí"],
  ],
  cenik: [
    ["Tab / Shift+Tab", "přepne ceník"],
    ["↑  ↓", "vybere řádek"],
    ["←  →", "ubere nebo přidá kus; pod 1 jen ručně"],
    ["Enter", "vloží"],
    ["Esc", "zpět na zakázku"],
  ],
  historie: [
    ["↑  ↓", "vybere řádek"],
    ["Mezerník", "zaškrtne řádek"],
    ["Enter", "vloží označené"],
    ["Esc", "zpět na zakázku"],
  ],
  formular: [
    ["Enter", "další pole"],
    ["Ctrl+Enter", "uloží"],
    ["Esc", "zavře okno; při změnách se zeptá"],
  ],
  formularStranka: [
    ["Enter", "další pole"],
    ["Tab / Shift+Tab", "další a předchozí pole"],
    ["Ctrl+Enter", "uloží a vrátí zpět"],
    ["Esc", "zruší a vrátí tam, odkud jste přišli; při změnách se zeptá"],
  ],
  pridat: [
    ["↑  ↓", "vybere řádek; nad prvním řádkem zpět do hledání"],
    ["Mezerník", "označí nebo odznačí řádek"],
    ["Enter", "vloží označené; bez označení řádek pod kurzorem"],
    ["←  →", "ubere nebo přidá kus vybranému řádku; pod 1 jen ručně"],
    ["Tab / Shift+Tab", "přepne katalog (je-li jich víc)"],
    ["psaní", "písmeno nebo číslice skočí do hledání"],
    ["Esc", "zpět na zakázku"],
  ],
  pin: [
    ["Enter", "potvrdí PIN"],
    ["Esc", "zpět"],
  ],
  importLkq: [
    ["Esc", "zpět na Materiál"],
  ],
  nastaveni: [
    ["Enter", "další pole"],
    ["Ctrl+Enter", "uloží"],
  ],
  prijem: [
    ["↑  ↓", "vybere řádek; tlačítko vlevo se změní podle řádku"],
    ["klik", "vybere řádek"],
    ["Enter / dvojklik", "otevře podrobnosti příjmu"],
    ["←  →", "další a předchozí záložka menu, dokola"],
    ["Home / End", "první a poslední řádek"],
    ["Page Up / Page Down", "o deset řádků"],
    ["Insert", "tady nic nedělá"],
  ],
  detail: [
    ["Esc", "zpět (tlačítko vlevo nahoře); z pole nejdřív vyskočí"],
  ],
  obecne: [
    ["?", "na této obrazovce nejsou zvláštní klávesy"],
  ],
};
function polozkyNapovedy() {
  const obsah = document.getElementById("okno-formular-obsah");
  const okno = document.getElementById("okno-formular");
  if (okno?.open && obsah) {
    if (obsah.querySelector(".okno-historie")) return RADKY_NAPOVEDY.historie;
    if (obsah.querySelector(".okno-cenik")) return RADKY_NAPOVEDY.cenik;
    return RADKY_NAPOVEDY.formular;
  }
  if (document.querySelector(".obsah .stranka-pridat")) return RADKY_NAPOVEDY.pridat;
  const p = location.pathname;
  if (["/zakazky", "/vozidla", "/zakaznici", "/cenik", "/prace"].includes(p)) return RADKY_NAPOVEDY.seznam;
  if (p === "/faktury") return RADKY_NAPOVEDY.seznamBez;
  if (p === "/prijem") return RADKY_NAPOVEDY.prijem;
  if (/^\/faktury\/\d+$/.test(p) || /^\/prijem\/[^/]+$/.test(p) || p === "/hledat") return RADKY_NAPOVEDY.detail;
  if (/^\/zakazky\/\d+$/.test(p)) return RADKY_NAPOVEDY.zakazka;
  if (/^\/vozidla\/\d+$/.test(p) || /^\/zakaznici\/\d+$/.test(p)) return RADKY_NAPOVEDY.karta;
  if (p === "/pin") return RADKY_NAPOVEDY.pin;
  if (p === "/cenik/import") return RADKY_NAPOVEDY.importLkq;
  if (p.startsWith("/nastaveni")) return RADKY_NAPOVEDY.nastaveni;
  if (document.querySelector(".obsah form.prijem, .obsah form.formular"))
    return document.querySelector(".akce a[data-esc]") ? RADKY_NAPOVEDY.formularStranka : RADKY_NAPOVEDY.formular;
  if (radkyKlavesnici().length) return RADKY_NAPOVEDY.mrizka;
  return RADKY_NAPOVEDY.obecne;
}
function ukazNapovedu() {
  const d = document.getElementById("okno-napoveda-klaves");
  const telo = d.querySelector("tbody");
  telo.replaceChildren();
  for (const [klavesa, popis] of polozkyNapovedy()) {
    const tr = document.createElement("tr");
    const a = document.createElement("td");
    const b = document.createElement("td");
    a.textContent = klavesa;
    b.textContent = popis;
    tr.append(a, b);
    telo.append(tr);
  }
  if (!d.open) d.showModal();
}
document.addEventListener("keydown", (e) => {
  if (e.key !== "F1" || e.ctrlKey || e.altKey || e.shiftKey || e.metaKey) return;
  e.preventDefault();
  if (!document.querySelector("dialog[open]")) ukazNapovedu();
});
document.addEventListener("DOMContentLoaded", () => {
  document.getElementById("tlacitko-napoveda")?.addEventListener("click", ukazNapovedu);
  // Po Esc prohlížeč vrátí výběr na tlačítko Nápověda a šipky pak seznam neposlouchají.
  document.getElementById("okno-napoveda-klaves")?.addEventListener("close", () => {
    // Prohlížeč vrací výběr na tlačítko až po zavření, někdy později než první odložený krok.
    const pust = () => {
      if (document.activeElement?.id === "tlacitko-napoveda") document.activeElement.blur();
    };
    setTimeout(pust, 0);
    setTimeout(pust, 50);
  });
});
document.addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && !e.altKey && !e.shiftKey && e.key.toLowerCase() === "n") {
    e.preventDefault();  // nezaloží nové okno prohlížeče
    if (document.querySelector("dialog[open]")) return;
    if (e.target.closest("input, textarea, select, [contenteditable]")) return;
    if (!["/zakazky", "/vozidla", "/zakaznici", "/cenik", "/prace"].includes(location.pathname)) return;
    document.querySelector(".obsah [data-insert], .akce [data-insert]")?.click();
    return;
  }
  if ((e.ctrlKey || e.metaKey) && !e.altKey && !e.shiftKey
      && (e.key === "ArrowLeft" || e.key === "ArrowRight")) {
    if (document.querySelector("dialog[open]")) return;
    // Tlačítko +/− v řádku smí mít výběr: jinak druhá šipka množství už nic neudělá.
    if (e.target.closest("input, textarea, select, [contenteditable], button, a[href]")
        && !e.target.closest(".mnozstvi-radku button.krok")) return;
    if (!mrizkaPolozek() || !vybranyRadek || !document.contains(vybranyRadek)) return;
    e.preventDefault();
    vybranyRadek.querySelector(`[data-krok="${e.key === "ArrowRight" ? 1 : -1}"]`)?.click();
    return;
  }
  if (e.ctrlKey || e.altKey || e.metaKey || document.querySelector("dialog[open]")) return;
  if (document.querySelector(".obsah .stranka-pridat")) return;  // stránky Přidat do zakázky mají obsluhu níže (#263)
  const hledani = poleHledani();
  if (hledani && e.target === hledani) {  // v hledání: ↓ do seznamu, Esc ven z pole
    if (e.key === "ArrowDown" || e.key === "Escape") {
      e.preventDefault();
      hledani.blur();
      if (e.key === "ArrowDown") vyberRadekKlavesnici(vybranyRadek && document.contains(vybranyRadek) ? vybranyRadek : radkyKlavesnici()[0]);
    }
    return;
  }
  if (e.key === "Escape") {  // detail zakázky, vozidla a zákazníka: Esc = tlačítko Zpět
    const pole = e.target.closest("input, textarea, select, [contenteditable]");
    if (pole) { e.preventDefault(); pole.blur(); return; }
    if (/^\/(zakazky|vozidla|zakaznici|faktury)\/\d+$/.test(location.pathname)
        || /^\/prijem\/[^/]+$/.test(location.pathname) || location.pathname === "/hledat") {
      const zpet = document.querySelector(".akce a.zpet");
      if (zpet) { e.preventDefault(); zpet.click(); }
    }
    return;
  }
  if (e.target.closest("input, textarea, select, [contenteditable], button, a[href]")) return;
  const radky = radkyKlavesnici();
  const i = radky.indexOf(vybranyRadek);
  if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    if (!radky.length) return;
    e.preventDefault();
    vyberRadekKlavesnici(i < 0 ? radky[0] : radky[Math.min(Math.max(i + (e.key === "ArrowDown" ? 1 : -1), 0), radky.length - 1)]);
  } else if (e.key === "Enter") {
    if (i < 0) return;
    e.preventDefault();
    otevriRadekKlavesnici(vybranyRadek);
  } else if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
    if (prepniZalozku(e.key === "ArrowRight" ? 1 : -1)) e.preventDefault();
  } else if (e.key === "Home" || e.key === "End") {
    if (!radky.length) return;
    e.preventDefault();
    vyberRadekKlavesnici(e.key === "Home" ? radky[0] : radky[radky.length - 1]);
  } else if (e.key === "PageUp" || e.key === "PageDown") {
    if (!radky.length) return;
    e.preventDefault();
    const od = i < 0 ? 0 : i;
    const krok = e.key === "PageDown" ? 10 : -10;
    vyberRadekKlavesnici(radky[Math.min(Math.max(od + krok, 0), radky.length - 1)]);
  } else if (e.key === "Insert") {
    if (mrizkaPolozek() || document.querySelector(".obsah [data-insert], .akce [data-insert], .akce [data-insert-sekce]")) {
      e.preventDefault();
      otevriInsert();
    }
  } else if (hledani && e.key.length === 1 && /[\p{L}\p{N}]/u.test(e.key)) {
    hledani.focus();  // znak se zapíše do pole hledání
    const konec = hledani.value.length;
    hledani.setSelectionRange(konec, konec);
  }
});

// ---- Okno Přidat z ceníku: řádek s data-pridat přidá dvojklik nebo Enter (s množstvím z řádku, předvyplněno 1).
// Šipky ↓ ↑ v hledání i v mřížce vybírají řádek, Enter ho přidá.
function pridejRadek(tr) {
  const form = tr.querySelector("form.radek-pridat");
  const pole = form && form.querySelector("[name=mnozstvi]");
  if (!form) return;
  if (pole && !pole.value.trim()) pole.value = "1";
  form.requestSubmit();
}
// #96: Enter v hledání materiálu – text přesně shodný s kódem dílu (bez ohledu na velikost písmen a mezery)
// díl vloží, jinak se otevře Nový materiál s kódem z hledání. Nejdřív se počká na čerstvé výsledky hledání.
const kodProShodu = (t) => String(t || "").toUpperCase().replace(/\s+/g, "");
let enterCeka = false;
async function enterVHledaniMaterialu(okno, hledani) {
  const hledany = kodProShodu(hledani.value);
  if (!hledany || enterCeka) return;
  enterCeka = true;
  try {
    const vysledky = okno.querySelector("#cenik-vysledky");
    await new Promise((hotovo) => {
      const konec = () => { clearTimeout(pojistka); vysledky.removeEventListener("htmx:afterSettle", konec); hotovo(); };
      const pojistka = setTimeout(konec, 3000);
      vysledky.addEventListener("htmx:afterSettle", konec);
      htmx.trigger(hledani, "search");  // hledání hned, bez čekání na prodlevu psaní
    });
    if (!document.contains(hledani) || kodProShodu(hledani.value) !== hledany) return;  // mezitím se psalo dál
    const shoda = [...okno.querySelectorAll(".vyber-cenik tbody tr[data-pridat]")]
      .find((tr) => kodProShodu(tr.dataset.kod) === hledany);
    if (shoda) pridejRadek(shoda);
    else okno.querySelector(".tlacitko-novy[data-s-hledanim]").click();
  } finally {
    enterCeka = false;
  }
}
function vyberRadekCeniku(tr) {
  if (!tr) return;
  tr.parentElement.querySelectorAll("tr.vybrany").forEach((r) => r.classList.remove("vybrany"));
  tr.classList.add("vybrany");
  vybranyRadek = tr;
  tr.scrollIntoView({block: "nearest"});
}
// ---- Okno Z historie (#188): ↓ ↑ vybírají řádek (kurzor na jeho zaškrtávátko), Mezerník zaškrtne,
// Enter vloží všechno označené (bez označení vybraný řádek), dvojklik zaškrtne. V polích se píše normálně.
function prepniOznaceni(tr) {
  const c = tr.querySelector("input[name=vybrano]");
  if (c) c.checked = !c.checked;
}
function vlozHistorii(okno) {
  const form = okno.querySelector("#vlozit-historii");
  if (!form) return;
  if (!form.querySelector("input[name=vybrano]:checked")) {
    const vybrany = okno.querySelector(".vyber-historie tbody tr.vybrany");
    if (!vybrany) return;
    vybrany.querySelector("input[name=vybrano]").checked = true;
  }
  form.requestSubmit();
}
document.addEventListener("keydown", (e) => {
  const okno = e.target.closest?.("#okno-formular .okno-historie");
  if (!okno || e.ctrlKey || e.altKey || e.metaKey) return;
  const radky = [...okno.querySelectorAll(".vyber-historie tbody tr[data-historie]")];
  const vybrany = radky.find((r) => r.classList.contains("vybrany"));
  const vTextu = e.target.matches("input[type=search], input[type=text]");
  if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    if (!radky.length) return;
    e.preventDefault();
    const i = radky.indexOf(vybrany);
    const cil = radky[i < 0 ? 0 : (e.key === "ArrowDown" ? Math.min(i + 1, radky.length - 1) : Math.max(i - 1, 0))];
    vyberRadekCeniku(cil);
    cil.querySelector("input[name=vybrano]")?.focus();
  } else if (e.key === "Enter") {
    e.preventDefault();
    vlozHistorii(okno);
  } else if (e.key === " " && !vTextu) {
    const tr = e.target.closest("tr[data-historie]") || vybrany;
    if (!tr) return;
    e.preventDefault();
    prepniOznaceni(tr);
  }
}, true);
document.addEventListener("keydown", (e) => {
  const okno = e.target.closest?.("#okno-formular .okno-cenik");
  if (okno?.classList.contains("okno-historie")) return;  // vlastní obsluha výše
  if (!okno || !["ArrowDown", "ArrowUp", "Enter", "Tab", "ArrowLeft", "ArrowRight"].includes(e.key)) return;
  if (e.ctrlKey || e.altKey || e.metaKey) return;
  if (e.target.closest("form.radek-pridat") || e.target.closest("button, a")) return;  // pole množství: Enter = Přidat
  const radky = [...okno.querySelectorAll(".vyber-cenik tbody tr[data-pridat]")];
  const vybrany = radky.find((r) => r.classList.contains("vybrany"));
  if (e.key === "Tab") {  // #185: Tab / Shift+Tab přepne ceník (sklady, Z historie) – text hledání zůstane
    const zdroje = [...okno.querySelectorAll(".prepinac-katalogu a[href]")];
    if (zdroje.length < 2) return;
    e.preventDefault();
    const i = zdroje.findIndex((a) => a.classList.contains("aktivni"));
    zdroje[(i + (e.shiftKey ? -1 : 1) + zdroje.length) % zdroje.length].click();
    return;
  }
  if (e.key === "ArrowLeft" || e.key === "ArrowRight") {  // #185: ←/→ ubere / přidá kus vybranému řádku
    if (!vybrany) return;  // bez vybraného řádku posouvají kurzor v hledání
    e.preventDefault();
    vybrany.querySelector(`[data-krok="${e.key === "ArrowRight" ? 1 : -1}"]`)?.click();
    return;
  }
  if (e.key === "Enter") {
    e.preventDefault();
    if (vybrany) pridejRadek(vybrany);
    else if (e.target.matches("input[type=search]") && okno.querySelector(".tlacitko-novy[data-s-hledanim]"))
      enterVHledaniMaterialu(okno, e.target);
    else if (radky.length === 1) pridejRadek(radky[0]);  // práce: jediný nalezený řádek
    return;
  }
  e.preventDefault();
  const i = radky.indexOf(vybrany);
  vyberRadekCeniku(radky[e.key === "ArrowDown" ? Math.min(i + 1, radky.length - 1) : Math.max(i - 1, 0)]);
});
// Po přidání (okno se znovu vykreslí) kurzor zpět do hledání a okno nehlásí neuložené změny;
// po uložení karty ceníku otevřené z tohoto okna se okno ceníku vrátí.
// Okno Přidat z ceníku (#46): Vložit (tlačítko, Enter, dvojklik) zapíše řádek rovnou do zakázky (HTMX),
// okno zůstane otevřené s potvrzením a po zavření se detail zakázky obnoví.
const hlaseniOkna = (text, chyba = false) => {
  const p = document.querySelector("#okno-formular-obsah .hlaseni-okna");
  if (p) { p.textContent = text; p.className = "hlaseni-okna " + (chyba ? "chyba" : "uspech"); }
};
const textMnozstvi = (c) => String(Math.round(c * 1000) / 1000).replace(".", ",");
// Tlačítka − / + u množství (okno ceníku, řádky zakázky). Minus nejde pod 1 (menší množství se píše ručně).
// V řádku zakázky se uloží až chvíli po posledním kliknutí (víc kliknutí = jedno uložení).
let casovacKroku = null;
// Tlačítko Kopírovat (např. VIN na kartě vozidla): text z data-kopirovat do schránky, krátce zelená fajfka (#154)
// #195: na http (síť dílny) není navigator.clipboard. Náhradní kopírování nesmí záviset na označení textu –
// řádky seznamů mají user-select: none a prohlížeč pak zkopíroval prázdný výběr. Text se proto vloží přímo
// v události copy. Fajfka jen při skutečném úspěchu, jinak hláška s textem k ručnímu zkopírování.
function kopirujNahradne(text) {
  let zapsano = false;
  const priKopirovani = (ev) => { ev.clipboardData.setData("text/plain", text); ev.preventDefault(); zapsano = true; };
  document.addEventListener("copy", priKopirovani, true);
  const pole = Object.assign(document.createElement("textarea"), {value: text, readOnly: true});
  pole.style.cssText = "position:fixed;top:0;left:0;opacity:0;user-select:text;-webkit-user-select:text";
  document.body.append(pole);
  pole.focus(); pole.select();
  let ok = false;
  try { ok = document.execCommand("copy"); } catch { ok = false; }
  pole.remove();
  document.removeEventListener("copy", priKopirovani, true);
  return ok && zapsano;
}
async function kopiruj(text) {
  if (navigator.clipboard && window.isSecureContext) {
    try { await navigator.clipboard.writeText(text); return true; } catch { /* zkusit náhradní */ }
  }
  return kopirujNahradne(text);
}
document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-kopirovat]");
  if (!b) return;
  const text = b.dataset.kopirovat;
  if (!(await kopiruj(text))) {
    ukazZpravu("!Kopírování se nepovedlo – označte text a stiskněte Ctrl+C: " + text);
    return;
  }
  const popisek = b.dataset.popisek ||= b.title;
  b.classList.add("zkopirovano"); b.title = "Zkopírováno";
  clearTimeout(b._casovac);
  b._casovac = setTimeout(() => { b.classList.remove("zkopirovano"); b.title = popisek; }, 1500);
});
document.addEventListener("click", (e) => {
  const tlacitko = e.target.closest("[data-krok]");
  if (!tlacitko) return;
  e.preventDefault();
  const pole = tlacitko.closest(".krokovac").querySelector("input");
  const ted = cisloZPole(pole.value) ?? 0;
  const krok = Number(tlacitko.dataset.krok);
  const nove = krok > 0 ? ted + krok : (ted > 1 ? Math.max(1, ted + krok) : ted);
  if (nove === ted) return;
  pole.value = textMnozstvi(nove);
  if (document.activeElement === tlacitko) tlacitko.blur();
  const form = pole.closest("form.mnozstvi-radku");
  if (form) {
    const tr = form.closest("tr");
    if (tr?.dataset.otevrit) sessionStorage.setItem("autoservis-vyber", tr.dataset.otevrit);
    clearTimeout(casovacKroku);
    casovacKroku = setTimeout(() => form.requestSubmit(), 700);
  }
});
document.addEventListener("click", (e) => {
  const smazat = e.target.closest("[data-smazat-radek]");
  if (!smazat) return;
  e.stopPropagation();
  potvrd(smazat.closest("tr")?.dataset.odebratText || "Odebrat položku ze zakázky?",
    {ano: "Odebrat", nebezpecne: true}).then((ano) => { if (ano) odesliPost(smazat.dataset.smazatRadek); });
});
document.addEventListener("htmx:afterSettle", (e) => {
  if (e.detail.target.id !== "okno-formular-obsah") return;
  if (e.detail.target.querySelector("[data-bez-potvrzeni]")) oknoZmeneno = false;
  const hledani = e.detail.target.querySelector(".okno-cenik input[type=search]");
  if (hledani && document.activeElement === document.body) hledani.focus();
});

// ---- Zvýrazněný řádek (např. právě uložená položka ceníku): vybrat ho a odrolovat na něj.
document.addEventListener("DOMContentLoaded", () => {
  // Po uložení množství se stránka překreslí. Stejný řádek vybrat znovu, ať Ctrl+šipka jde opakovat.
  const ulozene = sessionStorage.getItem("autoservis-vyber");
  if (ulozene) {
    sessionStorage.removeItem("autoservis-vyber");
    const zachovat = [...document.querySelectorAll(".obsah tbody tr")].find((r) => r.dataset.otevrit === ulozene);
    if (zachovat) {
      zachovat.classList.add("vybrany");
      vybranyRadek = zachovat;
      obnovTlacitkaRadku();
      zachovat.scrollIntoView({block: "nearest"});
      return;
    }
  }
  const tr = document.querySelector(".obsah tbody tr.zvyrazneny");
  if (!tr) return;
  tr.classList.add("vybrany"); vybranyRadek = tr; obnovTlacitkaRadku();
  tr.scrollIntoView({block: "center"});
});

// ---- #246/#254: „Převzít“ ceny od LKQ v kartě materiálu – vyplní Nákup a Prodej bez DPH a přepočte s DPH;
// uloží až Uložit. data-lkq-prevzit = "nakupni_cena:131.34 cena:199" (pole:hodnota oddělené mezerou).
document.addEventListener("click", (e) => {
  const tlacitko = e.target.closest?.("[data-lkq-prevzit]");
  if (!tlacitko) return;
  const form = tlacitko.closest("form");
  tlacitko.dataset.lkqPrevzit.split(" ").forEach((dvojice) => {
    const [jmeno, hodnota] = dvojice.split(":");
    const pole = form?.querySelector(`[name="${jmeno}"]`);
    if (!pole) return;
    pole.value = naPole(cisloZPole(hodnota));
    pole.dispatchEvent(new Event("input", {bubbles: true}));
  });
});

// ---- #246: hledání v uložených položkách z LKQ (kód i bez mezer a teček, název); Enter nic neodesílá.
const bezOddelovacu = (t) => String(t).toLowerCase().replace(/[\s.\-\/]/g, "");
document.addEventListener("input", (e) => {
  if (!e.target.matches?.("[data-filtr-lkq]")) return;
  const hledane = bezOddelovacu(e.target.value), slova = e.target.value.toLowerCase().split(/\s+/).filter(Boolean);
  e.target.closest("form").querySelectorAll(".seznam-lkq tbody tr").forEach((tr) => {
    const text = [...tr.querySelectorAll("[data-hledat]")].map((td) => td.textContent).join(" ").toLowerCase();
    tr.hidden = !(bezOddelovacu(text).includes(hledane) || slova.every((s) => text.includes(s)));
  });
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && e.target.matches?.("[data-filtr-lkq]")) e.preventDefault();
});

// ---- Návrh 11, etapa 3 (#263): stránky „Přidat do zakázky“ (ceník materiálu a prací, historie vozidla,
// dodací listy LKQ) místo oken. Řádky se označují zaškrtávátkem; Vložit vybrané (N) vlevo, Enter nebo dvojklik
// je vloží a stránka se vrátí na detail zakázky. Označené řádky si stránka pamatuje i po novém hledání.
// Klávesy: ↑ ↓ výběr řádku (kurzor na jeho zaškrtávátko), Mezerník označí, ←/→ ubere / přidá kus vybranému
// řádku, Enter vloží označené (bez označení řádek pod kurzorem; v hledání materiálu přesný kód vloží, jinak
// Nový materiál s kódem – #96), Tab / Shift+Tab přepne katalog, písmeno skočí do hledání, Esc zpět na zakázku.
const strankaPridat = () => document.querySelector(".obsah .stranka-pridat");
const radkyVyberu = (koren = strankaPridat()) =>
  koren ? [...koren.querySelectorAll("tbody tr[data-vyber]")].filter((tr) => !tr.hidden) : [];
const zaskrtavatkoRadku = (tr) => tr.querySelector("td.sl-vyber input[type=checkbox], input[type=checkbox]");
const klicOznaceni = (c) => `${c.name}:${c.value}`;
const oznaceneRadky = new Map();  // "vybrano:12" → {jmeno, hodnota, mnozstvi, cena}
function zapamatujRadek(tr) {
  const c = zaskrtavatkoRadku(tr);
  if (!c) return;
  const mnozstvi = tr.querySelector("input.vstup-mnozstvi");
  if (c.checked) {
    oznaceneRadky.set(klicOznaceni(c), {jmeno: c.name, hodnota: c.value, mnozstvi: mnozstvi?.value || "",
                                        cena: cisloZPole(tr.dataset.cena ?? "") ?? null});
  } else oznaceneRadky.delete(klicOznaceni(c));
}
function obnovPocetVybranych() {
  let soucet = 0;
  for (const r of oznaceneRadky.values()) if (r.cena != null) soucet += r.cena * (cisloZPole(r.mnozstvi) ?? 1);
  document.querySelectorAll("[data-pocet-vybranych]").forEach((el) => { el.textContent = String(oznaceneRadky.size); });
  const text = soucet.toLocaleString("cs-CZ", {minimumFractionDigits: 2, maximumFractionDigits: 2});
  document.querySelectorAll("[data-soucet-vybranych]").forEach((el) => { el.textContent = text; });
  const tabulka = strankaPridat()?.querySelector("[data-oznacit-tabulku]");
  if (tabulka) {
    const radky = radkyVyberu();
    tabulka.checked = radky.length > 0 && radky.every((tr) => zaskrtavatkoRadku(tr)?.checked);
  }
}
function nactiOznaceni() {  // po načtení stránky a po novém hledání: zaškrtnout zapamatované řádky
  radkyVyberu().forEach((tr) => {
    const c = zaskrtavatkoRadku(tr);
    if (!c) return;
    const r = oznaceneRadky.get(klicOznaceni(c));
    if (r) {
      c.checked = true;
      const pole = tr.querySelector("input.vstup-mnozstvi");
      if (pole && r.mnozstvi) pole.value = r.mnozstvi;
    } else if (c.checked) zapamatujRadek(tr);
  });
  obnovPocetVybranych();
}
function oznacRadek(tr, stav) {
  const c = zaskrtavatkoRadku(tr);
  if (!c) return;
  c.checked = stav ?? !c.checked;
  zapamatujRadek(tr);
  obnovPocetVybranych();
}
function oznacVse(stav) {
  radkyVyberu().forEach((tr) => {
    const c = zaskrtavatkoRadku(tr);
    if (c) { c.checked = stav; zapamatujRadek(tr); }
  });
  obnovPocetVybranych();
}
function vybranyRadekVyberu() {
  return radkyVyberu().find((tr) => tr.classList.contains("vybrany")) || null;
}
function vyberRadekVyberu(tr, kurzor = true) {
  if (!tr) return;
  strankaPridat()?.querySelectorAll("tbody tr.vybrany").forEach((r) => r.classList.remove("vybrany"));
  tr.classList.add("vybrany");
  vybranyRadek = tr;
  tr.scrollIntoView({block: "nearest"});
  if (kurzor) zaskrtavatkoRadku(tr)?.focus({preventScroll: true});
}
const formularVyberu = () => strankaPridat()?.querySelector("form[data-vlozit-vybrane], form#import-lkq-api, form#import-lkq")
  || null;
function vlozVybrane(jenRadek = null) {
  const form = formularVyberu();
  if (!form) return;
  if (jenRadek) {  // dvojklik: vloží jen tento řádek
    oznacVse(false);
    oznaceneRadky.clear();
    oznacRadek(jenRadek, true);
  } else if (!oznaceneRadky.size) {  // nic označené → řádek pod kurzorem
    const tr = vybranyRadekVyberu();
    if (!tr) { ukazZpravu("!Označte řádek Mezerníkem, nebo ho vyberte šipkami a stiskněte Enter."); return; }
    oznacRadek(tr, true);
  }
  form.requestSubmit();
}
document.addEventListener("submit", (e) => {
  const form = e.target;
  const stranka = strankaPridat();
  if (!stranka) return;
  const zakazka = stranka.dataset.zakazkaVyberu;
  const zdroj = zdrojVyberu();
  // Načtení souboru nebo obnovení dodacích listů nevkládá položky do zakázky.
  if (form.id === "import-lkq-soubor" || e.submitter?.getAttribute("formaction")) {
    if (zdroj === "import-lkq-api") vyberPodleZdroje[zdroj] = [...oznaceneRadky];
    ulozPrechodVyberu(zakazka);
    return;
  }
  if (form !== formularVyberu()) return;
  // označené řádky, které po hledání nejsou vidět, odejdou ve skrytých polích; hledání jde s nimi (chyba → stejný seznam)
  form.querySelectorAll("input[data-skryty-vyber]").forEach((i) => i.remove());
  const pridej = (jmeno, hodnota) => {
    const pole = Object.assign(document.createElement("input"), {type: "hidden", name: jmeno, value: hodnota});
    pole.dataset.skrytyVyber = "1";
    form.append(pole);
  };
  for (const r of oznaceneRadky.values()) {
    if ([...form.querySelectorAll(`input[type=checkbox][name="${r.jmeno}"]`)].some((c) => c.value === r.hodnota)) continue;
    pridej(r.jmeno, r.hodnota);
    if (r.mnozstvi) pridej(`mnozstvi_${r.hodnota}`, r.mnozstvi);
  }
  const q = strankaPridat().querySelector(".radek-hledani-okna input[type=search]");
  const skryteQ = form.querySelector("input[type=hidden][name=q]");
  if (q && skryteQ) skryteQ.value = q.value;
}, true);
document.addEventListener("change", (e) => {
  if (!strankaPridat()) return;
  if (e.target.matches?.("[data-oznacit-tabulku]")) { oznacVse(e.target.checked); return; }
  const tr = e.target.closest?.(".stranka-pridat tr[data-vyber]");
  if (tr && e.target === zaskrtavatkoRadku(tr)) { zapamatujRadek(tr); obnovPocetVybranych(); }
});
document.addEventListener("input", (e) => {  // psané množství řádek rovnou označí
  const tr = e.target.closest?.(".stranka-pridat tr[data-vyber]");
  if (!tr || !e.target.matches("input.vstup-mnozstvi")) return;
  oznacRadek(tr, true);
});
document.addEventListener("click", (e) => {
  if (!strankaPridat()) return;
  const krok = e.target.closest?.(".stranka-pridat tr[data-vyber] [data-krok]");
  if (krok) { const tr = krok.closest("tr"); setTimeout(() => oznacRadek(tr, true), 0); return; }
  // Nový materiál, katalog: text hledání jde s sebou (kód nového dílu, hledání v jiném katalogu)
  const odkaz = e.target.closest?.(".akce a[data-s-hledanim]:not([data-okno])");
  const text = strankaPridat().querySelector(".radek-hledani-okna input[type=search]")?.value.trim();
  if (odkaz && text && !e.ctrlKey && !e.metaKey && !e.shiftKey) {
    e.preventDefault();
    const adresa = new URL(odkaz.getAttribute("href"), location.href);
    adresa.searchParams.set(odkaz.dataset.sHledanim, text);
    location.href = adresa.pathname + adresa.search;
    return;
  }
  // klik do řádku (mimo pole a tlačítka) ho vybere
  const tr = e.target.closest?.(".stranka-pridat tbody tr[data-vyber]");
  if (tr && !e.target.closest("button, a, input, label")) vyberRadekVyberu(tr, false);
  else if (tr && e.target.matches("input[type=checkbox]")) vyberRadekVyberu(tr, false);
});
document.addEventListener("dblclick", (e) => {
  const tr = e.target.closest?.(".stranka-pridat tbody tr[data-vyber]");
  if (!tr || e.target.closest("a, button, input, select, textarea, label")) return;
  e.stopImmediatePropagation();
  vlozVybrane(tr);
}, true);
// #96 na stránce: Enter v hledání materiálu – přesná shoda kódu vloží ten díl, jinak Nový materiál s kódem
async function enterVHledaniStranky(stranka, hledani) {
  const hledany = kodProShodu(hledani.value);
  if (!hledany || enterCeka) return;
  enterCeka = true;
  try {
    const vysledky = stranka.querySelector("#cenik-vysledky");
    await new Promise((hotovo) => {
      const konec = () => { clearTimeout(pojistka); vysledky.removeEventListener("htmx:afterSettle", konec); hotovo(); };
      const pojistka = setTimeout(konec, 3000);
      vysledky.addEventListener("htmx:afterSettle", konec);
      htmx.trigger(hledani, "search");
    });
    if (!document.contains(hledani) || kodProShodu(hledani.value) !== hledany) return;
    const shoda = radkyVyberu(stranka).find((tr) => kodProShodu(tr.dataset.kod) === hledany);
    if (shoda) vlozVybrane(shoda);
    else document.querySelector(".akce .tlacitko-novy[data-s-hledanim]")?.click();
  } finally {
    enterCeka = false;
  }
}
document.addEventListener("keydown", (e) => {
  const stranka = strankaPridat();
  if (!stranka || e.ctrlKey || e.altKey || e.metaKey || document.querySelector("dialog[open]")) return;
  if (e.target.closest?.(".akce")) return;  // tlačítka vlevo: Enter / Mezerník je stisknou
  const radky = radkyVyberu(stranka);
  const vybrany = vybranyRadekVyberu();
  const hledani = stranka.querySelector(".radek-hledani-okna input[type=search], input[data-filtr-lkq]");
  if (e.target.matches?.("[data-oznacit-tabulku]") && e.key === " ") return;
  const vHledani = e.target === hledani;
  const vMnozstvi = e.target.matches?.("input.vstup-mnozstvi");
  const vTextu = e.target.matches?.("input[type=search], input[type=text], textarea");
  if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    if (!radky.length) return;
    e.preventDefault();
    const i = radky.indexOf(vybrany);
    if (e.key === "ArrowUp" && i === 0 && hledani) {  // nad prvním řádkem zpět do hledání
      hledani.focus();
      return;
    }
    vyberRadekVyberu(radky[i < 0 ? 0 : (e.key === "ArrowDown" ? Math.min(i + 1, radky.length - 1) : Math.max(i - 1, 0))]);
  } else if (e.key === "Enter") {
    if (e.target.matches?.("button, a")) return;
    e.preventDefault();
    if (vMnozstvi) { oznacRadek(e.target.closest("tr"), true); vlozVybrane(); return; }
    if (vHledani && !oznaceneRadky.size && !vybrany) {
      if (hledani.matches("[data-filtr-lkq]")) return;
      if (document.querySelector(".akce .tlacitko-novy[data-s-hledanim]") && hledani.value.trim()) {
        enterVHledaniStranky(stranka, hledani);
        return;
      }
      if (radky.length === 1) { vlozVybrane(radky[0]); return; }
      return;
    }
    vlozVybrane();
  } else if (e.key === " " && !vTextu) {
    const tr = e.target.closest?.("tr[data-vyber]") || vybrany;
    if (!tr) return;
    e.preventDefault();
    oznacRadek(tr);
  } else if ((e.key === "ArrowLeft" || e.key === "ArrowRight") && !vTextu) {
    if (!vybrany) return;
    e.preventDefault();
    vybrany.querySelector(`[data-krok="${e.key === "ArrowRight" ? 1 : -1}"]`)?.click();
  } else if (e.key === "Tab" && !vMnozstvi) {
    const katalogy = [...document.querySelectorAll(".akce .prepinac-katalogu a[href]")];
    if (katalogy.length < 2) return;
    e.preventDefault();
    const i = katalogy.findIndex((a) => a.classList.contains("aktivni"));
    katalogy[(i + (e.shiftKey ? -1 : 1) + katalogy.length) % katalogy.length].click();
  } else if (hledani && !vTextu && e.key.length === 1 && /[\p{L}\p{N}]/u.test(e.key)) {
    hledani.focus();  // znak se zapíše do hledání
    const konec = hledani.value.length;
    hledani.setSelectionRange?.(konec, konec);
  }
});
// Rozpracovaný výběr držíme po zdrojích: stejné ID v ceníku a historii značí jiné položky.
const KLIC_ROZPRACOVANEHO_VYBERU = "autoservis-rozpracovany-vyber";
const zdrojVyberu = () => formularVyberu()?.id || "";
let vyberPodleZdroje = {};
document.addEventListener("click", (e) => {
  const zakazka = strankaPridat()?.dataset.zakazkaVyberu;
  const odkaz = e.target.closest?.("a[data-prepnout-vyber]");
  if (!zakazka || !odkaz || e.ctrlKey || e.metaKey || e.shiftKey || e.button) return;
  const zdroj = zdrojVyberu();
  if (zdroj === "import-lkq") {
    e.preventDefault();
    e.stopPropagation();
    potvrd("Při přepnutí se zavře náhled načteného souboru LKQ. Pro nový náhled soubor znovu vyberte.",
      {ano: "Přepnout zdroj"}).then((ano) => {
        if (ano) { ulozPrechodVyberu(zakazka); location.href = odkaz.href; }
      });
    return;
  }
  if (zdroj) vyberPodleZdroje[zdroj] = [...oznaceneRadky];
  ulozPrechodVyberu(zakazka);
}, true);
function ulozPrechodVyberu(zakazka) {
  try {
    sessionStorage.setItem(KLIC_ROZPRACOVANEHO_VYBERU, JSON.stringify({zakazka, zdroje: vyberPodleZdroje}));
  } catch (_) { /* prohlížeč nepovolil úložiště */ }
}
document.addEventListener("DOMContentLoaded", () => {
  try {
    const ulozene = sessionStorage.getItem(KLIC_ROZPRACOVANEHO_VYBERU);
    sessionStorage.removeItem(KLIC_ROZPRACOVANEHO_VYBERU);
    if (!strankaPridat()) return;
    if (ulozene) {
      const vyber = JSON.parse(ulozene);
      if (vyber.zakazka === strankaPridat().dataset.zakazkaVyberu) {
        vyberPodleZdroje = vyber.zdroje;
        for (const [klic, radek] of vyberPodleZdroje[zdrojVyberu()] || []) oznaceneRadky.set(klic, radek);
      }
    }
  } catch (_) { /* nečitelný záznam: začít bez výběru */ }
  nactiOznaceni();
});
document.addEventListener("htmx:afterSettle", (e) => {
  if (!strankaPridat() || !e.detail.target.closest?.(".stranka-pridat")) return;
  vybranyRadek = null;
  nactiOznaceni();
});

// ---- Návrh 11 (#263): Esc na stránkách, které dřív byly okny, = tlačítko vlevo s data-esc (Zpět na zakázku,
// Zrušit). Platí i z pole. Formulář se změnami se před odchodem zeptá (data-hlidat-zmeny), stejně jako dřív okno.
let strankaZmenena = false;
document.addEventListener("input", (e) => {
  if (e.target.closest?.(".obsah form") && e.target.type !== "search" && e.target.type !== "file"
      && !e.target.closest("[data-bez-potvrzeni], .stranka-pridat")) strankaZmenena = true;
});
document.addEventListener("submit", () => { strankaZmenena = false; });
async function opustStranku(odkaz) {
  if (odkaz.hasAttribute("data-hlidat-zmeny") && strankaZmenena
      && !(await potvrd("Odejít bez uložení změn?", {ano: "Zahodit změny", ne: "Pokračovat v úpravách", nebezpecne: true})))
    return;
  strankaZmenena = false;
  location.href = odkaz.href;
}
document.addEventListener("click", (e) => {
  const odkaz = e.target.closest?.(".akce a[data-hlidat-zmeny]");
  if (!odkaz || e.ctrlKey || e.metaKey || e.shiftKey || !strankaZmenena) return;
  e.preventDefault();
  opustStranku(odkaz);
});
document.addEventListener("keydown", (e) => {
  if (e.key !== "Escape" || e.ctrlKey || e.altKey || e.metaKey || document.querySelector("dialog[open]")) return;
  const odkaz = document.querySelector(".akce a[data-esc]");
  if (!odkaz) return;
  e.preventDefault();
  e.stopImmediatePropagation();
  document.activeElement?.blur?.();
  opustStranku(odkaz);
}, true);

function obnovPrehledDokladu() {
  const form = document.getElementById("formular-dokladu");
  const prehled = form?.querySelector(".prehled-vystaveni");
  if (!prehled) return;
  prehled.querySelector("[data-prehled-dokladu]").textContent = form.elements.odb_nazev?.value.trim() || "Bez odběratele";
  prehled.querySelector("[data-prehled-vozidla]").textContent = form.elements.spz?.value.trim() || "Bez vozidla";
}
document.addEventListener("DOMContentLoaded", obnovPrehledDokladu);
document.addEventListener("htmx:afterSettle", obnovPrehledDokladu);
document.addEventListener("input", (e) => {
  if (e.target.form?.id === "formular-dokladu") obnovPrehledDokladu();
});

// Databázové okno po zavření vrací kurzor do odpovídajícího pole, i po výměně panelu přes HTMX.
let navratZDatabaze = null;
function otevriDatabazi(spoustec) {
  const okno = document.getElementById("okno-databaze");
  navratZDatabaze = {form: spoustec.form, selektor: spoustec.dataset.fokusPoVyberu, spoustec};
  if (!okno.open) okno.showModal();
  okno.querySelector("input[type=search]")?.focus({preventScroll: true});
}
document.addEventListener("DOMContentLoaded", () => {
  document.getElementById("okno-databaze")?.addEventListener("close", () => {
    const navrat = navratZDatabaze;
    navratZDatabaze = null;
    if (!navrat) return;
    const pole = navrat.selektor && navrat.form?.querySelector(navrat.selektor);
    (pole || navrat.spoustec).focus({preventScroll: true});
  });
});
document.addEventListener("htmx:afterSettle", (e) => {
  if (e.detail.target.id !== "okno-obsah") return;
  document.querySelector("#okno-databaze[open] input[type=search]")?.focus({preventScroll: true});
});

document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll("[data-volba-sloupcu]").forEach((prepinac) => {
    const obsah = prepinac.closest(".obsah");
    const klic = `autoservis-sloupce:${prepinac.dataset.volbaSloupcu}`;
    try { prepinac.checked = localStorage.getItem(klic) === "ano"; } catch (_) { /* výchozí zobrazení */ }
    function zobraz() { obsah?.classList.toggle("bez-volitelnych-sloupcu", !prepinac.checked); }
    zobraz();
    prepinac.addEventListener("change", () => {
      zobraz();
      try { localStorage.setItem(klic, prepinac.checked ? "ano" : "ne"); } catch (_) { /* volba platí pro tuto stránku */ }
    });
  });
});
