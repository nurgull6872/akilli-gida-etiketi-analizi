# Akıllı Gıda Etiketi servisi
#   python -m gida.model.nutriscore kaydet      # önce: Nutri-Score modelini üretir (data/modeller/)
#   python -m gida.model.icindekiler_ayirici kaydet   # ve fotoğrafta içindekiler listesini bulan model
#   docker build -t gida-servis .
#   docker run -p 8000:8000 --env-file .env gida-servis      # .env isteğe bağlı (Gemini anahtarı)
#   Arayüz: http://127.0.0.1:8000/

# 1. aşama: React arayüzünü derle (web/dist)
FROM node:24-slim AS arayuz
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

FROM python:3.12-slim

# OCR için Tesseract ve dil paketleri (Türkçe, İngilizce, Almanca, Fransızca)
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        tesseract-ocr tesseract-ocr-tur tesseract-ocr-eng tesseract-ocr-deu tesseract-ocr-fra \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir -e ".[api,ocr,llm]"

# Küçük veri dosyaları: katkı sözlüğü, bilgi tabanı, few-shot örnekleri ve eğitilmiş model.
# Büyük veri kümesi imaja girmez; yerelde bulunmayan barkodlar Open Food Facts'ten sorulur.
COPY data/katki_sozlugu.json data/katki_aciklamalari.csv data/aciklama_ornekleri.json ./data/
COPY data/modeller/nutriscore_temel.joblib data/modeller/icindekiler_ayirici.joblib ./data/modeller/
COPY --from=arayuz /web/dist ./web/dist

RUN useradd --create-home gida && chown -R gida /app
USER gida
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/saglik')"
CMD ["uvicorn", "gida.servis:app", "--host", "0.0.0.0", "--port", "8000"]
