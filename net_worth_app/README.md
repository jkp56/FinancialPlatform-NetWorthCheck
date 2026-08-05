# Net Worth Check app

Lokale Python desktopapp voor wekelijkse net-worth tracking.

## Starten in VS Code

Open een terminal in de projectmap en run:

```powershell
python .\net_worth_app\app.py
```

De app gebruikt alleen standaard Python modules:

- `tkinter` voor de UI
- `sqlite3` voor de lokale database

Er is dus geen `pip install` nodig.

## Nederlandse invoer en weergave

- **Datums:** invoer als `dd-mm-jjjj` (bijv. `17-06-2026`); ook `dd/mm/jjjj` en `dd.mm.jjjj` werken.
- **Bedragen:** duizendtallen met punt, decimalen met komma (bijv. `1.234,56`); tonen als `€ 1.234,56`.
- **Negatieve bedragen:** `-1.234,56`, `(1.234,56)` of `1.234,56-`.
- In de database worden datums intern als `jjjj-mm-dd` opgeslagen; in de app zie je overal de Nederlandse notatie.

## Database

Bij de eerste start wordt automatisch deze database aangemaakt:

```text
net_worth_app/net_worth.sqlite3
```

Tabellen:

- `assets`
- `liabilities`
- `weekly_data`
- `weekly_asset_values`
- `weekly_liability_values`
- `open_bills`

## Workflow

1. Beheer je assetposten op tab `Assets`.
2. Beheer je liabilityposten op tab `Liabilities`.
3. Maak op tab `Weekly Data` een nieuwe week aan. De app neemt de laatst bekende waarden over, zodat je alleen wijzigingen hoeft aan te passen.
4. Bekijk KPI's, trend, aggregatie en drilldown op tab `Dashboard`.

## Weekdata vergrendelen

Opgeslagen weken worden automatisch vergrendeld. Bij het openen van de app mag
je een bestaande week dus wel bekijken, maar niet direct aanpassen. Wil je toch
iets corrigeren, selecteer de week en klik op `Ontgrendel week`. Na `Opslaan
week` wordt de week opnieuw vergrendeld.

Ook verwijderen kan alleen nadat een week is ontgrendeld. Zo voorkom je dat
historische weekdata per ongeluk verandert.

## Openstaande rekeningen

Op tab `Weekly Data` beheer je een lopende lijst openstaande rekeningen met
omschrijving en bedrag. Deze regels blijven bestaan totdat je ze verwijdert.
Je kunt regels toevoegen, wijzigen en verwijderen.

Bij `Opslaan week` telt de app de actuele openstaande rekeningen op en schrijft
dat totaal als snapshot naar de liability `Openstaande rekeningen` van die week.
Daardoor blijft historische weekdata consistent, ook als je later een rekening
wijzigt of verwijdert.

Het totaal is zichtbaar:

- bij de lopende detailregels op `Weekly Data`
- als KPI-kaart op `Dashboard`
- indirect in `Liabilities` en `Net worth`
