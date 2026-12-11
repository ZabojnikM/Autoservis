# Vzhled aplikace – „Návrh 11“

Platí od 10. 12. 2026 (#260, etapa 1 #261). Nahrazuje styl „Moderní“ (fialovo-modrý, oblé rohy, 18. 11. 2026).
Mění se jen vzhled a umístění ovládacích prvků. Funkce, texty tlačítek, stavy zakázek a klávesové zkratky zůstávají.

## Kde to je

| Soubor | Co |
|---|---|
| `app/web/static/app.css` | oddíl **VZHLED „NÁVRH 11“** úplně na konci souboru. Musí zůstat poslední, přepisuje vše nad ním (i starší vrstvu „Moderní“, která zůstává kvůli rozměrům). |
| `app/web/templates/_makra.html` | pořadí tlačítek formulářů (`tlacitka_formulare`, `tlacitka_karty_z_ceniku`) a `tlacitko_smazat` |
| `app/web/templates/base.html` | bez webového písma, používá se systémové písmo (funguje i bez internetu) |
| `app/web/static/tisk.css` | tisk zůstává světlý a beze změny |

## Charakter

- Papírová plocha v teplé šedi, karty v barvě papíru, tenké rámečky, žádné měkké stíny.
- Tmavě petrolejová horní lišta a levý sloupec akcí. Petrolejová je i barva odkazů a výběru.
- **Jedna oranžová hlavní akce** na obrazovce. Ostatní akce jsou průsvitná tlačítka v levém sloupci.
- Ostré rohy: karty a tabulky 2 px, tlačítka a pole 4 px, štítky (SPZ) 3 px.
- Kódy, SPZ a VIN neproporcionálním písmem (DejaVu Sans Mono).
- Tmavý režim používá stejné rozložení. Paleta je v `@media screen`, takže tisk zůstává světlý.

## Levý sloupec akcí

Stejné pořadí na každé obrazovce, shora dolů:

1. **Zpět** / **Zrušit** – bez rámečku, tučně, se šipkou ‹ (šipka se nečte čtečkou obrazovky). Esc dělá totéž.
2. čára, pak **jedna oranžová hlavní akce** (Uložit, Zapsat úhradu, Nová zakázka …).
3. Skupiny dalších akcí (Tisk/PDF, odkazy na související doklady …), oddělené čarou, případně s nadpisem `.nadpis-akci`.
4. **Smazat** úplně dole, za čárkovanou čarou, červeným textem. Když smazat nejde, tlačítko je zakázané
   (čárkovaný rámeček) a pod ním je důvod.
5. Klávesové zkratky (`.klavesy`), vždy poslední. Zkratky i vysvětlivky v levém sloupci mají velikost `.75rem` (#269).

V detailu zakázky má **Zpět** světlý rámeček. **Faktura** a **Vyúčtování** jsou ve skupině **Uzavřít** se stejným stylem jako akce u materiálu.

Sloupec je široký 170 px, drží se pod lištou (`position: sticky`, `top: 58px`) a na plnou výšku okna.
Když se akce nevejdou, sloupec se posouvá sám. V okně nad stránkou (`.okno-formular`) je sloupec bez pevné výšky.

Hlavní akce = tlačítko v `.akce` bez třídy `secondary`, `outline`, `zpet`, `smazat-akce`, `kopirovat` a bez `disabled`.
Na obrazovce má být jen jedno takové tlačítko.

Na detailu zakázky jsou pod hlavní akcí skupiny **Přidat materiál**, **Přidat práci** a **Stav zakázky**.
Záhlaví ukazuje stav a číslo zakázky. Nadpisy tabulek obsahují počet položek a součet bez DPH.
Úprava, množství, cena a smazání položky zůstávají u příslušného řádku.

### Stránky místo oken (etapa 3, #263)

Přidání materiálu a práce, úprava položky, Upravit zakázku a vystavení dokladu jsou z detailu zakázky stránky
(okna zůstávají jen pro potvrzení a PIN). Po uložení se stránka vrací na detail zakázky s hláškou nahoře.

### Formuláře ze seznamů a karet jako stránky (etapa 6, #268)

Nová zakázka, vozidlo, zákazník, materiál a práce, úprava vozidla, zákazníka a řádku ceníku, Zapsat úhradu,
Import LKQ, akce v Příjmu i PIN pro Nastavení jsou stránky s levým sloupcem (Zrušit nahoře, pod čarou Uložit).
Okénka slouží pro potvrzení (Ano / Ne), výběr z databáze ve formuláři a nápovědu kláves (F1).

- Odkaz nebo řádek s `data-formular` otevře stránku a `app.js` (`sNavratem`) přidá `zpet` = aktuální adresa
  (seznam i s hledáním a řazením). Server bere jen cesty uvnitř aplikace (`bezpecny_navrat`), jinak výchozí návrat.
- Zrušit a Esc vedou na `zpet`; formulář si ho drží v adrese odeslání, takže platí i po chybě.
  Uložení úprav (vozidlo, zákazník, zakázka, úhrada, ceník) vrací na `zpet`, seznam ceníku navíc zvýrazní řádek.
- Detail otevřené zakázky nemá tlačítko Nová zakázka. Z Příjmu se formulář otevře rovnou s vozidlem a tachometrem.

Stránky Přidat (ceník, historie, LKQ, práce) sdílejí makra v `_pridat_makra.html`:

- pod menu začíná hledání nebo obsah. Nadpis je k dispozici čtečce obrazovky (`pridat.skryty_nadpis`, #269),
- vlevo v tomto pořadí: `.zpet` (Zpět na zakázku, `data-esc`), hlavní akce Vložit vybrané (N), skupiny Odkud,
  Katalog a Výběr (`.nadpis-akci`), Nový materiál / Nová práce, zkratky `.klavesy`,
- volby Odkud a Katalog jsou `.volba`: obrysové, aktivní papírově bílá (`.volba.aktivni`),
- pod tabulkou `.pata-vyberu` s počtem a součtem označených řádků.

Stejně začínají formuláře u zakázky: nová / upravit položku, Upravit zakázku a Vystavit doklad.
Počet položek a částka při vystavení jsou v panelu **Doklad a úhrada**. Sloupce tabulek podle předlohy: ceník prací s MJ,
ceník materiálu vždy se Zaměnitelným dílem, LKQ Kód, Název, Dodací list, Stav, Nákup, Cena bez / s DPH, Množství.

Odkaz s `data-esc` v levém sloupci je cíl klávesy Esc; s `data-hlidat-zmeny` se při neuložených změnách zeptá.

### Seznamy, detaily a ostatní stránky (etapa 4, #264)

- **Seznamy** (Zakázky, Vozidla, Zákazníci, Materiál, Práce, Faktury): vlevo hlavní akce (`data-insert`),
  pak filtry pod nadpisy `.nadpis-akci` (Zobrazit, Katalog, Doklady; volby `.volba`, Rok `.akce-select`,
  i vyřazené `.akce-zaskrtavatko`) a zkratky. Filtry jsou mimo formulář hledání a patří k němu atributem `form=`.
  Hledání zůstává nad tabulkou. Seznamy **nemají hlavu stránky** (Martin ji odebral jako zbytečnou):
  tabulka začíná hned pod menu, počet záznamů je ve stavovém řádku.
- **Detaily** vozidla, zákazníka, faktury a příjmu: nahoře „Zpět na vozidla / zákazníky / faktury / příjem“,
  dole `klavesy_detailu(kam)` s Esc.
- **Příjem vozidel**: tabulka `klik-vybere`, klik řádek vybere, dvojklik nebo Enter otevře příjem. Sloupec
  **Další krok** je jen text (`.pr-krok`). Vlevo „Vybraný řádek · SPZ“ a tlačítko `data-akce-prijmu`, které
  `obnovAkciPrijmu()` v `app.js` přepíná podle `data-akce`, `data-akce-text` a `data-akce-okno` vybraného řádku;
  u konfliktu je místo tlačítka poznámka `data-bez-akce`.
- **Statistiky, Hledání, Správa dat** mají hlavu `hlava_seznamu(nazev, pocet, kontext)` (`.str-hlava` s drobečky,
  `h1` a `.str-kontext`); Rok ve Statistikách je vlevo.

### Tmavý režim, menší obrazovky a tisk (etapa 5, #265)

- Všechny obrazovky návrhu 11 jsou prošlé v tmavém režimu (seznamy, detaily, stránky Přidat, formuláře, Příjem,
  Hledání, okna, potvrzení, nápověda). Popisek pod QR kódem je tmavý, protože QR má vždy bílé pole.
- Do šířky 1500 px (např. 1366×768) se seznamy vejdou vedle levého sloupce bez posouvání do strany:
  užší okraje buněk, záhlaví na dva řádky, štítek „po termínu“ pod datem STK a kratší vozidlo, zákazník,
  model a název (celý text v bublině). U Příjmu vozidel se záhlaví a dlouhý stav zalomí na dva řádky. Na 1920×1080 se nic nemění. Levý sloupec se při nedostatku výšky posouvá.
- Nápověda kláves (?) popisuje tlačítka, jak jsou: Insert na zakázce otevře stránku Přidat z ceníku,
  Esc na zakázce a kartě vrací zpět; „zavře okno“ zůstává jen u skutečných oken.
- Tisk (zakázkový list, faktura, karta vozidla) a PDF faktury jsou stejné jako v `main`;
  liší se jen čitelný název stavu zakázky z #266.

## Barvy (proměnné v `:root[data-theme="light"]`)

| Proměnná | Světlý | Tmavý | Použití |
|---|---|---|---|
| `--akcent` | `#0e5e6f` | `#7fc4d2` | odkazy, aktivní pole, proužek vybraného řádku |
| `--akcent-tmavy` | `#0e3d48` | `#a9dbe5` | hover, aktivní filtr |
| `--akcent-svetly` | `#e1efef` | `#1f3d45` | vybraný řádek, podklad zvýraznění |
| `--hlavni-akce` | `#f0a020` | stejná | oranžová hlavní akce, text na ní `#1f2328` |
| `--lista` | `#0e3d48` | `#0b2d35` | horní lišta a levý sloupec |
| `--lista-text` | `#d3e6e9` | | text tlačítek v liště a sloupci |
| `--lista-smazat` | `#ffc2b8` | | text Smazat v levém sloupci |
| `--plocha` | `#e7e3da` | `#15191b` | pozadí stránky |
| `--povrch` | `#fffdf8` | `#1e2427` | karty, tabulky, pole |
| `--titulek` | `#f4f0e6` | `#263034` | hlavičky tabulek a panelů |
| `--ram` | `#cfc8b8` | | rámečky karet a tabulek |
| `--ramecek-pole` | `#b9b1a0` | | rámečky polí |
| `--text` | `#1f2328` | `#eef2f2` | běžný text |
| `--text-tlumeny` | `#575b62` | `#b4c2c4` | poznámky, stavový řádek |

Barvy stavů zakázek se nemění (viz oddíl „Moderní“ v `app.css`).

## Rozměry

Rozměry zůstávají z vrstvy „Moderní“ (písmo 14 px, řádky tabulek, pole). Mění se jen:

| Prvek | Rozměr |
|---|---|
| Horní lišta | výška ≈ 58 px |
| Sloupec akcí | šířka 170 px, odsazení 18 px / 12 px, mezera 6 px, tlačítko aspoň 38 px vysoké, text vlevo |
| Čára před Smazat | čárkovaná, odsazení 22 px nahoře, 10 px dole |
| Zaoblení | karty a tabulky 2 px, tlačítka a pole 4 px, SPZ 3 px |

## Pravidla čitelnosti

- Text na oranžové je vždy tmavý (`#1f2328`), ne bílý.
- Barevný text jen v tmavém odstínu na papíru, světlé barvy jen jako podklad.
- Vybraný řádek musí být poznat i bez barvy: proto proužek vlevo.
- Ověřuj světlý i tmavý režim. Tmavé barvy patří do `@media screen`.

## Jak změnit

- Barvy: proměnné na začátku oddílu „VZHLED „NÁVRH 11““ v `app.css`.
- Vrátit styl „Moderní“: smazat celý oddíl „NÁVRH 11“. Pořadí tlačítek v makrech a šablonách ale zůstane nové.
- Server po změně CSS restartovat není potřeba (soubor má verzi podle času změny), stačí F5.
