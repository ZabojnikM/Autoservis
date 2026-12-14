# Autoservis

[![Testy](https://github.com/ZabojnikM/Autoservis/actions/workflows/testy.yml/badge.svg?branch=main)](https://github.com/ZabojnikM/Autoservis/actions/workflows/testy.yml)

Jednoduchý a lehký software pro správu malého autoservisu – příjem zakázek, databáze vozidel a zákazníků, ceník a sklad.
Plán vývoje a stav jednotlivých kroků: [PLAN.md](PLAN.md).
Pokyny pro AI agenty: [AGENTS.md](AGENTS.md), předání projektu do OpenBotu: [docs/OPENBOT.md](docs/OPENBOT.md).

**Technologie:** Python 3.12, FastAPI, SQLite, Jinja2 + HTMX, Pico.css + vlastní desktopový styl (`app.css`).

> ⚠️ Ostrý provoz běží na linuxovém serveru (služba systemd `autoservis`, port 8001) s **ostrými daty**.
> Vývoj a zkoušení probíhá na testovací instanci (port 8002) nad kopií databáze. Aktualizace se instalují
> tlačítkem v Nastavení (aplikace před instalací sama zazálohuje databázi).

## Instalace a spuštění (Linux)

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8001
```

V ostrém provozu běží aplikace jako služba systemd (šablona `nastroje/autoservis.service`, postup
v `nastroje/server-CLAUDE.md`). Spuštění nad jinou databází (např. kopií pro zkoušení) – proměnná `AUTOSERVIS_DB`:

```bash
AUTOSERVIS_DB=data/autoservis-kopie.db .venv/bin/python -m uvicorn app.main:app --port 8002
```

`requirements.txt` připíná přesné verze všech knihoven pro běh, včetně závislostí dalších knihoven. Používá ho
i aktualizace z Nastavení. Při záměrné změně verze obnov odpovídající závislosti v čistém prostředí, spusť testy
a ověř běh na 8002. Změněné knihovny uveď v poznámkách k vydání.

## Zástupce na ploše (pracovní počítače)

Aplikace se na pracovních počítačích neinstaluje – běží na serveru a otevírá se v prohlížeči. Aby vypadala jako
samostatný program (vlastní okno bez adresního řádku, ikona na ploše a v nabídce Start), stačí na každém počítači
jednou spustit `nastroje\zastupce-autoservis.bat` (dvojklik) a zadat adresu serveru, např. `http://server:8001`.
Skript použije Chrome (případně Edge) v režimu `--app` a stáhne ikonu ze serveru. Zástupce jde kdykoli smazat.

Nejjednodušší je stáhnout instalátor přímo z aplikace: **Nastavení → Aplikace v samostatném okně (Windows)**.
Stáhne se jediný soubor `Autoservis-zastupce.bat` s už vyplněnou adresou serveru – stačí ho spustit dvojklikem.

Bez dotazu na adresu:

```powershell
powershell -ExecutionPolicy Bypass -File nastroje\zastupce-autoservis.ps1 -Adresa http://server:8001
```

## Ovládání (desktopový vzhled jako starý systém)

- **Menu** je vodorovně nahoře, **tlačítka akcí** ve sloupci vlevo (na mobilu řádkem nad obsahem). Ve sloupci je vždy nahoře **Zpět** (nebo Zrušit), pod ním hlavní a další akce. Pokud je ve sloupci **Smazat**, najdete ho dole. Přehled kláves je pod **otazníkem** v horní liště.
- **Tmavý režim** zapnete ikonou měsíce vedle Nápovědy. Sluncem přepnete zpět. Volbu si pamatuje každý prohlížeč zvlášť. Tisk zůstává světlý.
- **Nastavení → Doplnit údaje vozidel z registru** načte u všech vozidel s VIN kód motoru, stav v registru a platnost STK (na pozadí, asi 22 vozidel za minutu, s průběhem a přehledem). Vozidlo mimo provoz má místo STK šedě svůj stav.
- **Datum** se píše do obyčejného pole jako `20.11.2026` (bez kalendáře). Stačí i zkráceně: `20.11.` = letošní rok, `20.11.26` nebo `20112026`. Po opuštění pole se datum doplní celé, neplatné datum aplikace odmítne.
- **Seznamy**: jedním **kliknutím** na řádek záznam otevřete (Ctrl+klik = nová karta), stejně i u zakázek ve vyhledávání.
  Vlevo je hlavní akce (Nová …), filtry (Všechny / Otevřené, Rok, Katalog, i vyřazené, Doklady) (Návrh 11, #264). Tabulka začíná hned pod menu, počet záznamů je ve stavovém řádku dole.
  Klik na **hlavičku sloupce** seřadí (znovu = opačně), hledání filtruje **při psaní**, zobrazí se 100 řádků
  a další přes **Načíst další / Načíst vše** ve stavovém řádku. Text se řadí podle české abecedy. V ceníku prací je stavový řádek nad tabulkou.
- Formuláře ze seznamů a karet (nová zakázka, vozidlo, zákazník, materiál, práce, úprava řádku ceníku,
  akce v Příjmu, PIN) se otevírají jako **stránka** (Návrh 11, #268).
  **Zrušit** vlevo nahoře i **Esc** vrátí tam, odkud jste formulář otevřeli (při neuložených změnách se zeptá).
  Uložení úprav vrátí také zpět; úprava materiálu nebo práce vrátí do seznamu se stejným hledáním a uložený řádek
  zvýrazní. Nová zakázka po uložení otevře zakázku, nové vozidlo kartu vozidla. V detailu **otevřené zakázky**
  tlačítko **Nová zakázka** není. V detailu otevřené zakázky jsou vlevo skupiny **Materiál**, **Práce**, **Zakázka** a **Uzavřít zakázku**.
- Z **detailu zakázky** se vše otevírá jako **stránka** (Návrh 11, #263): přidání materiálu a práce, úprava položky,
  Upravit zakázku a vystavení dokladu. Pod menu začíná rovnou formulář nebo seznam položek (#269).
  Vlevo nahoře je **Zrušit** / **Zpět na zakázku**, **Esc** dělá totéž i z pole
  (při neuložených změnách ve formuláři se zeptá). Po uložení se vrátíte na **stejnou zakázku** a nahoře se ukáže
  hláška („Přidáno: Olejový filtr (1 ks)“, „Vystaven doklad …“). Okénka zůstávají jen pro potvrzení a nápovědu.
- Ve formulářích **Enter přejde na další pole**, **Tab / Shift+Tab** další a předchozí pole, **Ctrl+Enter uloží**
  a vrátí zpět, **Esc** = Zrušit, šipky ←/→ jen posouvají kurzor v poli, Insert nic nedělá. Ve víceřádkovém popisu je Enter nový řádek (Tab = další pole).
- Stránka **Přidat materiál z ceníku** po otevření ukáže **30 nejpoužívanějších dílů** (sloupec Použito). Při hledání je přesná shoda kódu nahoře, pak díly podle počtu použití. Pod čarou „Méně používané díly“ jsou díly použité 1–2× a nepoužité. Ceník materiálu, ceník prací, historie vozidla a dodací listy LKQ mají sjednocené řádky a hledání.
- Při přidávání materiálu nebo práce ze zakázky připojí **Načíst další** pod tabulkou další položky vybraného ceníku. Hledání, označení i zadané množství se zachovají.
- Na stránce **Přidat materiál z ceníku** Enter v hledání **vloží díl**, když se text přesně shoduje s jeho kódem (velikost písmen a mezery nevadí). Jinak otevře **Nový materiál** s kódem z hledání. Řádek vybraný šipkami vloží Enter jako dřív.
- V mřížce položek **Delete** odebere vybraný řádek (s potvrzením).
- **Zpět** i **Esc** vrací na stránku, ze které jste detail otevřeli. Při návratu do seznamu zůstane
  hledání, řazení, filtry i vybraný řádek, pokud je ve výsledcích. Při návratu na kartu zůstane její záložka.
- Na kartě **Vozidlo** jsou zakázky, práce a materiál pod údaji o vozidle a majiteli.
- V **Nové zakázce** a při úpravě jsou vedle sebe stejně vysoké panely **Vozidlo**, **Zakázka** a **Zákazník**.
  Technické údaje i údaje pro fakturaci jsou rovnou vidět. Z výběru v databázi vrací **Esc** kurzor do původního pole.
- V **Novém zákazníkovi** i při úpravě zákazníka jsou adresa a fakturační údaje rovnou vidět.
  Volná čísla dokladů, seznam dílů chybějících při importu a přehledy záloh se také zobrazují přímo na stránce (#274).
- Při **přidávání materiálu** má každý zdroj vlastní výběr. Při přepnutí si zapamatuje položky i množství.
  Před odchodem z náhledu nahraného souboru LKQ se aplikace zeptá. Zaškrtávátko v záhlaví mění jen aktuálně zobrazené řádky.
- Nad seznamem **Vozidla**, **Materiál** a **Práce** lze zobrazit další sloupce. Nastavení si pamatuje prohlížeč.
- V **Nastavení** vedou odkazy na čtyři sekce. Uložit nastavení zapisuje běžné volby. Zálohy, aktualizace, registr
  a správa katalogů mají samostatná tlačítka. Potvrzovací okno má ve výběru jako první **Zrušit**.
- **Ovládání šipkami** (#185), když se nepíše do pole a není otevřené okno:
  - **Seznamy** (Zakázky, Vozidla, Zákazníci, Materiál, Práce, Faktury, Příjem): **↑/↓** vybere řádek (po otevření
    je vybraný první), **Enter** ho otevře, **←/→** přejde na sousední záložku hlavního menu
    (Zakázky → Vozidla → Zákazníci → Materiál → Práce → Faktury → Příjem vozidel a zase Zakázky),
    **Insert** a **Ctrl+N** = nový záznam (u Faktur a Příjmu nic). **Home** / **End** první a poslední řádek,
    **Page Up** / **Page Down** o deset řádků. Psaní písmen a číslic skočí do hledání; z hledání **↓** zpět do seznamu, **Esc** ven.
  - **Detail zakázky** má vlevo skupiny **Přidat materiál** (jen **Z ceníku** a **Nový materiál**), **Přidat práci**
    a **Stav zakázky**. Historie vozidla a dodací listy LKQ se přepínají vlevo ve skupině **Odkud** na stránce
    přidání materiálu (#267). V záhlaví zakázky je štítek stavu.
    **↑/↓** projde materiál i práci, **Enter** otevře úpravu položky, **Insert** otevře stránku
    Přidat z ceníku pro oddíl vybraného řádku (bez výběru materiál), **Ctrl+←/→** změní množství o 1 a řádek zůstane vybraný,
    takže to jde opakovat (pod 1 jen ručně),
    **Delete** položku odebere. **Home** / **End** a **Page Up** / **Page Down** platí i tady.
    **Esc** vrátí na seznam zakázek. Když je kurzor v poli, první Esc z pole vyskočí a další vrátí na seznam.
    Otevřené okno (potvrzení) Esc nejdřív zavře.
  - **Karta vozidla a zákazníka**: **Esc** stejně vrátí na seznam vozidel nebo zákazníků. Vlevo nahoře je
    **Zpět na vozidla** / **Zpět na zákazníky**; stejně **Zpět na faktury** na detailu faktury a **Zpět na příjem**
    na detailu příjmu, kde Esc také vrací zpět. Z **Hledání** vrátí Esc na předchozí stránku (#264).
  - **Příjem vozidel** (#264): **klik** řádek **vybere**, **dvojklik** nebo **Enter** otevře podrobnosti příjmu,
    **↑/↓** mění výběr. Vlevo je „Vybraný řádek · SPZ“ a tlačítko podle řádku (**Nová zakázka**,
    **Otevřít zakázku** nebo **Založit vozidlo**). U konfliktu SPZ / VIN se zobrazí upozornění.
    **Nová zakázka** otevře předvyplněný formulář s vybraným vozidlem a stavem tachometru.
    Sloupec **Další krok** říká, co tlačítko udělá. **Insert** tu nic nedělá.
  - **Tisk na kartě vozidla** otevře samostatný list A4 s podrobnostmi vozidla a vybranou záložkou historie.
  - **F1** nebo **otazník** v horní liště otevře okno s klávesami právě otevřené obrazovky. **Esc** ho zavře
    a šipky zase ovládají seznam.
  - **Seznamy** mají jednolité pozadí s jemnými linkami. Aktivní řádek je podbarvený a má pruh vlevo.
    Při výběru více položek zůstávají zaškrtnuté řádky odlišené i po přesunu výběru na jiný řádek.
  - V detailu zakázky jsou pod **Zpět** skupiny **Zakázka**, **Položky** a **Uzavřít zakázku**.
    Pod **Položky** tlačítka **Materiál** a **Práce** otevřou výběr, kde lze založit i novou položku.
  - **Stránky Přidat do zakázky** (Z ceníku materiálu i prací, Z historie, Z dodacího listu LKQ; #263) mají stejné
    rozložení: vlevo **Zpět na zakázku**, **Vložit vybrané (N)**, skupina **Odkud** (Ceník / Historie vozidla /
    Dodací listy LKQ, jen u materiálu), **Katalog** (je-li jich víc), **Výběr** (Vybrat vše / Zrušit výběr),
    **Nový materiál** / **Nová práce** a zkratky. Pod tabulkou je počet a součet označených řádků.
    Klávesy:
    - **↑/↓** vybere řádek (i z hledání; nad prvním řádkem zpět do hledání),
    - **Mezerník** řádek označí nebo odznačí (v hledání píše mezeru),
    - **Enter** vloží všechno označené; když není nic označené, vloží řádek pod kurzorem,
    - **dvojklik** vloží jen ten řádek,
    - **←/→** ubere / přidá kus vybranému řádku (pod 1 jen ručně; v poli hledání posouvá kurzor),
    - **Tab / Shift+Tab** přepne katalog (jen když je jich víc); označené řádky zůstanou označené,
    - psaní písmen a číslic skočí do hledání,
    - **Esc** vrátí na zakázku (i z pole hledání).
    Označené řádky zůstanou označené i po novém hledání. Díl z historie se vloží za aktuální cenu z ceníku,
    díl mimo ceník za cenu ze starší zakázky. Ikona vedle kódu ho zkopíruje do schránky.
    Ceník prací má sloupec **MJ**, ceník materiálu vždy sloupec **Zaměnitelný díl**. U **dodacích listů LKQ** jsou
    sloupce Kód, Název, Dodací list, Stav, Nákup, Cena bez / s DPH a **Množství předvyplněné z dodacího listu**
    (dá se upravit krokovačem nebo ←/→); součet dole počítá s prodejní cenou bez DPH.
- Chyba ve formuláři přesune kurzor na pole, kterého se týká, a zvýrazní ho.
- Mazání, storno a zavření okna s neuloženými změnami se ptá v **okně aplikace** (výchozí volba je bezpečná „Ne“);
  po uložení se vpravo dole krátce ukáže hláška („Vozidlo uloženo.“ apod.), chyba červeně.
- Když něco smazat nejde (zakázka s položkami nebo doklady, vozidlo se zakázkami…), tlačítko je zašedlé a důvod je napsaný pod ním.
- Po spuštění se otevře **seznam zakázek**.

## Testy

```bash
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q
```

GitHub spouští testy při návrhu změny do `main`, při zápisu do `main` i po odeslání značky `v*`.
Kontroluje také, že se do veřejných souborů nedostaly IP adresy, a ověřuje tvorbu PDF.

## Struktura projektu

```
app/
  main.py        # vstupní bod FastAPI, obsluha chyb
  config.py      # nastavení (cesta k databázi, …)
  db.py          # připojení k SQLite, vytvoření tabulek
  models/        # datové modely: Zakaznik, Vozidlo, Zakazka
  services/      # business logika – sdílená pro web, MCP a importy
    zakazky.py   #   příjem vozidla, číslování RRRR-0001, stavy
    vozidla.py   #   SPZ/VIN (normalizace, duplicity), historie
    zakaznici.py
    hledani.py   #   globální hledání
    cenik.py     #   ceník práce a materiálu
    polozky.py   #   položky zakázky, součty a DPH
    nastaveni.py #   DPH, údaje servisu, číselné řady
    faktury.py   #   faktury, vyúčtování, QR platba
  web/           # stránky po oblastech (zakazky.py, vozidla.py, zakaznici.py, prijem.py, cenik.py, faktury.py,
                 #   nastaveni.py, společné pomůcky spolecne.py; routes.py je spojí), templates/ (Jinja2 + HTMX),
                 #   static/app.css a static/app.js (ovládání: okna, klávesnice, kopírování)
  api/           # REST endpointy (později)
  mcp_server/    # MCP server (fáze 6)
  importers/     # stary_system.py – import z exportu starého systému; další importy (fáze 7)
nastroje/        # stary_system_export.py – export ze starého systému přes ODBC (jen čtení)
data/            # autoservis.db (ostrá data), autoservis-import.db (kopie), backups/, stary-system-export/
tests/
```

## Co aplikace umí (fáze 1)

- **Nová zakázka** (`+ Nová zakázka`) – rozložení jako okno Zakázka ve starém systému:
  vlevo **Zákazník**, uprostřed **Zakázka** (označení, datum a čas přijetí, plánované ukončení, km, palivo),
  vpravo **Vozidlo** (SPZ, typ, VIN, rok, kód motoru, objem, výkon, palivo, olej, barva, č. motoru, STK).
  Tlačítko **Načti** u VIN doplní údaje z Registru silničních vozidel (API klíč v Nastavení).
  Po zadání SPZ a Enteru (Tab) se známé vozidlo vyplní i s majitelem. **Vybrat** otevře okno databáze
  (u vozidla nejdřív vozidla vybraného zákazníka), **Nový** panel vyprázdní. Údaje v panelech jdou přímo
  upravit – **OK** uloží zakázku a změny se zapíšou i k zákazníkovi a vozidlu (zaškrtnutím
  *Uložit jako nového zákazníka* vznikne nový). Prázdný panel zákazníka = zakázka bez zákazníka.
  Enter přechází na další pole.
- **Úprava zakázky** je stejné okno jako nová zakázka – jde změnit i vozidlo (jiná SPZ / Vybrat) a datum přijetí
  (jen dokud k zakázce není platný doklad). **Formulář vozidla** má stejný panel Zákazník (Firma + Vybrat / Nový).
  Zákazníka jde kdykoli doplnit, změnit nebo odebrat (prázdný panel = bez zákazníka); vozidlu bez zákazníka
  se zákazník zakázky přiřadí automaticky.

- **Seznam zakázek** se řadí podle čísla od nejnovější – nejnovější zakázka nahoře (#210); jinak řadit jde kliknutím na záhlaví sloupce.
- **Zakázky**: číslování `RRRR-0001`, stav jen **Otevřená** / **Zavřená** (#266). Vystavení faktury nebo vyúčtování zakázku zavře, smazání dokladu ji znovu otevře.
  V jedné liště jsou zleva **Nová zakázka**, přepínač **Všechny** / **Otevřené**, hledání a výběr roku (#213).
  Výchozí jsou otevřené zakázky, výběr roku platí pro obě volby.
  **Zavřít bez dokladu** (v detailu, s potvrzením) zavře zakázku bez faktury (např. záruka) a označí ji „bez dokladu“;
  **Znovu otevřít** ji vrátí k úpravám. Staré stavy Přijato / V opravě / Předáno se při startu převedou na otevřenou, Uzavřeno na zavřenou
  (předtím záloha `data/backups/pred-migraci-*.db`). API a MCP filtrují `stav=otevrene` / `zavrene`. Seznam zakázek i faktur se otevře na aktuální rok, volba „všechny roky“
  ukáže i starší. Termín dokončení (po termínu červeně), tisk zakázkového listu (tlačítko Tisk).
- **Vozidla** a **Zákazníci**: seznam, hledání, detail, úpravy, historie zakázek.
- **Hledání** je přímo v seznamech a cenících. Každé pole hledá jen v právě otevřeném seznamu.

## Ceník a položky zakázky (fáze 2a)

- **Ceník** (`/cenik` materiál, `/prace` práce): cena bez DPH (lze zadat i s DPH), sazba DPH.
  Každá položka má vlastní pevnou cenu za jednotku (normohodiny se nepoužívají).
- **Na zakázce** se položky přidávají hledáním v ceníku, nebo ručně (volitelně „uložit i do ceníku“);
  cena je vždy povinná.
- Součty: práce, materiál, základ a **DPH po sazbách** (počítá se ze součtu základů), celkem k úhradě.
- **Nastavení** (`/nastaveni`): vlevo se přepíná mezi stránkami **Servis a doklady**, **Propojení**,
  **Zálohy a aktualizace** a **Správa a zabezpečení**. Uložení formuláře ponechá otevřenou stejnou stránku.
- Řádek zakázky je kopie ceníku – pozdější změna ceníku už vystavené zakázky nemění.
- **Skrýt sklad** (#150): *Nastavení → Katalogy materiálu → Skrýt / Zobrazit*. Skrytý sklad se nenabízí na kartě
  Materiál ani při přidávání materiálu do zakázky (seznam, hledání, přesný kód, Z historie). Staré zakázky a doklady
  se nemění, Správa dat ho vidí dál (přesun dílů). Výchozí katalog skrýt nejde.
- **Import LKQ** (Materiál i zakázka, #8, #199): dodací list LKQ jako **CSV** z e-shopu, nebo jeho **PDF**. Z PDF se
  načte jen dodané zboží (oddíl „Zatím nedodané zboží“ se přeskočí); nákup = „Vaše cena/ks bez DPH“, prodej =
  „Běžná cena/ks bez DPH“, DPH 21 %. Díly se spárují s ceníkem podle kódu, nové se založí, v zakázce se vloží zaškrtnuté.
  V náhledu souboru z nabídky Materiál lze hledat podle kódu nebo názvu. Zaškrtávátko v záhlaví označí nebo odznačí
  zobrazené řádky. Pod tabulkou je počet vybraných položek a jejich hodnota bez DPH.
- **API LKQ** (#246, *Nastavení → LKQ*: klíč a tajemství aplikace z vývojářského portálu LKQ, číslo zákazníka a pobočka;
  klíč a tajemství se po uložení nezobrazují, **Ověřit spojení** je vyzkouší). Z LKQ se jen čte:
  - **Import LKQ** zobrazí položky z posledních 30 dodacích listů uložených v Autoservisu. Hledání podle kódu
    (i bez mezer a teček) a názvu je nad tabulkou. Tlačítko **Zkontrolovat nové** vlevo stáhne jen chybějící listy
    (poprvé posledních 30). **Importovat** uloží označené díly do zobrazeného cílového katalogu. Tlačítko
    **Vložit vybrané** při otevření ze zakázky přidá díly i do této zakázky (s číslem listu).
    Cena za kus = cena řádku / množství, prodej = doporučená cena LKQ v době stažení (když ji LKQ neuvádí, zůstane
    cena z ceníku). Vrácené zboží a řádky bez kódu se nenabízejí. Importovaná položka je šedě **už načteno**.
  - karta materiálu (#254) má dva stejně široké bloky **Díl** (kód, název, zaměnitelný díl, katalog, jednotka, DPH)
    a **Ceny** (Nákup nad Prodejem, bez i s DPH), pod nimi **Poznámku** přes celou šířku. V tabulce cen jsou řádky
    **LKQ** Nákup a Prodej (jen ke čtení) se skladem (pobočka i celkem) a časem načtení. **Načíst** se zeptá LKQ podle
    přesného kódu (např. `UFI 25.011.00`), **Převzít** vyplní Nákup i Prodej, uloží se až *Uložit*. Ruční položka
    zakázky má stejnou kartu; při „jen do zakázky“ ukazuje jen Prodej.
  - podle originálního čísla ani náhrad LKQ nehledá; výpadek se zapíše do Záznamu událostí.
- **Množství a cena za kus bez DPH** se mění přímo v řádku zakázky (Enter nebo opuštění pole uloží, #163).
  Ručně změněná cena platí jen pro tento řádek, ceník se nemění; když se liší od ceníku, je pod ní šedě
  „ceník …“. Tlačítko *Upravit* u položky z ceníku dál upravuje kartu ceníku (i s cenou v ceníku).
- Peníze se ukládají přesně (desetinná čísla jako text, žádné zaokrouhlovací chyby float).
- **Správa dat** (#132): samostatná záložka v horním menu pro hromadné úpravy skladu a databáze. Běžně je
  skrytá, zapíná se v *Nastavení → Správa dat*. Vypnutá záložka se nezobrazuje a její stránky nejdou otevřít.
- **Statistiky** (#160): záložka s výkonem servisu po měsících a za rok – počet zakázek, materiál (prodej, nákup
  a výdělek), práce a hodiny, celkem a srovnání s předchozím rokem (u běžného roku za stejné období). Počítá se
  z uzavřených zakázek podle data uzavření. Výdělek na materiálu je odhad podle dnešní nákupní ceny v ceníku.
  Běžně je skrytá, zapíná se v *Nastavení → Statistiky*.
- **Sloučit díly** (*Správa dat → Sloučit díly*, #130): stejný díl vedený pod více kódy („2501100“, „25.011.00“)
  se sloučí do jedné karty s novým kódem (např. `UFI 25.011.00`), názvem a cenou.
  - Návrh skupin vznikne sám podle čísla dílu bez mezer, teček, pomlček a předpony výrobce. Díly s úplně jiným
    číslem jde sloučit ručně přes hledání.
  - Ostatní karty se nesmažou, jen vyřadí (s poznámkou, kam byly sloučeny). Staré kódy s jiným číslem dílu se
    zapíšou do „Zaměnitelný díl“, ať je hledání najde.
  - Ve starých zakázkách se přepíše kód a řádky se napojí na ponechanou kartu: historie vozidla ukáže jeden díl
    s novým kódem a vložení z historie vezme novou cenu. **Ceny v zakázkách a vystavené doklady se nemění.**
  - Hromadně: *Stáhnout návrh (CSV)* → v Excelu upravit sloupce Ponechat, Sloučit, Nový kód, Nový název,
    Nová cena → *Nahrát seznam (CSV)* → náhled → *Sloučit vybrané skupiny*. Do skupiny jde přidat i jinou kartu
    řádkem se stejným číslem skupiny a jejím ID.
  - Před každým sloučením se databáze zazálohuje do `data/backups` (`pred-sloucenim-…db`, posledních 10).
- **Import do skladu** (*Správa dat → Import do skladu*, #134): seznam dílů od dodavatele (dodací list LKQ, nebo
  tabulka CSV se sloupci Kód, Název, Prodej / MOC / Cena a nepovinně Nákup) se nahraje do zvoleného nebo nového
  skladu (katalogu, výchozí název „Nový sklad“).
  - Ke každému dílu se dohledají staré karty se stejným číslem bez předpony výrobce, teček a mezer
    (`UFI 25.011.00` ↔ `25.011.00`, `2501100`). V náhledu je jde odškrtnout nebo dopsat další starý kód.
  - Import založí kartu v cílovém skladu (existující se stejným kódem dostane nové ceny) a staré karty do ní
    sloučí stejně jako Sloučit díly. Ceny v zakázkách a vystavené doklady se nemění. Před importem záloha.
  - Díl bez prodejní ceny se nezaloží (v náhledu je označený).
  - Režim *jen nové / jen aktualizace cen / obojí*, párování *podle čísla dílu* (se sloučením starých karet) nebo
    *jen podle přesného kódu*, volitelně vyřadit díly skladu, které v souboru nejsou (#137). Čte i sloupec DPH,
    takže jde nahrát zpět vlastní export.
- **Díly a hromadné úpravy** (*Správa dat → Díly*, #136): tabulka dílů napříč sklady s filtrem (sklad, text, výrobce
  podle předpony, aktivní / vyřazené, použití, nepoužité od data, cena od–do, marže pod %, problém) a řazením
  kliknutím na záhlaví. Akce běží nad zaškrtnutými díly nebo nad všemi podle filtru, vždy přes náhled
  (stará → nová hodnota, přeskočené s důvodem), potvrzení a zálohu:
  - **Export do CSV** s volbou sloupců (jde nahrát zpět Importem do skladu).
  - **Změna cen** (#138): prodej / nákup ± %, prodej podle nákupu a marže, sazba DPH; zaokrouhlení na haléře,
    koruny nebo nahoru na …9 Kč. Ceny ve starých zakázkách se nemění.
  - **Přesun a kopie do jiného skladu** (#139): při stejném kódu v cílovém skladu přeskočit, přepsat ceny, nebo
    (u přesunu) sloučit do cílové karty. Zakázky zůstávají napojené.
  - **Vyřadit, obnovit, trvale smazat** (#140) – smazat jde jen díl, který nikdy nebyl v zakázce.
  - **Úprava kódů a názvů** (#142): doplnit předponu výrobce, sjednotit zápis kódu, hledat a nahradit. Nový kód se
    propíše do starých zakázek, kolize kódu ve skladu se v náhledu přeskočí.
  - Marže = (prodej − nákup) / prodej.
- **Sklady** (#140): počty dílů a smazání celého skladu – nepoužité díly se smažou, použité se přesunou
  do zvoleného skladu (stejný kód = sloučí se), volitelně se vyřadí.
- **Kontroly ceníku** (#141): duplicity, prodej pod nákupem, nulové ceny, bez nákupní ceny, podezřelé kódy, díly bez
  kódu a řádky zakázek bez vazby na ceník (napojit podle kódu, ceny se nemění).
- **Přehledy** (#143): díly bez pohybu, marže podle skladu a výrobce, nejpoužívanější díly.
- **Deník úprav** (#136): každá hromadná úprava se zapíše s názvem zálohy, ze které jde stav vrátit
  (*Nastavení → Zálohy databáze*).

## Faktury a vyúčtování (fáze 3)

1. Nejdřív v **Nastavení** vyplňte údaje servisu (název, IČO, adresa, DIČ), číslo účtu a číselné řady.
   **Bez údajů servisu nejde vystavit fakturu**, bez čísla účtu jen s platbou hotově (vyúčtování jde i bez nich).
2. Na zakázce s položkami v části **Uzavřít** vybrat **Faktura** nebo **Vyúčtování** → zkontrolovat data, odběratele a u faktury způsob platby → vystavit.
   Zakázka se tím uzavře a rovnou se otevře vystavený doklad. Doklad je kopie – už se nemění. Variabilní symbol = číslice z čísla dokladu,
   u vyúčtování s 9 na začátku (FV20260001 → 20260001, VY20260001 → 920260001).
3. V detailu dokladu **Tisk** otevře tisk a **Otevřít PDF** zobrazí hotové PDF v nové záložce.
   QR kód obsahuje celkovou částku dokladu. U faktury je dostupný při platbě převodem s účtem servisu,
   u vyúčtování s nastaveným účtem pro vyúčtování.
4. Při chybě doklad smažte, opravte zakázku a vystavte jej znovu. Volné číslo lze vybrat při ruční opravě čísla na formuláři.

### Výstupní doklady

Aplikace tiskne jen tyto doklady:

- **Zakázkový list** (A4) – detail zakázky → **Zakázkový list** (otevře se v nové kartě rovnou s tiskem);
  bez položek má prázdné řádky pro ruční zápis, vždy podpisy pro příjem a předání vozidla
- **Odběratel a vozidlo dokladu** (#208) – v okně vystavení jsou předvyplněné ze zakázky a jdou změnit jen pro doklad (zakázka zůstává): odběratel přes **Vybrat** / **Nový**, vozidlo přes SPZ, **Vybrat** (vozidla odběratele nahoře) nebo **Bez vozidla**. Ručně vyplněný odběratel se při vystavení uloží jako nový zákazník (se stejným IČO se použije existující). Doklad je na kartě vybraného zákazníka; stav tachometru jen u vozidla zakázky. Faktura jde vystavit i ze zakázky bez zákazníka;
- **Faktura – daňový doklad** – placená převodem (účet + QR) nebo hotově; tlačítko **Otevřít PDF** v detailu otevře doklad `<číslo>.pdf` ze stejné šablony jako tisk v nové záložce; uložit jde ikonou stahování v prohlížeči PDF nebo Ctrl+S (#189, #193 – Chrome přes http přímé stažení blokuje); částka k úhradě se zaokrouhlí na celé koruny (vypnout jde v Nastavení → Doklady);
  **vyžaduje zákazníka** na zakázce
- **Vyúčtování zakázky** – jde i **bez zákazníka** (odběratel nepovinný); QR platba z účtu pro vyúčtování v Nastavení,
  bez něj se vyúčtování vystaví bez QR kódu a bez upozornění (#256)

## Zabezpečení (#219, #220)

- **PIN pro Nastavení:** ozubené kolo (Nastavení) otevře stránku pro PIN (Enter odemkne, Esc zpět); bez PINu se do Nastavení (údaje servisu,
  zálohy a jejich stažení, aktualizace, klíče pro boty, registr) nedostanete ani přímou adresou. Ostatní práce
  (zakázky, doklady, mazání, Statistiky, Správa dat) PIN nepotřebuje.
  - Při prvním kliknutí na Nastavení aplikace vyzve k vytvoření PINu (4–12 číslic, 2× zadat).
  - Okno: Enter = potvrdit, Esc = zavřít. Odemčení platí **30 minut** od poslední práce v Nastavení (na daném
    prohlížeči), tlačítko **Zamknout** v Nastavení zamkne hned. PIN jde změnit v Nastavení → PIN pro Nastavení.
  - Po **5 chybných pokusech** se zadávání na 5 minut zablokuje; pokusy jsou v Deníku úprav.
  - **Zapomenutý PIN** zruší správce na serveru: `.venv/bin/python -m app.nastroje.pin --zrusit`; aplikace pak
    vyzve k vytvoření nového. PIN se ukládá jen jako otisk.
  - REST API a MCP (boty Luigi, Skladník) PIN nepotřebují – mají vlastní klíče.
- **Ochrana proti podvrženým požadavkům:** akce, které mění data, aplikace provede jen ze své vlastní stránky
  (kontrola hlavičky `Origin` / `Referer` proti adrese serveru). Pokus z cizí webové stránky skončí hláškou
  „Požadavek nepřišel z Autoservisu“ a nic se nezmění. Funguje přes jakoukoli adresu serveru.

## Záznam událostí (#225)

Aplikace zapisuje, co se v ní děje, do souboru `logs/autoservis.log` vedle databáze (např. `data/logs/`); soubor se sám
promazává (10 souborů po 1 MB). *Nastavení → Záznam událostí* ukáže posledních 200 záznamů (nejnovější nahoře,
filtr **Jen chyby**) a tlačítko **Stáhnout**. Zapisuje se start a vypnutí (verze), neošetřené chyby s výpisem, zálohy
a obnova, aktualizace a vrácení verze, změny databáze při startu, výpadky Registru vozidel / ARES / LKQ, volání REST API
a MCP (jen název klíče a nástroj), chybný PIN a odmítnuté požadavky z cizích stránek. **Osobní údaje, obsah dokladů,
klíče ani PIN se nezapisují** (z výpisů chyb databáze se vynechávají hodnoty).

## API a MCP pro boty (#145–#148)

*Nastavení → API pro boty*: zapnutí (výchozí vypnuto) a klíče pro boty v OpenBotu. Každý klíč má oprávnění
**sklad**, **zakázky**, **vozidla a příjem** a / nebo **příjem vozidel**. Klíč se ukáže jen při vytvoření (v databázi je jen otisk),
zrušit jde kdykoli.

- **REST API** `/api/v1` (hlavička `Authorization: Bearer <klíč>`, odpovědi JSON, ceny bez DPH jako text):
  - sklad: `GET sklad/dily` (filtr jako ve Správě dat + `kod_regex`), `sklad/dily/{id}`, `sklad/sklady`,
    `sklad/kontroly`, `sklad/prehledy`, `sklad/duplicity`; zápis `POST sklad/akce/nahled` → `sklad/akce/provest`
    a `sklad/sloucit/nahled` → `sklad/sloucit/provest`,
  - zakázky: `GET zakazky`, `zakazky/{id}`, `zakazky/radky` (kód i bez teček, bez vazby, podle karty); zápis
    `POST zakazky/radky/nahled` → `zakazky/radky/provest` (kód, název, napojení na kartu; množství a cena jen
    v otevřené zakázce), `POST zakazky/{id}/polozky` (díl z ceníku do otevřené zakázky),
  - vozidla a příjem: `GET/POST vozidla`, `GET/PATCH vozidla/{id}`, totéž pro `zakaznici`, `POST prijem`.
- Hromadný zápis je **dvoukrokový**: náhled vrátí plán a `otisk`, provedení projde jen se stejným otiskem (data se
  mezitím nezměnila). Před zápisem záloha, každý zápis v **Deníku úprav** s názvem klíče.
- **MCP server** na `/mcp/` (streamable HTTP, stejný klíč v hlavičce) nabízí stejné funkce jako nástroje pro boty
  (`hledej_dily`, `nahled_hromadne_akce`, `proved_hromadnou_akci`, `hledej_radky_zakazek`, `prijem_zakazky`…).
- **LKQ pro boty (#258):** klíč s oprávněním **Příjem vozidel** nebo **Sklad** smí přes MCP jen číst z LKQ
  (přihlášení k LKQ zůstává v Nastavení, bot ho nevidí):
  - `lkq_ceny` – podle přesných kódů LKQ (např. `UFI 25.011.00`, nejvýš 100) nákup a doporučený prodej bez i s DPH
    a sklad na pobočce i celkem; neznámé kódy vrátí zvlášť,
  - `lkq_dodaci_listy` – nejdřív stáhne nové dodací listy (jako **Zkontrolovat nové**), pak vrátí listy s položkami
    za posledních `dni` dní (1 = dnes) a umí hledat v názvu (bez ohledu na diakritiku) i kódu; když LKQ neodpovídá,
    vrátí dříve stažené listy s upozorněním. Do zakázek ani ceníku nic nezapisuje.
- **Příjem vozidel (#216):** záložku Příjem vozidel plní Luigi (přijímací technik v OpenBotu) přes MCP s oprávněním
  **Příjem vozidel**. Technik posílá jen přečtené údaje (`uloz_prijem`: SPZ, VIN, km, nejistá pole; `id` při doplnění),
  zbytek udělá Autoservis:
  - VIN opraví (bez mezer a pomlček, O/Q → 0, I → 1 – tato písmena ve VIN nikdy nejsou) a zkontroluje 17 znaků,
  - příjem se stejnou SPZ / VIN z posledních 24 hodin doplní, nový nezaloží; jiná SPZ je vždy jiné auto,
  - vozidlo najde v databázi (chybějící VIN doplní z ní), u nového auta načte údaje z Registru vozidel
    (klíč registru je v Nastavení),
  - vrátí stav (hotovo, nové auto, chybí VIN, neplatný VIN, VIN není v registru, VIN nesedí, SPZ nesedí, konflikt, registr
    nedostupný) s dalším krokem pro technika; stav čekající na doplnění ukáže záložka u VIN.
  Dále `prijmy`, `smaz_prijem` a ke čtení `hledej_vozidla`, `vozidlo_detail`. Drží se **posledních 30** příjmů, fotky
  se neukládají. Vozidla, zákazníky ani zakázky tento klíč měnit nemůže. Oprava VIN (O/Q → 0, I → 1) platí i pro
  vozidla ve formuláři.
- Přeformátování kódu podle vzoru (`UFI ##.###.##`) je i ve Správě dat → Díly → Úprava kódů.
- **Vzor kódu** ve filtru Správy dat → Díly (a `kod_vzor` v API / MCP, #151): zástupné znaky jako v Excelu a Accessu –
  `*` cokoli, `?` jeden znak, `#` číslice, `[abc]` / `[a-c]` výběr, `[!abc]` mimo výběr, ostatní znaky doslova; platí na
  celý kód (`30 ## ####`, `UFI 30.*`). Předpona jde napsat (např. `30`). Tlačítko **Nápověda k hledání** otevře návod.

## Import ze starého systému

Postup, stav a otevřená rozhodnutí: [IMPORT_STARY_SYSTEM.md](docs/archiv/IMPORT_STARY_SYSTEM.md) (archiv, převod je hotový). Export běží přes ODBC ovladač 602SQL
**jen ke čtení nad kopií** databáze (DSN `AutoservisTest`); do originální databáze starého systému se nikdy nezapisuje.
Zatím naimportován testovací vzorek 50 zakázek (záznamy mají poznámku „Importováno ze starého systému“).

## Aktualizace databáze

Při spuštění se do existující databáze automaticky doplní nové tabulky i sloupce – data zůstanou.
Před aktualizací programu přesto doporučujeme zálohu (zkopírovat `data/autoservis.db`).

## Zálohy databáze

> **Databáze běží v režimu WAL (#228):** vedle `autoservis.db` jsou soubory `autoservis.db-wal` a `autoservis.db-shm`.
> Patří k databázi – **nemažte je a databázi za běhu aplikace nekopírujte prostým kopírováním souboru**
> (použijte Zálohovat teď nebo SQLite backup). Zálohy samy jsou vždy jeden soubor `.db` v běžném režimu.
> Souběžný zápis (uživatel, boty, záloha) počká na uvolnění až 15 s, než ohlásí chybu.

*Nastavení → Zálohy databáze* (#76):

- **Denní záloha** se dělá automaticky na serveru do `data/backups` (`denni-…db`), uchovává se posledních 14.
- **Týdenní záloha** se ukládá do složky zadané v Nastavení, typicky na sdílený disk připojený k serveru.
  Uchovávají se poslední 3 (`autoservis-tydenni-…db`). Prázdná složka týdenní zálohy vypne.
  Ve složce musí být prázdný soubor `.autoservis-cil-zaloh`. Bez něj se do složky nezapisuje, takže při
  nepřipojeném sdíleném disku záloha neskončí v prázdném přípojném bodu na lokálním disku.
  Zálohy se nešifrují – cílové sdílení musí být soukromé.
- Prázdná databáze (bez zakázek a zákazníků, typicky nová instalace) se automaticky nezálohuje, aby
  nevytlačila dobré zálohy. Po nové instalaci stačí zadat složku a obnovit zálohu (#83).
- **Zálohovat teď** udělá ruční zálohu (`rucni-…db`), ta se sama nemaže. Zálohy na serveru jdou stáhnout.
- Každá záloha je konzistentní kopie přes SQLite backup a před uložením se kontroluje (`integrity_check`).
  Aplikace maže jen své staré denní a týdenní zálohy, zálohy před aktualizací ani jiné soubory ve složce nemaže.
- Plánovač běží uvnitř aplikace a každých 10 minut ověří, zda je záloha na řadě. Na vývojovém počítači
  ho jde vypnout proměnnou `AUTOSERVIS_AUTOZALOHY=0`.
- **Červené upozornění v horní liště** se ukáže, pokud záloha selhala, denní záloha je starší než dva dny
  nebo týdenní než deset dní. U týdenní zálohy musí být nastavená cílová složka. Podrobnosti jsou po najetí
  na upozornění a v Nastavení. Kliknutí dál vede na úvodní stránku (#226).
- **Ověřit teď** zkontroluje obnovu nejnovější týdenní zálohy, bez nastavené složky použije nejnovější denní.
  Aplikace to dělá také každý týden. Zálohu otevře a připraví pro aktuální verzi na dočasné kopii,
  porovná počty zakázek, vozidel, zákazníků a dokladů a výsledek uloží do Nastavení a Záznamu událostí.
  Pokud ověření selže nebo je u nastavené týdenní složky starší než deset dní, ukáže se upozornění v liště (#227).

### Obnova ze zálohy

U každé zálohy v *Nastavení → Zálohy databáze* je tlačítko **Obnovit** (zálohy na serveru i týdenní ve složce, #77):

1. Záloha se zkontroluje (je to neporušená databáze Autoservisu). Záloha ze sdílené složky se nejdřív zkopíruje na server.
2. Současný stav se uloží do zálohy `pred-obnovou-…db`, ta se sama nemaže. Obnovu tak jde vrátit obnovením této zálohy.
3. Databáze se přepíše obsahem zálohy za běhu aplikace a starší záloha dostane nové sloupce (stejně jako při startu).

Změny provedené po čase zálohy se obnovou ztratí, proto aplikace před obnovou žádá potvrzení.

**Ruční obnova, když aplikace nenaběhne:**

1. Aplikaci zastavte (služba `autoservis` – správce serveru).
2. Poškozenou databázi přejmenujte, například `data/autoservis.db` → `data/autoservis-poskozena-RRRRMMDD.db`
   (i soubory `-wal` a `-shm`, pokud vedle ní jsou). Nic nemažte.
3. Vybranou zálohu (`data/backups/…db` nebo týdenní ze sdílené složky) zkopírujte jako `data/autoservis.db`.
4. Kontrola: `python -c "import sqlite3; print(sqlite3.connect('data/autoservis.db').execute('pragma integrity_check').fetchone()[0])"`
   musí vypsat `ok`.
5. Aplikaci spusťte. Při startu sama doplní chybějící sloupce. Na serveru je potřeba dodržet práva souboru (vlastník
   účtu služby, 0600).

## Verze a vydání

Číslování `MAJOR.MINOR.OPRAVA` (`1.0.0` = úplný přechod ze starého systému, hotový):
nová funkce / větší změna = další MINOR (1.4.0 → 1.5.0), jen oprava vydané verze = OPRAVA (1.4.0 → 1.4.1).
Ostrý provoz instaluje **jen vydané verze**, ověřené na testovací instanci 8002 (`AUTOSERVIS_AKTUALIZACE=vydani`, viz `nastroje/server-CLAUDE.md`),
běžné commity do `main` se na něj nedostanou.

Vydání nové verze (ve vývojovém klonu, testy musí procházet):
1. zvýšit `APP_VERSION` v `app/config.py` a commitnout („Verze X.Y.Z“),
2. odeslat commit do `main` a počkat na zelené testy GitHub Actions pro tento commit,
3. `git tag -a vX.Y.Z -m "Verze X.Y.Z"` a `git push origin vX.Y.Z`, potom zkontrolovat běh testů značky,
4. GitHub Release ze značky se seznamem změn (uzavřená issues od minulé verze a změněné knihovny):
   `gh release create vX.Y.Z --title "Verze X.Y.Z" --notes-file poznamky.md`,
5. na serveru Nastavení → Aktualizace aplikace → Zkontrolovat aktualizace → Nainstalovat.
   Aplikace se pak sama ukončí a správce služeb ji spustí s novým kódem. Když ukončení blokuje otevřené spojení
   (např. MCP klient), aplikace ho po 5 s vynutí a po dalších 10 s se ukončí natvrdo (#252).

V Nastavení → Aktualizace aplikace je vidět také verze databáze. Volba **Vrátit jen program** ponechá současné
záznamy a objeví se, pokud je databáze slučitelná s předchozím programem. Po převodu stavů zakázek ve 2.0.0
se při návratu na 1.10.0 použije **Vrátit program i databázi**. Aplikace obnoví zálohu pořízenou těsně před
aktualizací. Záznamy přidané nebo změněné od té doby zůstanou v samostatné záloze `pred-obnovou-…`.
Volba obnovy je dostupná, když je záloha před aktualizací čitelná a patří ke správné verzi.

Seznam vydání: https://github.com/ZabojnikM/Autoservis/releases

Pico.css a HTMX jsou součástí aplikace v `app/web/static/vendor` včetně licencí. Běžné obrazovky jejich
načtením nevyžadují internet. Při aktualizaci těchto knihoven vyměňte soubory i verze v jejich názvech.
