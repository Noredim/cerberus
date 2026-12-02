FROM node:20-alpine

RUN apk add --no-cache git ca-certificates

WORKDIR /app

COPY package.json ./
RUN npm install --omit=dev --no-audit --no-fund

COPY server.js ./

RUN mkdir -p /app/auth_data

ENV PORT=3001
ENV AUTH_DIR=/app/auth_data
EXPOSE 3001

CMD ["node", "server.js"]
