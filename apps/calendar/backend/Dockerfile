# syntax=docker/dockerfile:1

FROM golang:1.27.4-bookworm@sha256:ce59b41415e2524ae99926fe1f37ce48ba8c194dcbd2a56a65436cdcefa2bd34 AS build

# Builds from the repository root so the shared go/ modules are in the
# context. apps/calendar/docker-compose.yml sets context: ../..
WORKDIR /src
COPY go/authclient/ go/authclient/
COPY go/logclient/ go/logclient/
COPY apps/calendar/backend/go.mod apps/calendar/backend/go.sum apps/calendar/backend/
WORKDIR /src/apps/calendar/backend
RUN go mod download

COPY apps/calendar/backend/ .
RUN CGO_ENABLED=0 go build -trimpath -ldflags="-s -w" -o /out/calendar-api .

# A static binary needs no OS: distroless static carries only CA certificates,
# tzdata, and a nonroot user (65532), so there are no packages to patch.
FROM gcr.io/distroless/static-debian13:nonroot@sha256:25ac8f0c3b2334a9eb05452266bd4697864a8c8ef0ef71e5e6480d7f92868329

COPY --from=build /out/calendar-api /usr/local/bin/calendar-api

USER nonroot
EXPOSE 8080

CMD ["calendar-api"]
