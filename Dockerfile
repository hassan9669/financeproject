# The public edition: the website is built, then served with its API by one Python process.
FROM node:22-slim AS web
WORKDIR /app/web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
ARG VITE_CONTACT_EMAIL=
ENV VITE_CONTACT_EMAIL=$VITE_CONTACT_EMAIL
RUN npm run build:public

FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY pyproject.toml ./
COPY backend/ backend/
RUN pip install --no-cache-dir -e .
COPY --from=web /app/web/dist-public web/dist-public
RUN useradd --no-create-home app
USER app
EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn backend.public.app:app --host 0.0.0.0 --port ${PORT:-8000}"]
