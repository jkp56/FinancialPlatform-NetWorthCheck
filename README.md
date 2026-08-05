# Net Worth Check

Python app voor wekelijkse net-worth tracking met:

- desktopapp in `net_worth_app`
- Flask-webapp in `net_worth_web`
- SQLite database
- Docker/Synology deployment

De webapp gebruikt aparte invoer voor passief inkomen. Rente, dividend en
andere passieve inkomsten voer je in op de pagina `Passief inkomen`; het
dashboard rekent daaruit deze maand, vorige maand, laatste 12 maanden en het
gemiddelde per maand.

## Desktopapp starten

```powershell
python .\net_worth_app\app.py
```

## Webapp lokaal starten

```powershell
python -m pip install -r requirements.txt
python -m flask --app net_worth_web.app:app run --host 127.0.0.1 --port 8080
```

Open daarna:

```text
http://127.0.0.1:8080
```

## Synology

Zie:

```text
net_worth_web/SYNOLOGY.md
```
