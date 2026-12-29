FROM python:3.12-slim
WORKDIR /app
COPY requirements.lock ./
RUN pip install --no-cache-dir -r requirements.lock
COPY requirements-memory.txt ./
RUN pip install --no-cache-dir --default-timeout=120 -r requirements-memory.txt
COPY app ./app
ENV NEDQ_DATABASE_PATH=/data/nedq.sqlite3
VOLUME ["/data"]
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
