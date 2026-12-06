FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY net_worth_app ./net_worth_app
COPY net_worth_web ./net_worth_web
COPY VERSION ./

ENV NET_WORTH_DB_PATH=/data/net_worth.sqlite3

EXPOSE 8080

CMD ["gunicorn", "-b", "0.0.0.0:8080", "net_worth_web.app:app"]
