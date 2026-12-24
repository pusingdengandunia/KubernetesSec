FROM nginxinc/nginx-unprivileged:1.27-alpine

# Copy hardened Nginx configuration and static frontend assets
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY html/ /usr/share/nginx/html/

# Unprivileged Nginx listens on 8080 as UID 101
USER 101
EXPOSE 8080
