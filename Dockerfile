FROM node:24-bookworm-slim AS ui
WORKDIR /ui
COPY package*.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM python:3.13-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 libgl1 libglib2.0-0 && rm -rf /var/lib/apt/lists/*
COPY requirements.txt setup_model.py ./
RUN pip install --no-cache-dir -r requirements.txt && python setup_model.py
COPY reports.py import_sqlite.py recordings.py assistant_api.py server.py vision.py ./
COPY --from=ui /ui/out ./out
RUN useradd -m nexus && mkdir /data && chown nexus /data
USER nexus
ENV DATABASE_URL=sqlite:////data/nexus.db
EXPOSE 8000
CMD ["python","-m","uvicorn","server:app","--host","0.0.0.0","--port","8000","--ws-max-size","1500000"]

