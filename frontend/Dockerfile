FROM node:22-slim
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
# Baked into the bundle at build time: the browser calls the agent directly.
ARG VITE_AGENT_URL=http://localhost:8000/sar
ARG VITE_ORCHESTRATOR_URL=http://localhost:8000/aml/orchestrator
ENV VITE_AGENT_URL=$VITE_AGENT_URL VITE_ORCHESTRATOR_URL=$VITE_ORCHESTRATOR_URL
RUN npm run build
EXPOSE 5180
CMD ["npm", "run", "preview"]
