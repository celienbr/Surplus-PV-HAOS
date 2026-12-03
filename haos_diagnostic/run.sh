#!/command/with-contenv sh
set -eu
cd /opt/surplus-pv
# Optional process, same loopback network. Its failure never gates the core.
python3 -m app.telemetry_export "$$" &
exec python3 -m app.diagnostic_server
