FROM node:20-alpine

WORKDIR /app

COPY package*.json ./
RUN npm install

COPY . .

RUN npm run build

EXPOSE 9000

ENTRYPOINT ["/app/entrypoint.sh"]
CMD ["npm", "start"]
