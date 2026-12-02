# syntax=docker/dockerfile:1

FROM nginx:1.31.0-alpine@sha256:2f07d83bf561b506400dc183b1b2003803e39efbd22451f848adaba14d28c7c7

# The Alpine packages get their security fixes between base image updates.
RUN apk upgrade --no-cache

COPY nginx.conf /etc/nginx/nginx.conf
COPY includes /etc/nginx/includes
COPY default.conf routes.conf.template security-policy.template /etc/nginx/sites/
COPY --chmod=0755 configure-sites.sh /docker-entrypoint.d/40-configure-sites.sh
