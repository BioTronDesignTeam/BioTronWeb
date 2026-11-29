# syntax=docker/dockerfile:1

FROM golang:1.27.4-bookworm@sha256:ce59b41415e2524ae99926fe1f37ce48ba8c194dcbd2a56a65436cdcefa2bd34 AS build

# Builds from the repository root so the shared go/ modules are in the
# context. apps/exogui/docker-compose.yml sets context: ../..
WORKDIR /src
COPY go/authclient/ go/authclient/
COPY go/logclient/ go/logclient/
COPY apps/exogui/backend/go.mod apps/exogui/backend/go.sum apps/exogui/backend/
WORKDIR /src/apps/exogui/backend
RUN go mod download

COPY apps/exogui/backend/ .
RUN CGO_ENABLED=0 go build -trimpath -ldflags="-s -w" -o /out/exogui-api .

# A static binary needs no OS: distroless static carries only CA certificates,
# tzdata, and a nonroot user (65532), so there are no packages to patch.
FROM gcr.io/distroless/static-debian13:nonroot@sha256:8ce6dd87e9823c5b48dcfb2c8604714ccb351ce59607327bcc4957448da279b5

COPY --from=build /out/exogui-api /usr/local/bin/exogui-api

USER nonroot
ENV PORT=8080
EXPOSE 8080

CMD ["exogui-api"]
