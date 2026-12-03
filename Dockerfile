FROM python:3.13-slim
WORKDIR /app
COPY aaplaswad ./aaplaswad
RUN useradd --create-home appuser && mkdir /data && chown appuser:appuser /data
USER appuser
ENV DATABASE_PATH=/data/aaplaswad.sqlite3 PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["python", "-m", "aaplaswad", "serve", "--host", "0.0.0.0"]
