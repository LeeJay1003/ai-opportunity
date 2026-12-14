FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 APP_HOST=0.0.0.0 APP_PORT=3010 APP_DATA_DIR=/app/data
WORKDIR /app
RUN groupadd --gid 10001 settlement && useradd --uid 10001 --gid settlement --no-create-home settlement && mkdir /app/data /app/backups && chown settlement:settlement /app/data /app/backups
COPY --chown=settlement:settlement app ./app
COPY --chown=settlement:settlement public ./public
COPY --chown=settlement:settlement tools ./tools
COPY --chown=settlement:settlement demo-seed.json ./demo-seed.json
COPY --chown=settlement:settlement default-settings.json ./default-settings.json
USER settlement
EXPOSE 3010
CMD ["python", "app/server.py"]
