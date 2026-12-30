#!/command/with-contenv sh
set -eu
cd /opt/surplus-pv
# Optional process, same loopback network. Its failure never gates the core.
python3 -m app.telemetry_export "$$" &
# Optional separate process: remains idle without explicit local configuration.
python3 -m app.simulation.worker "$$" &
exec python3 -m app.diagnostic_server
