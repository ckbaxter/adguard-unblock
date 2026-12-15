FROM python:3.15-slim

# Version kommt aus der Datei VERSION im Repo-Wurzelverzeichnis:
#   docker build --build-arg VERSION="$(cat VERSION)" -t adguard-unblock:latest ./app
# (oder einfach: make build)
ARG VERSION=dev
LABEL org.opencontainers.image.title="AdGuard Unblock" \
      org.opencontainers.image.version="${VERSION}" \
      org.opencontainers.image.licenses="MIT"
ENV ADGUARD_UNBLOCK_VERSION=${VERSION}

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && useradd --system --no-create-home --uid 10001 app
COPY *.py .
COPY templates templates
COPY static static
EXPOSE 5000
USER app
CMD ["python", "app.py"]
