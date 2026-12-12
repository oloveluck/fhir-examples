#!/bin/sh
# Resolves the engine's jars into lib/ (network: repo1.maven.org only) and compiles Bridge.java.
#   ./build.sh          compile only (lib/ is already there)
#   ./build.sh fetch    resolve lib/ again with Maven, then compile
set -e
cd "$(dirname "$0")"
if [ "$1" = fetch ] || [ ! -d lib ]; then
  mvn -B -q -Dmaven.repo.local="$PWD/m2" dependency:copy-dependencies
  # the jars are pinned: what Maven resolved must be what lib.sha256 lists
  (cd lib && sha256sum --quiet -c ../lib.sha256)
fi
mkdir -p classes
javac -proc:none -nowarn -d classes -cp 'lib/*' Bridge.java
echo "built: $(ls lib | wc -l) jars, $(du -sh lib | cut -f1) in lib/"
