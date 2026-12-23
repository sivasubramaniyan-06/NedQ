FROM python:3.12-slim
WORKDIR /app
COPY requirements.lock ./
COPY reference_platform ./reference_platform
RUN pip install --no-cache-dir -r requirements.lock
ENV REFERENCE_API_HOST=0.0.0.0 REFERENCE_CONTROL_HOST=0.0.0.0
EXPOSE 8100 8101
RUN mkdir -p /app/.data
CMD ["python", "-m", "reference_platform.main"]
