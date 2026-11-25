# syntax=docker/dockerfile:1
#
# Образ веб-слоя: статические файлы интерфейса и Nginx,
# который проксирует /api на backend-приложение.

FROM nginx:1.27-alpine

COPY deploy/nginx.conf /etc/nginx/conf.d/default.conf
COPY site /usr/share/nginx/html

EXPOSE 80
