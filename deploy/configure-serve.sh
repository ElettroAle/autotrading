#!/usr/bin/env bash
# Runs on the machine, as the deploy user, at every release. Tailscale Funnel publishes on port 443 of the HTTPS name,
# to the tailnet and to the internet, the API on /, the dashboard on /dashboard (ADR 0117), the MCP server on /mcp and
# its RFC 9728 metadata on their path (ADR installazioni-raggiungibili-da-internet-con-tailscale-funnel). Funnel keeps
# one handler per path, so applying it again changes nothing, and an installation created earlier gets every entry
# without being provisioned again.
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
tailscale_cli funnel --bg --https=443 http://127.0.0.1:8000
tailscale_cli funnel --bg --https=443 --set-path=/dashboard http://127.0.0.1:8080/dashboard
tailscale_cli funnel --bg --https=443 --set-path=/mcp http://127.0.0.1:8090/mcp
tailscale_cli funnel --bg --https=443 --set-path=/.well-known/oauth-protected-resource/mcp http://127.0.0.1:8090/.well-known/oauth-protected-resource/mcp
# The RFC 8414 metadata of its authorization server (ADR server-di-autorizzazione-mcp-con-il-proxy-oauth-di-fastmcp).
tailscale_cli funnel --bg --https=443 --set-path=/.well-known/oauth-authorization-server/mcp http://127.0.0.1:8090/.well-known/oauth-authorization-server/mcp
