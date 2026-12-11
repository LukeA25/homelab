FROM python:3.12-slim
WORKDIR /app
COPY server.py reviews.py backup.py session_maintenance.py ./
COPY static static
ENV GYM_BIND=0.0.0.0 GYM_DB=/data/gym.sqlite
CMD ["python", "server.py"]
