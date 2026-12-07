FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend ./backend
COPY frontend ./frontend
COPY fixtures ./fixtures
ENV RESINCAST_DB=/data/resincast.sqlite3
ENV RESINCAST_STATIC=/app/frontend
EXPOSE 13711
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "13711"]