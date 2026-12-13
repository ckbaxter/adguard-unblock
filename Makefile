# Bewusst mit '=' (nicht ':='): VERSION wird erst beim Verwenden gelesen, damit ein 'git pull' im selben
# Lauf (deploy-local) die neue Version ins Image übernimmt.
VERSION  = $(shell cat VERSION)
IMAGE   := adguard-unblock

.DEFAULT_GOAL := help
.PHONY: help version pull deploy build deploy-local test release

# Hilfe: jedes Ziel mit einem "## Text" hinter dem Namen erscheint automatisch in "make help".
help: ## Diese Hilfe anzeigen
	@echo "AdGuard Unblock $(VERSION)"
	@echo ""
	@echo "Aufruf: make <Ziel> [Parameter]"
	@echo ""
	@echo "Ziele:"
	@awk 'BEGIN {FS = ":.*## "} /^[a-zA-Z_-]+:.*## / {printf "  %-14s %s\n", $$1, $$2}' $(MAKEFILE_LIST)
	@echo ""
	@echo "Parameter:"
	@echo "  V=X.Y.Z                Version für 'make release' (optional, ohne V gilt die Datei VERSION)."
	@echo "  IMAGE=<name>           Name des lokal gebauten Images, für 'build' und 'deploy-local' (Standard: adguard-unblock)"
	@echo "  ADGUARD_UNBLOCK_IMAGE        in der .env: Image für 'pull' und 'deploy' (Standard: ghcr.io/<owner>/adguard-unblock)"
	@echo "  ADGUARD_UNBLOCK_IMAGE_TAG    in der .env: Tag dazu (Standard: latest)"
	@echo ""
	@echo "Beispiele:"
	@echo "  make deploy                 Neues Image aus ghcr.io holen und adguard-unblock neu erstellen"
	@echo "  make deploy-local           git pull, lokal bauen und genau dieses Image starten"
	@echo "  make release                Release mit der Version aus der Datei VERSION (Tag vX.Y.Z daraus)"
	@echo "  make release V=1.1.0        Release 1.1.0: setzt VERSION selbst (Ablauf und Voraussetzungen: docs/betrieb.md)"

version: ## Aktuelle Version aus der Datei VERSION ausgeben
	@echo $(VERSION)

# Image aus der GitHub Container Registry holen (bei privatem Paket vorher: docker login ghcr.io)
pull: ## Image aus der GitHub Container Registry holen
	docker compose pull adguard-unblock

# Neues Image holen und adguard-unblock neu erstellen
deploy: pull ## Image holen und adguard-unblock neu erstellen
	docker compose up -d --force-recreate adguard-unblock


# Image lokal bauen (Tags: <version> und latest)
build: ## Image lokal bauen (Tags <version> und latest)
	docker build --no-cache --build-arg VERSION=$(VERSION) \
		-t $(IMAGE):$(VERSION) -t $(IMAGE):latest ./app

# Erst git pull (nur Fast-Forward: bricht bei lokalen Änderungen oder abweichenden Commits ab, statt zu mergen),
# dann lokal bauen und genau dieses Image starten (statt des Pakets aus ghcr.io).
# build läuft als eigener make-Aufruf, damit er die Version aus der Datei VERSION nach dem Pull liest.
deploy-local: ## Git pull, lokal bauen und dieses Image starten
	git pull --ff-only
	$(MAKE) build
	ADGUARD_UNBLOCK_IMAGE=$(IMAGE) ADGUARD_UNBLOCK_IMAGE_TAG=latest docker compose up -d --force-recreate adguard-unblock

test: ## Tests ausführen (vorher: pip install -r requirements-dev.txt)
	python3 -m pytest -q

# Release: prüft die Voraussetzungen, holt vorher mit "git pull --ff-only" den Stand von origin/main,
# setzt den annotierten Tag vX.Y.Z und pusht Branch und Tag.
# VERSION wird erst nach dem Pull gelesen (die Make-Variable VERSION oben ist beim Start bereits eingelesen).
# Die Version ist V, falls angegeben (dann wird VERSION darauf gesetzt), sonst der Inhalt von VERSION.
# Den CHANGELOG schreibt das Ziel nur um, wenn dort noch kein Abschnitt "## [X.Y.Z]" steht.
# Den Tag-Push baut der GitHub-Workflow zum Image X.Y.Z (und latest).
# V kommt über die Umgebung ($$V), nicht in den Shell-Text.
release: export V := $(V)
release: ## Release erstellen: make release [V=X.Y.Z] (ohne V: Version aus der Datei VERSION)
	@set -eu; \
	[ "$$(git rev-parse --abbrev-ref HEAD)" = "main" ] \
		|| { echo "Fehler: Releases werden nur auf dem Branch main erstellt"; exit 1; }; \
	[ -z "$$(git status --porcelain)" ] \
		|| { echo "Fehler: Der Arbeitsbaum hat uncommittete Änderungen (git status)"; exit 1; }; \
	before="$$(git rev-parse HEAD)"; \
	git pull --ff-only --quiet --tags origin main \
		|| { echo "Fehler: git pull --ff-only origin main ist nicht möglich (lokale Commits, die nicht auf origin/main liegen, oder keine Verbindung)"; exit 1; }; \
	[ "$$(git rev-parse HEAD)" = "$$before" ] \
		|| echo "main per git pull aktualisiert: $$(git rev-parse --short "$$before")..$$(git rev-parse --short HEAD)"; \
	cur="$$(cat VERSION)"; new="$${V:-$$cur}"; \
	if [ -n "$$V" ]; then src="Parameter V"; else src="Datei VERSION"; fi; \
	echo "$$new" | grep -Eq '^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$$' \
		|| { echo "Fehler: '$$new' ($$src) ist keine Version der Form X.Y.Z"; exit 1; }; \
	[ "$$(printf '%s\n%s\n' "$$cur" "$$new" | sort -V | tail -n 1)" = "$$new" ] \
		|| { echo "Fehler: $$new ist niedriger als die Datei VERSION ($$cur)"; exit 1; }; \
	! git rev-parse -q --verify "refs/tags/v$$new" >/dev/null \
		|| { echo "Fehler: Der Tag v$$new existiert schon (Version in VERSION erhöhen oder V angeben)"; exit 1; }; \
	last="$$(git tag -l 'v[0-9]*' | sed 's/^v//' | sort -V | tail -n 1)"; \
	if [ -n "$$last" ] && [ "$$(printf '%s\n%s\n' "$$last" "$$new" | sort -V | tail -n 1)" != "$$new" ]; then \
		echo "Fehler: $$new ist nicht höher als der letzte Tag v$$last"; exit 1; \
	fi; \
	grep -q '^## \[Unreleased\]' CHANGELOG.md \
		|| { echo "Fehler: CHANGELOG.md hat keinen Abschnitt '## [Unreleased]'"; exit 1; }; \
	if grep -q "^## \[$$new\]" CHANGELOG.md; then rewrite=0; else \
		awk '/^## \[Unreleased\]/ {f=1; next} /^## \[/ {f=0} f && /^- / {n++} END {exit n ? 0 : 1}' CHANGELOG.md \
			|| { echo "Fehler: Unter '## [Unreleased]' im CHANGELOG.md steht kein Eintrag"; exit 1; }; \
		rewrite=1; \
	fi; \
	echo "Release v$$new (Version aus: $$src; aktuelle Datei VERSION: $$cur)"; \
	echo "$$new" > VERSION; \
	if [ "$$rewrite" = 1 ]; then \
		awk -v v="$$new" -v d="$$(date +%F)" \
			'/^## \[Unreleased\]/ && !done {print; print ""; print "## [" v "] - " d; done=1; next} {print}' \
			CHANGELOG.md > CHANGELOG.md.tmp; \
		mv CHANGELOG.md.tmp CHANGELOG.md; \
	fi; \
	git add VERSION CHANGELOG.md; \
	committed=0; \
	if ! git diff --cached --quiet; then git commit -q -m "AdGuard Unblock $$new"; committed=1; fi; \
	git tag -a "v$$new" -m "AdGuard Unblock $$new"; \
	git push --follow-tags origin main \
		|| { if [ "$$committed" = 1 ]; then undo="git tag -d v$$new && git reset --hard HEAD~1"; else undo="git tag -d v$$new"; fi; \
			echo "Fehler beim Push. Lokal sind der Tag v$$new und gegebenenfalls der Release-Commit angelegt. Zurücknehmen: $$undo"; exit 1; }; \
	echo "Release v$$new gepusht. Workflow-Lauf abwarten (veröffentlicht $$new), danach auf dem Host: make deploy"
