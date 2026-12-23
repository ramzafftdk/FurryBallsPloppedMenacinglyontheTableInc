#!/usr/bin/env bash
# Builds the games, runs their tests and checks, and puts the APKs in apk/.
# Needs JDK 17 or newer and the Android SDK (set ANDROID_HOME or write local.properties).
set -euo pipefail
cd "$(dirname "$0")"
./gradlew --console=plain assembleRelease testDebugUnitTest lint
mkdir -p apk
for game in slide dodge pairs chess checkers sudoku wordsearch; do
  cp "$game/build/outputs/apk/release/$game-release.apk" "apk/$game.apk"
done
ls -l apk
