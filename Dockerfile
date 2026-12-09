FROM python:3.12-slim

# Run application code as an unprivileged service user.
WORKDIR /srv/campusfix
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN useradd --system --uid 10001 campusfix && mkdir data && chown campusfix data
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app app
COPY static static
USER campusfix
EXPOSE 8000

# Readiness depends on both HTTP and the SQLite schema.
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s \
  CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/api/health')"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
