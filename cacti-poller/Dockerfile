FROM python:3.11-slim-bookworm

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY poller.py test_poller.py ./

RUN mkdir -p /data

CMD ["python", "-u", "/app/poller.py"]
