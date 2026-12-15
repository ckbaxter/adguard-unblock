# Changelog

Alle nennenswerten Änderungen stehen hier. Das Format folgt
[Keep a Changelog](https://keepachangelog.com/de/1.1.0/), die Versionierung
[Semantic Versioning](https://semver.org/lang/de/).

## [Unreleased]

## [1.6.5] - 2026-12-15

### Sicherheit
- Der Container läuft nicht mehr als root, sondern als eigener Nutzer (UID 10001).
- Neue Header `Content-Security-Policy` und `X-Content-Type-Options: nosniff`. Das Skript der Seite liegt dafür in `static/app.js`.
- Fehler von AdGuard Home zeigen auf der Seite nur einen kurzen Hinweis, Details stehen im Log.
- Die GitHub Actions sind auf Commit-SHAs festgelegt.

### Geändert
- Doku: Hinweis zu gleichzeitigen Änderungen der Filterregeln in AdGuard Home.

## [1.6.0] - 2026-12-15

### Sicherheit
- Neue Einstellung `ALLOWED_HOSTS`: Anfragen unter fremden Namen werden abgelehnt (Schutz vor DNS-Rebinding). Ohne Eintrag bleibt alles wie bisher, im Log steht eine Warnung.
- Neue Einstellung `TRUSTED_PROXY`: `X-Forwarded-For` wird nur noch von dieser Adresse übernommen.
- Neue Einstellung `HOST_BIND`: veröffentlicht den Port nur auf einer Adresse, z. B. `127.0.0.1`.
- Geräte-Adressen mit IPv6-Zone (`fe80::1%eth0`) werden nicht mehr übernommen. Darüber ließen sich fremde Zeichen in eine Regel schreiben.

## [1.5.1] - 2026-12-13

### Geändert
- Die Versionsnummer auf der Startseite führt zum Changelog.

## [1.5.0] - 2026-12-13

### Hinzugefügt
- Freigabe auf Zeit: 1 Stunde, 24 Stunden, eigene Minutenzahl (bis 7 Tage) oder dauerhaft. Abgelaufene Regeln löscht die App selbst.
- Freigabe nur für das anfragende Gerät (`$client=<IP>`).

### Geändert
- Neues Design mit hellem und dunklem Modus (folgt dem System), eigener Schrift (Geist, OFL) und Restzeit-Anzeige.
- Neues App-Icon: weißes Schild auf Grün, auch für runde Android-Masken.

## [1.3.0] - 2026-12-13

### Hinzugefügt
- Bestehende Ausnahmen aus den eigenen Filterregeln lassen sich löschen (**Ausnahme löschen**).

## [1.2.0] - 2026-12-13

### Hinzugefügt
- Optionale ntfy-Meldung bei jeder neuen Ausnahme (`NTFY_URL`, `NTFY_TOKEN`).

## [1.1.0] - 2026-12-13

### Geändert
- Beim Prüfen, Freigeben und Rückgängigmachen zeigt der Knopf einen Spinner und ist gesperrt, bis AdGuard Home geantwortet hat.

## [1.0.0] - 2026-12-13

### Hinzugefügt
- Blockierte Adresse per Teilen-Menü (Android-PWA) oder Kurzbefehl (iPadOS) an die App schicken.
- Anzeige der blockierenden Liste und Regel, auch bei Blocks über eine Weiterleitung (CNAME, aus dem Query Log).
- Domain freigeben, warten bis AdGuard Home die Regel geladen hat, Seite öffnen, Ausnahme rückgängig machen.
