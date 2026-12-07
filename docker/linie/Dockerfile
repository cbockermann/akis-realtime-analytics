# Python-Operatoren der Linie (Bridge, Bestand, Durchlaufzeit, Simulator, Generator)
FROM python:3.12-slim
RUN pip install --no-cache-dir "paho-mqtt>=2.0" "confluent-kafka>=2.5" "PyYAML>=6.0" "Pillow>=10" "numpy>=1.26" "boto3>=1.34"
WORKDIR /app
COPY . /app/
ENV PYTHONUNBUFFERED=1
CMD ["python", "simulator.py", "--help"]
