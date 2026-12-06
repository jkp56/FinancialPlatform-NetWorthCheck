# Net Worth Check verhuizen naar de Ubuntu-NUC

Deze procedure houdt de Synology-versie intact totdat de NUC-versie volledig is
gecontroleerd. De tweede webapp gebruikt hostpoort `8020`; Crypto Admin blijft op
`8010`.

## Inhoud: welke stappen wanneer

Kies eerst je situatie en volg dan alleen de stappen in die rij, in de aangegeven
volgorde. Lees altijd eerst
[Belangrijk: controleer steeds op welke computer je werkt](#belangrijk-controleer-steeds-op-welke-computer-je-werkt).

| Situatie | Stappen (in volgorde) |
|---|---|
| **Code-update uitrollen** (normaal geval, bijv. nieuwe dashboardfunctie) | [12](#12-latere-code-update) |
| **Containers draaien nog onder projectnaam `deploy`** (eenmalig, vóór de eerstvolgende update) | [Compose-projecten scheiden](#eenmalig-compose-projecten-scheiden-op-de-nuc) → daarna [12](#12-latere-code-update) |
| **Eerste installatie op de NUC** (verhuizing vanaf de Synology) | [2](#2-vooraf-controleren) → [3](#3-eenmalig-mappen-op-de-nuc-maken) → [4](#4-productieconfiguratie-maken) → [5](#5-applicatiecode-vanaf-windows-uploaden) → [6](#6-eerste-testkopie-van-de-synology-database-maken) → [7](#7-container-op-de-nuc-bouwen-en-starten) → [8](#8-vanuit-windows-testen) → [9](#9-gedrag-tijdens-de-testperiode) → [10](#10-definitieve-omschakeling) |
| **Status, logs of herstart** | [11](#11-dagelijks-beheer) |
| **Er gaat iets mis** | [13](#13-veelvoorkomende-problemen) |

Overzicht van alle onderdelen:

| Onderdeel | Waarvoor | Wanneer |
|---|---|---|
| [Eenmalig: Compose-projecten scheiden](#eenmalig-compose-projecten-scheiden-op-de-nuc) | Containers van Crypto Admin en Net Worth Check onder eigen projectnaam zetten | Eenmalig, alleen als `docker inspect` nog projectnaam `deploy` toont |
| [1. Vaste locaties](#1-vaste-locaties) | Naslag: paden, poorten, SSH-alias | Bij twijfel over een pad |
| [Belangrijk: op welke computer](#belangrijk-controleer-steeds-op-welke-computer-je-werkt) | Windows, Synology en NUC uit elkaar houden | Altijd |
| [2. Vooraf controleren](#2-vooraf-controleren) | Docker, Compose en vrije poort `8020` controleren | Eerste installatie |
| [3. Mappen maken](#3-eenmalig-mappen-op-de-nuc-maken) | App-, data-, config- en back-upmappen aanmaken | Eerste installatie |
| [4. Productieconfiguratie](#4-productieconfiguratie-maken) | `/etc/apps/net-worth-check.env` met sleutel en wachtwoord | Eerste installatie |
| [5. Code uploaden](#5-applicatiecode-vanaf-windows-uploaden) | Code via `copy-to-nuc.ps1` naar de NUC (zonder database) | Eerste installatie |
| [6. Testkopie database](#6-eerste-testkopie-van-de-synology-database-maken) | Kopie van de Synology-database op de NUC zetten | Eerste installatie |
| [7. Bouwen en starten](#7-container-op-de-nuc-bouwen-en-starten) | Container bouwen met `install-ubuntu.sh` en healthcheck | Eerste installatie |
| [8. Testen vanuit Windows](#8-vanuit-windows-testen) | SSH-tunnel, functionele controles, herstart- en reboottest | Eerste installatie |
| [9. Testperiode](#9-gedrag-tijdens-de-testperiode) | Afspraken: Synology blijft bron voor echte invoer | Tijdens het testen |
| [10. Definitieve omschakeling](#10-definitieve-omschakeling) | Definitieve databasekopie, NUC wordt de enige bron | Eenmalig, na geslaagde tests |
| [11. Dagelijks beheer](#11-dagelijks-beheer) | Status, logs, herstart | Wanneer nodig |
| [12. Latere code-update](#12-latere-code-update) | Nieuwe code uploaden, databaseback-up, opnieuw bouwen | Bij elke codewijziging |
| [13. Problemen](#13-veelvoorkomende-problemen) | Poort bezet, containernaam bestaat, lege of niet-schrijfbare database | Bij fouten |

## Eenmalig: Compose-projecten scheiden op de NUC

Elke app heeft een vaste projectnaam in `deploy/compose.yaml`: `crypto-admin`
en `net-worth-check`. De containernamen, poorten en datamappen blijven gelijk.
De installatiescripts en normale Compose-commando's nemen deze naam automatisch over.

Bij bestaande containers met projectnaam `deploy` moet eerst de migratie hieronder
worden uitgevoerd, voordat je weer een normale deployment doet. Alleen de nieuwe
Compose-bestanden overzetten kan anders een conflict met bestaande containernamen geven.

1. Zet de gewijzigde Compose-bestanden van beide apps op de NUC en zet ook
   `CryptoAdmin/deploy/migrate-compose-projects.sh` over.
2. Log in met `ssh intelnuc` en voer uit:

```bash
sudo bash /opt/apps/crypto-admin/app/deploy/migrate-compose-projects.sh
```

Het script controleert eerst beide configuraties en migreert de apps één voor één.
Per app stopt het de container, maakt een gecontroleerde kopie van de volledige
SQLite-datamap in `/opt/apps/<app>/backups/compose-project-<tijdstip>/data`,
en bewaart de configuratie en containergegevens in dezelfde afgeschermde back-upmap.
Containergegevens kunnen instellingen bevatten; deel deze back-ups niet openbaar.
Daarna maakt het de container opnieuw aan met dezelfde image en datakoppeling,
controleert de projectnaam en healthcheck, en verwijdert pas dan de oude container.
Bij een fout na het stoppen start het de oude container weer. Die behoudt projectnaam
`deploy`; los de fout op en voer hetzelfde script opnieuw uit. Reeds gemigreerde,
gezonde apps worden overgeslagen. Iedere app is tijdens de migratie kort onbereikbaar.

Gebruik geen `--remove-orphans` of gezamenlijke `down` tijdens deze overgang.
Het oude netwerk `deploy_default` blijft behouden; verwijderen is niet nodig.
Controleer na afloop:

```bash
docker inspect crypto-admin net-worth-check --format '{{.Name}}: project={{index .Config.Labels "com.docker.compose.project"}}, status={{.State.Health.Status}}'
curl --fail http://127.0.0.1:8010/healthz
curl --fail http://127.0.0.1:8020/healthz
```

## 1. Vaste locaties

| Onderdeel | Waarde |
|---|---|
| Windows-project | `C:\Users\jkpieters\Develop\FinancialPlatform\apps\NetWorthCheck` |
| SSH-alias NUC | `intelnuc` |
| NUC-gebruiker | `jkpieters` |
| App op NUC | `/opt/apps/net-worth-check/app` |
| Data op NUC | `/opt/apps/net-worth-check/data` |
| Database op NUC | `/opt/apps/net-worth-check/data/net_worth.sqlite3` |
| Configuratie op NUC | `/etc/apps/net-worth-check.env` |
| Compose-bestand | `/opt/apps/net-worth-check/app/deploy/compose.yaml` |
| NUC-hostpoort | `127.0.0.1:8020` |
| Containerpoort | `8080` |

## Belangrijk: controleer steeds op welke computer je werkt

In deze handleiding worden drie verschillende omgevingen gebruikt:

| Omgeving | Herkenbare prompt | Gebruiker |
|---|---|---|
| Windows | `PS C:\...>` | Windows-gebruiker |
| Synology | `dutchnomad@My-4-bay:...$` | `dutchnomad` |
| Ubuntu-NUC | `jkpieters@intelnuc:...$` | `jkpieters` |

Commando's met paden onder `/volume1/` horen uitsluitend op de Synology.
Commando's met paden onder `/opt/apps/` horen uitsluitend op de NUC. Voer een
NUC-commando dus nooit uit bij de prompt `dutchnomad@My-4-bay`.

Ga vanuit een SSH-sessie terug naar Windows met:

```bash
exit
```

Log daarna vanaf Windows in op de NUC met:

```powershell
ssh intelnuc
```

Gebruik bij `sudo` op de NUC het wachtwoord van gebruiker `jkpieters`. Tijdens
het invoeren van een Linux-wachtwoord verschijnen geen tekens; dat is normaal.

## 2. Vooraf controleren

Controleer vanaf Windows:

```powershell
ssh intelnuc
```

Controleer op de NUC dat Docker en Compose beschikbaar zijn en dat poort `8020`
vrij is:

```bash
sudo docker --version
sudo docker compose version
sudo ss -ltnp | grep ':8020' || true
sudo docker ps --format 'table {{.Names}}\t{{.Status}}\t{{.Ports}}'
```

Poort `8010` van Crypto Admin blijft onaangeroerd.

## 3. Eenmalig mappen op de NUC maken

Voer op de NUC uit:

```bash
sudo install -d -m 0755 /opt/apps
sudo install -d -m 0755 -o jkpieters -g jkpieters /opt/apps/net-worth-check
sudo install -d -m 0755 -o jkpieters -g jkpieters /opt/apps/net-worth-check/app
sudo install -d -m 0750 /opt/apps/net-worth-check/data
sudo chown 10001:10001 /opt/apps/net-worth-check/data
sudo install -d -m 0755 /etc/apps
install -d -m 0700 /home/jkpieters/backups/net-worth-check
```

## 4. Productieconfiguratie maken

Genereer op de NUC eerst een nieuwe Flask-sleutel:

```bash
openssl rand -hex 32
```

Kies ook een nieuw, sterk wachtwoord. Hergebruik niet het wachtwoord uit de oude
Compose-bestanden. Maak daarna:

```bash
sudo nano /etc/apps/net-worth-check.env
```

Inhoud:

```text
FLASK_SECRET_KEY=PLAK_HIER_DE_NIEUWE_RANDOM_SLEUTEL
NET_WORTH_AUTH_USERNAME=jkpieters
NET_WORTH_AUTH_PASSWORD=KIES_HIER_EEN_NIEUW_STERK_WACHTWOORD
```

Beveilig en controleer het bestand:

```bash
sudo chown root:root /etc/apps/net-worth-check.env
sudo chmod 600 /etc/apps/net-worth-check.env
sudo stat -c '%A %U:%G %n' /etc/apps/net-worth-check.env
```

## 5. Applicatiecode vanaf Windows uploaden

Voer in Windows PowerShell uit:

```powershell
cd C:\Users\jkpieters\Develop\FinancialPlatform\apps\NetWorthCheck
.\deploy\copy-to-nuc.ps1
```

Het script sluit alle SQLite-bestanden uit. De productiedatabase wordt dus niet
per ongeluk vervangen door de lokale database.

Controleer op de NUC:

```bash
ls -la /opt/apps/net-worth-check/app
ls -la /opt/apps/net-worth-check/app/deploy
```

## 6. Eerste testkopie van de Synology-database maken

De Synology-app blijft bestaan. Stop hem alleen kort om een consistente kopie te
maken. De huidige Synology-containernaam is `app-net-worth-1`.

Log in op de Synology:

```powershell
ssh dutchnomad@192.168.2.16
```

Voer op de Synology uit:

```bash
sudo docker stop app-net-worth-1
sudo cp /volume1/docker/net-worth-check/data/net_worth.sqlite3 \
  /volume1/homes/dutchnomad/net_worth-nuc-test.sqlite3
sudo chown dutchnomad:users \
  /volume1/homes/dutchnomad/net_worth-nuc-test.sqlite3
sudo docker start app-net-worth-1
sudo docker ps --filter name=app-net-worth-1
```

Sluit daarna de Synology-SSH-sessie af:

```bash
exit
```

Controleer dat de prompt weer met `PS C:\...>` begint. Download vervolgens de
kopie naar Windows. Synology DSM ondersteunt op deze installatie niet het
standaard SFTP-protocol van recente `scp`-versies; gebruik daarom `-O` om het
oude SCP-protocol af te dwingen:

```powershell
cd $HOME\Downloads
scp -O dutchnomad@192.168.2.16:/volume1/homes/dutchnomad/net_worth-nuc-test.sqlite3 .
Get-Item .\net_worth-nuc-test.sqlite3
```

Geeft ook `scp -O` een fout, download het bestand dan via Synology File Station
uit `homes/dutchnomad/net_worth-nuc-test.sqlite3`.

Upload hem vanaf Windows naar de home-directory op de NUC:

```powershell
scp .\net_worth-nuc-test.sqlite3 intelnuc:/home/jkpieters/
```

Log daarna vanaf Windows in op de NUC:

```powershell
ssh intelnuc
```

Controleer dat de prompt met `jkpieters@intelnuc` begint. Plaats hem vervolgens
op de NUC in de datamap:

```bash
sudo install -m 0600 \
  /home/jkpieters/net_worth-nuc-test.sqlite3 \
  /opt/apps/net-worth-check/data/net_worth.sqlite3
sudo chown 10001:10001 \
  /opt/apps/net-worth-check/data/net_worth.sqlite3
rm /home/jkpieters/net_worth-nuc-test.sqlite3
sudo stat -c '%A %u:%g %s %n' \
  /opt/apps/net-worth-check/data/net_worth.sqlite3
```

Verwijder na controle ook de tijdelijke kopieën uit Downloads en uit de
home-directory op de Synology. Verwijder nooit de database uit de Synology
datamap.

## 7. Container op de NUC bouwen en starten

Voer op de NUC uit:

```bash
cd /opt/apps/net-worth-check/app
sudo bash deploy/install-ubuntu.sh
```

Controleer:

```bash
sudo docker compose \
  -f /opt/apps/net-worth-check/app/deploy/compose.yaml \
  ps
sudo docker compose \
  -f /opt/apps/net-worth-check/app/deploy/compose.yaml \
  logs --tail=100
curl --fail http://127.0.0.1:8020/healthz
```

De healthcheck hoort `ok` terug te geven en de container hoort na korte tijd
`healthy` te zijn.

## 8. Vanuit Windows testen

Open een apart PowerShell-venster:

```powershell
ssh -N -L 8020:127.0.0.1:8020 intelnuc
```

Laat dit venster open en bezoek:

```text
http://127.0.0.1:8020
```

Controleer minimaal:

1. inloggen met de nieuwe gebruikersnaam en het nieuwe wachtwoord;
2. dezelfde weken en bedragen als op de Synology;
3. dashboard, weekselectie en drilldown;
4. openstaande rekeningen;
5. passief inkomen en maandfilter;
6. Assets, Liabilities, Broker/Bank en Fondsen;
7. toevoegen, wijzigen en verwijderen met een tijdelijke testregel;
8. container herstarten en controleren dat de testregel blijft bestaan;
9. NUC herstarten en controleren dat de container automatisch terugkomt.

Herstarttest:

```bash
sudo docker compose \
  -f /opt/apps/net-worth-check/app/deploy/compose.yaml \
  restart
curl --fail http://127.0.0.1:8020/healthz
```

Reboottest:

```bash
sudo reboot
```

Maak na de reboot opnieuw de SSH-tunnel en controleer de app.

## 9. Gedrag tijdens de testperiode

De eerste databasekopie is een momentopname. Wijzigingen op de Synology komen
niet automatisch op de NUC terecht en omgekeerd. Gebruik tijdens het testen de
Synology als enige bron voor echte invoer. Gebruik op de NUC alleen tijdelijke
testregels die bij de definitieve kopie mogen verdwijnen.

## 10. Definitieve omschakeling

Voer deze stap pas uit nadat alle controles op de NUC zijn geslaagd.

1. Stop echte invoer op beide systemen.
2. Stop de NUC-container:

```bash
sudo docker compose \
  -f /opt/apps/net-worth-check/app/deploy/compose.yaml \
  down
```

3. Maak op dezelfde manier als in stap 6 een nieuwe, definitieve kopie van de
   Synology-database. Noem die bijvoorbeeld `net_worth-final.sqlite3`.
4. Start de Synology-container na de kopie weer, maar voer daar niets meer in.
5. Maak op de NUC eerst een back-up van de testdatabase:

```bash
sudo install -m 0600 \
  /opt/apps/net-worth-check/data/net_worth.sqlite3 \
  /home/jkpieters/backups/net-worth-check/net_worth-test.sqlite3
sudo chown jkpieters:jkpieters \
  /home/jkpieters/backups/net-worth-check/net_worth-test.sqlite3
```

6. Download de definitieve kopie vanaf de Synology met `scp -O` (of File
   Station) en upload hem via Windows naar `/home/jkpieters/` op de NUC.
7. Installeer hem op de NUC:

```bash
sudo install -m 0600 \
  /home/jkpieters/net_worth-final.sqlite3 \
  /opt/apps/net-worth-check/data/net_worth.sqlite3
sudo chown 10001:10001 \
  /opt/apps/net-worth-check/data/net_worth.sqlite3
rm /home/jkpieters/net_worth-final.sqlite3
```

8. Start en controleer:

```bash
sudo docker compose \
  -f /opt/apps/net-worth-check/app/deploy/compose.yaml \
  up -d
curl --fail http://127.0.0.1:8020/healthz
sudo docker compose \
  -f /opt/apps/net-worth-check/app/deploy/compose.yaml \
  logs --tail=100
```

Vanaf dit moment is de NUC de enige plek waar nieuwe gegevens worden ingevoerd.
Laat de Synology-installatie en database voorlopig intact als terugvalmogelijkheid.
Om dubbele invoer te voorkomen kan de Synology-container na de definitieve
controle worden gestopt, maar verwijder hem en zijn datamap nog niet.

## 11. Dagelijks beheer

Status:

```bash
sudo docker compose \
  -f /opt/apps/net-worth-check/app/deploy/compose.yaml \
  ps
```

Logs:

```bash
sudo docker compose \
  -f /opt/apps/net-worth-check/app/deploy/compose.yaml \
  logs --tail=100
```

Herstart:

```bash
sudo docker compose \
  -f /opt/apps/net-worth-check/app/deploy/compose.yaml \
  restart
```

## 12. Latere code-update

Hoog vóór de deploy het versienummer in `VERSION` op en commit dat samen met de
wijziging (bijv. `1.1.0` → `1.2.0` voor een nieuwe functie, `1.1.1` voor een
fix). Het script schrijft zelf een `BUILD_INFO` met de git-commit en het
tijdstip; bij niet-gecommitte wijzigingen krijgt de commit het achtervoegsel
`-dirty`. De versie staat daarna rechtsboven in de app.

Vanaf Windows:

```powershell
cd C:\Users\jkpieters\Develop\FinancialPlatform\apps\NetWorthCheck
.\deploy\copy-to-nuc.ps1
```

Maak daarna op de NUC eerst een databaseback-up en bouw opnieuw:

```bash
compose_file=/opt/apps/net-worth-check/app/deploy/compose.yaml
database=/opt/apps/net-worth-check/data/net_worth.sqlite3
backup="$HOME/backups/net-worth-check/net_worth-$(date +%Y%m%d-%H%M%S).sqlite3"

sudo docker compose -f "$compose_file" stop
sudo install -m 0600 "$database" "$backup"
sudo chown jkpieters:jkpieters "$backup"
sudo docker compose -f "$compose_file" up -d --build
curl --fail http://127.0.0.1:8020/healthz
curl --fail http://127.0.0.1:8020/version
sudo docker compose -f "$compose_file" ps
```

`/version` hoort het nieuwe versienummer en de gedeployde commit te tonen.

## 13. Veelvoorkomende problemen

Poort bezet:

```bash
sudo ss -ltnp | grep ':8020'
sudo docker ps --format 'table {{.Names}}\t{{.Ports}}'
```

Containernaam bestaat al:

```bash
sudo docker ps -a --filter name='^/net-worth-check$'
```

Verwijder alleen een aantoonbaar oude, niet meer gebruikte container:

```bash
sudo docker rm -f net-worth-check
```

Lege database zichtbaar:

```bash
sudo docker inspect net-worth-check \
  --format '{{range .Mounts}}{{println .Source "->" .Destination}}{{end}}'
sudo ls -la /opt/apps/net-worth-check/data
```

Verwachte mount:

```text
/opt/apps/net-worth-check/data -> /data
```

Database niet schrijfbaar:

```bash
sudo chown -R 10001:10001 /opt/apps/net-worth-check/data
sudo chmod 0750 /opt/apps/net-worth-check/data
sudo chmod 0600 /opt/apps/net-worth-check/data/net_worth.sqlite3
```
