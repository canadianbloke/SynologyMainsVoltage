FROM python:3.13-alpine
WORKDIR /srv
COPY app/ app/
ENV UPS_LOG=/ups/ups_log.csv VOLTAGE_DB=/data/voltage.db HOST=0.0.0.0 PORT=8765 PYTHONDONTWRITEBYTECODE=1
HEALTHCHECK --interval=5m CMD wget -qO /dev/null http://127.0.0.1:8765/api/status || exit 1
CMD ["python", "app/server.py"]
