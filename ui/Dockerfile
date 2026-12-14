# Runs the Vite dev server or builds the UI, by UI_MODE. Source is bind-mounted by compose.
FROM node:24-slim

WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-fund --no-audit

COPY . .
EXPOSE 5173
# UI_MODE=dev runs the dev server; UI_MODE=prod builds the UI files, served through nginx. Default is prod.
CMD ["sh", "-c", "if [ \"$UI_MODE\" = dev ]; then exec npm run dev; else exec npm run build; fi"]
