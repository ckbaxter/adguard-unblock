# AdGuard Unblock

Von [AdGuard Home](https://github.com/AdguardTeam/AdGuardHome) blockierte Seiten mit zwei Tipps freigeben: Adresse teilen, **Freigeben**, **Seite öffnen**. Läuft als ein kleiner Docker-Container hinter einem Reverse Proxy.

Eine automatische Blockseite ist bei HTTPS ohne Zertifikatswarnung nicht möglich. Deshalb schickst du die Adresse selbst über das Teilen-Menü an die App.

## Was es kann

- Zeigt, welche Liste und Regel die Domain blockiert, auch bei einer Weiterleitung (CNAME)
- Trägt die Ausnahme `@@||domain^` in die eigenen Filterregeln ein; vorhandene Regeln bleiben erhalten
- Gibt auf Wunsch nur für 1 Stunde, 24 Stunden oder eine eigene Zahl von Minuten frei und löscht die Regel danach selbst
- Gibt auf Wunsch nur für das anfragende Gerät frei (`$client=`)
- Wartet, bis AdGuard Home die Regel geladen hat
- Macht die Ausnahme auf Wunsch rückgängig und löscht bestehende Ausnahmen aus den eigenen Filterregeln
- Meldet jede neue Ausnahme auf Wunsch an einen ntfy-Server
- Android: installierbare Web-App im Teilen-Menü; iPadOS: über einen Kurzbefehl

## Schnellstart

1. `cp .env.example .env` und Adresse und Login von AdGuard Home eintragen.
2. `make deploy` (holt das Image und startet den Container). Ohne Registry: `make deploy-local`.
3. Im Reverse Proxy eine HTTPS-Adresse auf `http://<docker-host>:5443` weiterleiten und in AdGuard Home per DNS-Umschreibung auf den Proxy zeigen lassen.

Reverse Proxy, Handy-Einrichtung, Update, Release und Fehlersuche stehen in [`docs/betrieb.md`](docs/betrieb.md).

## Entwicklung

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
make test
```

## Versionierung

[Semantic Versioning](https://semver.org/lang/de/). Einzige Quelle der Version ist die Datei [`VERSION`](VERSION). Änderungen stehen im [CHANGELOG.md](CHANGELOG.md); Releases sind Git-Tags `vX.Y.Z` (`make release`), zu jedem entsteht automatisch ein GitHub-Release.

## Sicherheitshinweis

**Die Seite hat keine Anmeldung.** Wer sie erreicht, kann Domains für das ganze Netz freigeben. „Nur dieses Gerät“ ist eine Komfortfunktion, kein Zugriffsschutz. Betreibe sie nur im vertrauenswürdigen Netz oder hinter einem Reverse Proxy mit Anmeldung bzw. Zugriffsliste, und stelle sie nicht ins Internet. Setze `ALLOWED_HOSTS`, `TRUSTED_PROXY` und möglichst `HOST_BIND` (siehe [`docs/betrieb.md`](docs/betrieb.md#reverse-proxy-beispiel-nginx-proxy-manager)).

Dieses Projekt steht in keiner Verbindung zu AdGuard.

## Lizenz

[MIT](LICENSE)
