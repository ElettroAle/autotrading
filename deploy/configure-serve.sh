#!/usr/bin/env bash
# Runs on the machine, as the deploy user, at every release. Port 443 of the HTTPS name stays on the tailnet with Tailscale
# Serve: the API on / and the dashboard on /dashboard (ADR 0117). Port 8443 is public with Tailscale Funnel and carries
# only the MCP server on /mcp and its RFC 9728 metadata on their path (ADR
# server-mcp-raggiungibile-da-internet-con-tailscale-funnel). The configuration is reset and written whole at every
# release, so an installation created earlier loses the entries it no longer has and applying it again changes nothing.
# The deploy user is no operator of tailscaled: the CLI of the machine runs as root in a throwaway container that
# reaches only the local socket of tailscaled, as prepare-installation.sh does for the files of the secrets.
set -euo pipefail
cd /opt/autotrading
postgres_image="$(docker compose config --images | grep '^postgres:')"
tailscale_cli() {
  docker run --rm --user 0 --network none \
    -v /usr/bin/tailscale:/usr/bin/tailscale:ro -v /run/tailscale:/run/tailscale \
    --entrypoint /usr/bin/tailscale "$postgres_image" \
    --socket=/run/tailscale/tailscaled.sock "$@"
}
tailscale_cli serve reset
tailscale_cli serve --bg --https=443 http://127.0.0.1:8000
tailscale_cli serve --bg --https=443 --set-path=/dashboard http://127.0.0.1:8080/dashboard
tailscale_cli funnel --bg --https=8443 --set-path=/mcp http://127.0.0.1:8090/mcp
tailscale_cli funnel --bg --https=8443 --set-path=/.well-known/oauth-protected-resource/mcp http://127.0.0.1:8090/.well-known/oauth-protected-resource/mcp
