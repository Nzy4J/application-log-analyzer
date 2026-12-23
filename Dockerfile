FROM python:3.12-slim
WORKDIR /app
RUN pip install "psycopg[binary]==3.3.10"
COPY src /app/src
ENV PYTHONPATH=/app/src
ENTRYPOINT ["python", "-m", "logtool.cli"]
