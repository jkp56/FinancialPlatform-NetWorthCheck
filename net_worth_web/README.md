# Net Worth Check webapp

Flask-webvariant van de Net Worth Check app. De webapp gebruikt dezelfde
databasefuncties als de desktopapp.

Passief inkomen staat los van weekdata. Gebruik de pagina `Passief inkomen`
voor rente, dividend en andere inkomsten per ontvangstdatum.

## Lokaal starten

```powershell
python -m pip install -r requirements.txt
python -m flask --app net_worth_web.app:app run --host 127.0.0.1 --port 8080
```

Open daarna:

```text
http://127.0.0.1:8080
```

## Databasepad

Standaard gebruikt de app:

```text
net_worth_app/net_worth.sqlite3
```

Voor Synology/Docker gebruik je een vast pad via:

```text
NET_WORTH_DB_PATH=/data/net_worth.sqlite3
```

## Docker

```powershell
docker compose up -d --build
```

De container luistert op poort `8080` en bewaart de database in `./data`.

Pas in productie `FLASK_SECRET_KEY` aan in `docker-compose.yml`.
