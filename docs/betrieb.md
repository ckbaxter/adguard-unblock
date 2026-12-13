# Betrieb

Alle Namen und Adressen hier sind Beispiele (`unblock.example.org`, `192.0.2.10`).

## Installation

```sh
git clone https://github.com/ckbaxter/adguard-unblock.git && cd adguard-unblock
cp .env.example .env && chmod 600 .env    # dann ausfüllen
make deploy
```

## Reverse Proxy (Beispiel: Nginx Proxy Manager)

- Domain Names: `unblock.example.org`
- Scheme `http`, Forward Hostname/IP: Docker-Host, Forward Port: `5443`
- SSL: passendes Zertifikat, **Force SSL** aktivieren

Der Proxy muss den `Host`-Header unverändert weitergeben (Standard beim Nginx Proxy Manager) und auf Port 443 laufen, sonst lehnt die App das Freigeben mit 403 ab.
In AdGuard Home unter **Filter > DNS-Umschreibungen** den Namen auf den Proxy zeigen lassen.

## Benachrichtigung (ntfy)

In der `.env` die Adresse samt Topic eintragen und den Container neu erstellen (`make deploy`):

```sh
NTFY_URL=http://ntfy.example.org/adguard
NTFY_TOKEN=tk_change-me    # nur bei geschütztem Topic
```

Gemeldet werden Domain, Regel und blockierende Liste. Ein nicht erreichbarer ntfy-Server hält das Freigeben nicht auf, im Log steht dann eine Warnung.
Bei HTTPS mit eigener Zertifizierungsstelle die CA-Datei in den Container einhängen und `REQUESTS_CA_BUNDLE` auf ihren Pfad setzen.

## Android

1. `https://unblock.example.org` in Chrome öffnen.
2. Menü > **App installieren** (eine Verknüpfung reicht nicht).
3. Auf der Fehlerseite **Teilen** > **Freigeben**.

## iPadOS und iOS (Kurzbefehl)

1. Neuer Kurzbefehl, **Im Share-Sheet anzeigen**, als Eingabe nur **URLs**.
2. Aktion **URL codieren**, Modus *codieren*, Eingabe *Kurzbefehleingabe*.
3. Aktion **URL**: `https://unblock.example.org/?url=` und dahinter das Ergebnis aus Schritt 2.
4. Aktion **URLs öffnen**.

## Update

`make deploy` (Image aus ghcr.io) oder `make deploy-local` (git pull und lokal bauen).

## Release

Änderungen in `CHANGELOG.md` unter `## [Unreleased]` eintragen, dann `make release V=1.1.0`.
Voraussetzungen: Branch `main`, sauberer Arbeitsbaum. Der Tag löst den Image-Build aus.

## Fehlersuche

```sh
docker compose logs adguard-unblock
docker compose exec adguard-unblock python -c 'import os,requests; e=os.environ; print(requests.get(e["ADGUARD_URL"]+"/control/status", auth=(e["ADGUARD_USER"],e["ADGUARD_PASSWORD"]), timeout=10).status_code)'
```

`200` = in Ordnung, `401` = Login in `.env` prüfen, Timeout = AdGuard Home ist vom Container aus nicht erreichbar.
