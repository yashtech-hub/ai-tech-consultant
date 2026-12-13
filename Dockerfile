FROM python:3.12-slim

# Install Node.js 24 LTS (supports native TypeScript execution & node:sqlite)
RUN apt-get update && apt-get install -y curl gnupg ca-certificates \
    && curl -fsSL https://deb.nodesource.com/setup_24.x | bash - \
    && apt-get install -y nodejs \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

ENV PORTAL_HOST=0.0.0.0
ENV PORT=8000
EXPOSE 8000

CMD ["python", "start.py"]
