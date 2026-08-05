# Deploy naar Synology NAS

Deze webapp draait het handigst als Docker-container via Synology Container
Manager.

## Voorbereiding op de NAS

Maak op de NAS een map voor de database:

```text
/volume1/docker/net-worth-check/data
```

Zet je projectbestanden op de NAS, bijvoorbeeld in:

```text
/volume1/docker/net-worth-check/app
```

De database staat straks buiten de container in:

```text
/volume1/docker/net-worth-check/data/net_worth.sqlite3
```

Daardoor blijft je data bestaan als je de container opnieuw bouwt of vervangt.

## Belangrijke aanpassingen

Pas in `docker-compose.synology.yml` deze waarden aan:

```yaml
FLASK_SECRET_KEY: vervang-dit-door-een-lange-willekeurige-tekst
NET_WORTH_AUTH_USERNAME: jouw-gebruikersnaam
NET_WORTH_AUTH_PASSWORD: jouw-sterke-wachtwoord
```

Laat deze waarde zo staan:

```yaml
NET_WORTH_DB_PATH: /data/net_worth.sqlite3
```

En controleer dat de volume mapping past bij jouw NAS:

```yaml
/volume1/docker/net-worth-check/data:/data
```

## Deploy via SSH

Log in op de NAS via SSH, ga naar de app-map en start:

```sh
cd /volume1/docker/net-worth-check/app
docker compose -f docker-compose.synology.yml up -d --build
```

Open daarna:

```text
http://<ip-van-je-nas>:8080
```

## Deploy via Container Manager

Gebruik in Container Manager een nieuw project en wijs de map aan waarin
`docker-compose.synology.yml` staat. Kies dat compose-bestand als projectconfig
en start het project.

## Reverse Proxy

Je kunt de app intern houden op poort `8080`, of via Synology Reverse Proxy een
nettere URL maken, bijvoorbeeld:

```text
https://networth.jouwdomein.nl
```

Als je de app buiten je eigen netwerk bereikbaar maakt, gebruik dan HTTPS en een
sterk wachtwoord. Beter nog: alleen via VPN of Tailscale bereikbaar maken.

## Backup

Neem deze map mee in Hyper Backup:

```text
/volume1/docker/net-worth-check/data
```

Dat is de belangrijkste map; daar staat de SQLite database.
