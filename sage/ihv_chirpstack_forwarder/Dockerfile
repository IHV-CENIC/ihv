FROM python:3.12-alpine3.22

RUN addgroup -S plugin && adduser -S -G plugin plugin

COPY requirements.txt /tmp/requirements.txt
RUN pip3 install --no-cache-dir -r /tmp/requirements.txt

WORKDIR /app
COPY --chown=plugin:plugin app /app/app

USER plugin
ENTRYPOINT ["python3", "-m", "app.main"]
