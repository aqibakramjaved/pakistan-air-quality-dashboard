# Used only for the online version. To run on your own computer, see README.md.
FROM python:3.15-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends fonts-open-sans \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
# Load the libraries and draw once, so the font list is ready and the start is faster.
RUN python -W ignore -c "import app, charts, filters; filters.load_dataset(filters.list_datasets()[0])"

ENV PORT=80
CMD ["sh", "-c", "exec python -m streamlit run app.py --server.port=$PORT --server.address=0.0.0.0 --server.headless=true --server.enableCORS=false --server.enableXsrfProtection=false --server.fileWatcherType=none"]
