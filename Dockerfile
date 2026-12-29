# imagen liviana de python
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
# instalamos las dependencias
RUN pip install --no-cache-dir -r requirements.txt
# copiamos el resto del proyecto al contenedor
COPY . .
# puerto que usa FastAPI
EXPOSE 8000
# iniciar el servidor cuando levantamos el contenedor
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]