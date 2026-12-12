#!/bin/sh
# Runs the bridge with no network: one JSON command per line on stdin, one JSON answer per line on
# stdout, the engine's log on stderr.  BRIDGE_LOG=info|debug|warn|error|off sets the log level
# (default warn).  The proxy settings the container puts in JAVA_TOOL_OPTIONS are dropped: nothing
# here needs the network, and the JVM's "Picked up ..." notice goes with them.
here="$(cd "$(dirname "$0")" && pwd)"
unset JAVA_TOOL_OPTIONS _JAVA_OPTIONS
exec java -Xss8m -Xmx4g \
  -Dorg.slf4j.simpleLogger.defaultLogLevel="${BRIDGE_LOG:-warn}" \
  -Dorg.slf4j.simpleLogger.logFile=System.err \
  -cp "$here/classes:$here/lib/*" Bridge
