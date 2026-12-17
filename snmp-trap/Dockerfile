FROM python:3.11-slim-bookworm

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY trap_to_alerta.py ./

CMD ["python", "-u", "/app/trap_to_alerta.py"]
