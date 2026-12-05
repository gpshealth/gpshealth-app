# Development image: runs the Vite dev server. Source is bind-mounted by compose.
FROM node:24-slim

WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-fund --no-audit

COPY . .
EXPOSE 5173
CMD ["npm", "run", "dev"]
