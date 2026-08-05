# Release naar Synology

Doel: nieuwe code naar Synology kopiëren zonder de bestaande database met
weekdata te overschrijven.

## Belangrijk

De database op de NAS staat hier:

```text
/volume1/docker/net-worth-check/data/net_worth.sqlite3
```

Deze file niet overschrijven bij een release.

De app-code moet op de NAS hier staan:

```text
/volume1/docker/net-worth-check/app
```

## 1. Bronmap op Windows

Gebruik deze lokale projectmap:

```text
C:\Users\jkpieters\Develop\FinancialPlatform\apps\NetWorthCheck
```

Kopieer vanuit deze map alleen deze bestanden en mappen naar de NAS:

```text
Dockerfile
docker-compose.synology.yml
requirements.txt
net_worth_app
net_worth_web
README.md
DEPLOY_TO_SYNOLOGY.md
```

Niet kopiëren:

```text
net_worth_app\net_worth.sqlite3
data
__pycache__
.venv
```

## 2. Doelmap op de NAS

Kopieer alles naar:

```text
/volume1/docker/net-worth-check/app
```

In File Station is dat meestal:

```text
docker > net-worth-check > app
```

Na kopiëren moet de NAS-map ongeveer zo zijn:

```text
/volume1/docker/net-worth-check/app
  Dockerfile
  docker-compose.synology.yml
  requirements.txt
  README.md
  DEPLOY_TO_SYNOLOGY.md
  net_worth_app/
  net_worth_web/
```

Let op: de mappen mogen niet per ongeluk hier terechtkomen:

```text
/volume1/docker/net-worth-check/net_worth_app
/volume1/docker/net-worth-check/net_worth_web
```

Als dat gebeurt, ziet Docker de nieuwe code niet.

## 3. Backup maken van de database

Log in op de NAS via SSH en maak eerst een backup:

```sh
mkdir -p /volume1/docker/net-worth-check/backups
cp /volume1/docker/net-worth-check/data/net_worth.sqlite3 /volume1/docker/net-worth-check/backups/net_worth_$(date +%Y%m%d_%H%M%S).sqlite3
```

## 4. Controleren dat de nieuwe code op de juiste plek staat

Run op de NAS:

```sh
cd /volume1/docker/net-worth-check/app
ls -lah
ls -lah net_worth_web/templates
grep -R "passive-income" -n net_worth_web
grep -R "Broker/Bank" -n net_worth_web
grep -R "Passief inkomen / maand" -n net_worth_web
```

Goed resultaat:

```text
passive-income wordt gevonden
Broker/Bank wordt gevonden
Passief inkomen / maand wordt niet gevonden
```

## 5. Container opnieuw bouwen

Run op de NAS:

```sh
cd /volume1/docker/net-worth-check/app
sudo docker compose -f docker-compose.synology.yml down
sudo docker compose -f docker-compose.synology.yml build --no-cache
sudo docker compose -f docker-compose.synology.yml up -d --force-recreate
```

De compose-file gebruikt bewust geen vaste `container_name`. Docker Compose
beheert de containernaam zelf, waardoor opnieuw releasen minder snel botst met
oude containers.

Note: als er nog een oude container met de vroegere vaste naam bestaat, ruim die
eenmalig op:

```sh
sudo docker ps -a --filter "name=net-worth-check"
sudo docker rm -f net-worth-check
```

Doe dit alleen voor de container. Verwijder nooit de `data` map.

## 6. Controleren wat in de container staat

Run:

```sh
cd /volume1/docker/net-worth-check/app
sudo docker compose -f docker-compose.synology.yml exec net-worth grep -R "passive-income" -n /app/net_worth_web
sudo docker compose -f docker-compose.synology.yml exec net-worth grep -R "Broker/Bank" -n /app/net_worth_web
sudo docker compose -f docker-compose.synology.yml exec net-worth grep -R "Passief inkomen / maand" -n /app/net_worth_web
```

Goed resultaat:

```text
passive-income wordt gevonden
Broker/Bank wordt gevonden
Passief inkomen / maand wordt niet gevonden
```

## 7. Controleren dat weekdata behouden is

Run:

```sh
cd /volume1/docker/net-worth-check/app
sudo docker compose -f docker-compose.synology.yml exec net-worth python -c "import sqlite3; c=sqlite3.connect('/data/net_worth.sqlite3'); print(c.execute('select count(*) from weekly_data').fetchone())"
```

Bij twee ingevoerde weken verwacht je:

```text
(2,)
```

Of een hoger getal als je inmiddels meer weken hebt ingevoerd.

## 8. Browser controleren

Open:

```text
http://192.168.2.16:8080
```

Controleer:

- De navigatie bevat `Passief inkomen`.
- `Weekly Data` bevat geen veld `Passief inkomen / maand` meer.
- Je bestaande weken zijn nog zichtbaar.
- De pagina `Passief inkomen` opent en toont de nieuwe invoer.
- De knop `Broker/Bank beheren` staat op de pagina `Passief inkomen`.
- De standaard Broker/Bank keuzes zijn aanwezig: Trade Republic Jan, Trade
  Republic Monika, BUX, Gold Republic, ING Sparen, Ayvens Sparen en
  Reservering (NN).

## 9. Als de oude versie nog zichtbaar is

Controleer eerst of de code niet per ongeluk naast `app` staat:

```sh
ls -lah /volume1/docker/net-worth-check
ls -lah /volume1/docker/net-worth-check/app
```

Als je nieuwe mappen naast `app` ziet, kopieer ze dan naar `app`:

```sh
cd /volume1/docker/net-worth-check
cp -r net_worth_app app/
cp -r net_worth_web app/
cp Dockerfile app/
cp requirements.txt app/
cp docker-compose.synology.yml app/
```

Daarna opnieuw bouwen:

```sh
cd /volume1/docker/net-worth-check/app
sudo docker compose -f docker-compose.synology.yml down
sudo docker compose -f docker-compose.synology.yml build --no-cache
sudo docker compose -f docker-compose.synology.yml up -d --force-recreate
```

## 10. Wat je nooit moet verwijderen tijdens release

Niet verwijderen:

```text
/volume1/docker/net-worth-check/data
```

Niet overschrijven:

```text
/volume1/docker/net-worth-check/data/net_worth.sqlite3
```
