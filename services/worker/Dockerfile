FROM python:3.13.9-slim-bookworm
WORKDIR /app
COPY worker.py .
USER nobody
CMD ["python", "-u", "worker.py"]
