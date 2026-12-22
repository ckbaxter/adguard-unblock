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

In der `.env` dazu:

```sh
ALLOWED_HOSTS=unblock.example.org   # Name aus dem Proxy, mehrere durch Komma
TRUSTED_PROXY=192.0.2.10            # Adresse des Proxys, wie die App sie sieht
HOST_BIND=127.0.0.1                 # nur wenn der Proxy auf demselben Host läuft
```

- `ALLOWED_HOSTS`: Anfragen unter anderen Namen beantwortet die App mit 400. Das verhindert, dass eine fremde Webseite per DNS-Rebinding Freigaben auslöst. Ohne Eintrag ist der Schutz aus, im Log steht dann eine Warnung. `/healthz` ist ausgenommen.
- `TRUSTED_PROXY`: Nur von dieser Adresse übernimmt die App `X-Forwarded-For`. Läuft der Proxy als Container im selben Docker-Netz, ist das seine Adresse in diesem Netz (`docker inspect`). Steht hier die falsche Adresse, zeigt die App unter **Nur dieses Gerät** die IP des Proxys.
- `HOST_BIND`: Ohne Eintrag ist Port 5443 auf allen Adressen des Hosts erreichbar, also auch am Proxy vorbei. Mit `127.0.0.1` nur noch lokal. Läuft der Proxy auf einem anderen Rechner, stattdessen die Firewall des Hosts auf ihn beschränken. Im gemeinsamen Docker-Netz (`docker-compose.override.example.yml`) kann der Port ganz entfallen.

## Freigabe auf Zeit

Zur Wahl stehen 1 Stunde, 24 Stunden, dauerhaft oder **Eigene** mit 1 bis 10080 Minuten (7 Tage).

Über einer befristeten Regel steht in den eigenen Filterregeln eine Kommentarzeile:

```text
! adguard-unblock bis 2026-01-31T18:00:00Z seit 2026-01-31T17:00:00Z: @@||shop.example.org^
@@||shop.example.org^
```

Die App prüft alle 30 Sekunden und löscht abgelaufene Paare, nach einem Neustart sofort. Solange sie nicht läuft, bleibt die Freigabe bestehen. Die Zeit ist in UTC angegeben.

- Die beiden Zeilen zusammen lassen. Steht die Regel nicht mehr direkt darunter, gilt sie als dauerhaft.
- Eine schon dauerhaft vorhandene Regel wird nie befristet.
- Geräte merken sich DNS-Antworten kurz, die Sperre greift dort eventuell erst einige Minuten später.

## Nur dieses Gerät

Die Regel bekommt `$client=<IP>`. Die IP steht in der App unter **Nur dieses Gerät**. Damit die Regel greift:

- Die Adresse muss dieselbe sein, unter der das Gerät im Query Log von AdGuard Home erscheint. Fragt das Gerät über den Router oder per IPv6, die App erreicht es aber per IPv4, wirkt die Regel nicht.
- Das Gerät sollte eine feste IP haben (DHCP-Reservierung).
- Der Reverse Proxy muss `X-Forwarded-For` setzen (Standard beim Nginx Proxy Manager). Ohne Proxy zählt die Adresse der Verbindung.
- AdGuard Home möglichst ab 0.107.63.

Meldet die App nach dem Freigeben, dass AdGuard Home die Regel noch nicht geladen hat, und bleibt es dabei, ist meist die AdGuard-Version zu alt.

## Benachrichtigung (ntfy)

In der `.env` die Adresse samt Topic eintragen und den Container neu erstellen (`make deploy`):

```sh
NTFY_URL=http://ntfy.example.org/adguard
NTFY_TOKEN=tk_change-me    # nur bei geschütztem Topic
```

Gemeldet werden Domain, Regel und blockierende Liste, bei Bedarf Gerät und Dauer. Das Ablaufen wird nicht gemeldet. Ein nicht erreichbarer ntfy-Server hält das Freigeben nicht auf, im Log steht dann eine Warnung.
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
Voraussetzungen: Branch `main`, sauberer Arbeitsbaum. Der Tag löst den Image-Build aus und legt danach den GitHub-Release mit dem CHANGELOG-Abschnitt der Version an.

### Abhängigkeits-Release

Gemergte Dependabot-Updates veröffentlicht der Workflow
[`dependency-release.yml`](../.github/workflows/dependency-release.yml) selbst: montags um 17:17 UTC oder per
*Actions → Abhängigkeits-Release → Run workflow* (mit Option für einen Probelauf). Er erhöht die Patch-Version,
ergänzt den CHANGELOG, führt Tests und Starttest aus, taggt und startet den Image-Build samt
GitHub-Release. Stehen unter „Unreleased“ schon Einträge oder wurde seit dem letzten Tag im Image mehr geändert als
Versionen und Basis-Images, tut er nichts und schreibt eine Warnung; dann wie gewohnt mit `make release`.

Neue Versionen schlägt Dependabot erst nach 7 Tagen vor, neue Basis-Images und Sicherheitsupdates sofort.

## Fehlersuche

```sh
docker compose logs adguard-unblock
docker compose exec adguard-unblock python -c 'import os,requests; e=os.environ; print(requests.get(e["ADGUARD_URL"]+"/control/status", auth=(e["ADGUARD_USER"],e["ADGUARD_PASSWORD"]), timeout=10).status_code)'
```

`200` = in Ordnung, `401` = Login in `.env` prüfen, Timeout = AdGuard Home ist vom Container aus nicht erreichbar.

Die Seite zeigt bei Problemen mit AdGuard Home nur einen kurzen Hinweis. Die genaue Ursache steht im Log.

## Gleichzeitige Änderungen in AdGuard Home

AdGuard Home kann die eigenen Filterregeln nur als Ganzes ersetzen. Die App liest sie deshalb direkt vor jedem Schreiben und schreibt sie mit ihrer Änderung zurück. Speichert jemand im selben Moment (innerhalb von etwa einer Sekunde) Regeln in der AdGuard-Oberfläche, kann eine der beiden Änderungen verloren gehen. Im Zweifel die eigenen Filterregeln danach kurz ansehen.
