#!/usr/bin/env bash
# Build the binary artifacts that ship inside the altastata wheel.
#
# Why this exists:
#   The altastata Python package ships two binary artifacts that this repo
#   does not store in git:
#     1. altastata-services-<ver>-uber.jar  (built from sibling
#        AltaStata/sovereign-data-fabric (altastata-services) — the unified Micronaut app that hosts
#        gRPC + S3 + py4j under com.altastata.services.AltaStataServicesApplication)
#     2. altastata/lib/altastata-console-static/  (built from sibling altastata-console)
#   Both are deliberately gitignored under altastata/lib/ so the repo stays
#   text-only. They are populated locally before `python -m build` so they
#   end up inside the wheel published to PyPI.
#
# Usage:
#   bash scripts/build-bundled-artifacts.sh
#
# Optional environment variables:
#   ALTASTATA_MYCLOUD_DIR   override path to the Java checkout
#                           (default: ../sovereign-data-fabric or ../mycloud)
#   ALTASTATA_CONSOLE_DIR   override path to the altastata-console checkout
#                           (default: ../altastata-console sibling of this repo)
#   SKIP_GRPC=1             skip the altastata-services Gradle build (use existing
#                           altastata-services-*-uber.jar already present in lib/)
#   SKIP_UI=1               skip the altastata-console npm build (use existing
#                           altastata/lib/altastata-console-static/ contents)
#
# What this does NOT do:
#   - It does not commit anything. The point is to populate altastata/lib/
#     locally so subsequent `pip install -e .` or `python -m build` picks
#     the artifacts up via setup.py's package_data globs.
#   - It does not touch py4j0.10.9.5.jar (the only jar this repo intentionally
#     tracks) or the Bouncy Castle jars that already live under altastata/lib/.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PKG_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
LIB_DIR="$PKG_DIR/altastata/lib"
STATIC_DIR="$LIB_DIR/altastata-console-static"

if [[ -n "${ALTASTATA_MYCLOUD_DIR:-}" ]]; then
    MYCLOUD_DIR="$(cd "$ALTASTATA_MYCLOUD_DIR" 2>/dev/null && pwd || true)"
else
    MYCLOUD_DIR=""
    for candidate in "$PKG_DIR/../sovereign-data-fabric" "$PKG_DIR/../mycloud"; do
        if [[ -d "$candidate" ]]; then
            MYCLOUD_DIR="$(cd "$candidate" && pwd)"
            break
        fi
    done
fi
# Canonical Console source is the sibling AltaStata/altastata-console checkout
# (https://github.com/AltaStata/altastata-console). Do not vendor a second copy
# under this repo — it drifts and can ship a stale SPA in the wheel.
if [[ -n "${ALTASTATA_CONSOLE_DIR:-}" ]]; then
    CONSOLE_DIR="$(cd "$ALTASTATA_CONSOLE_DIR" 2>/dev/null && pwd || true)"
else
    CONSOLE_DIR="$(cd "$PKG_DIR/../altastata-console" 2>/dev/null && pwd || true)"
fi

mkdir -p "$LIB_DIR"

if [[ -z "${SKIP_GRPC:-}" ]]; then
    if [[ -z "$MYCLOUD_DIR" || ! -d "$MYCLOUD_DIR" ]]; then
        echo "ERROR: Java source tree not found." >&2
        echo "       Set ALTASTATA_MYCLOUD_DIR or place sovereign-data-fabric next to this repo." >&2
        exit 1
    fi
    echo "==> Building altastata-services uber jar in $MYCLOUD_DIR"
    (cd "$MYCLOUD_DIR" && ./gradlew :altastata-services:shadowJar)

    JAVA_VERSION="$(tr -d '[:space:]' < "$MYCLOUD_DIR/VERSION")"
    UBER_JAR="$MYCLOUD_DIR/altastata-services/build/libs/altastata-services-${JAVA_VERSION}-uber.jar"
    if [[ -z "$JAVA_VERSION" || ! -f "$UBER_JAR" ]]; then
        echo "ERROR: no altastata-services-${JAVA_VERSION}-uber.jar under $MYCLOUD_DIR/altastata-services/build/libs/" >&2
        echo "       leftover jars from another VERSION must not be copied into altastata/lib/." >&2
        exit 1
    fi

    # Drop any previously-staged uber jars (both the new services name and the
    # legacy altastata-grpc name) so we never ship two side by side; the
    # launcher classpath would otherwise pick whichever sorts last.
    find "$LIB_DIR" -maxdepth 1 \( -name 'altastata-services-*-uber.jar' -o -name 'altastata-grpc-*-uber.jar' \) -print -delete
    cp "$UBER_JAR" "$LIB_DIR/"
    echo "    copied $(basename "$UBER_JAR") -> altastata/lib/"

    # Co-locate the BouncyCastle jars that altastata-services externalizes
    # (they are referenced from the uber jar manifest Class-Path) so JCE
    # signing keeps working when Python launches the gateway from altastata/lib.
    SERVICES_LIB_DIR="$MYCLOUD_DIR/altastata-services/build/libs/lib"
    if [[ -d "$SERVICES_LIB_DIR" ]]; then
        # Drop previous BC jars so a version bump cannot leave 1.80 beside 1.85.
        find "$LIB_DIR" -maxdepth 1 -name 'bc*-jdk18on-*.jar' -print -delete || true
        for bc_jar in "$SERVICES_LIB_DIR"/bcpkix-*.jar "$SERVICES_LIB_DIR"/bcprov-*.jar "$SERVICES_LIB_DIR"/bcutil-*.jar; do
            [[ -f "$bc_jar" ]] || continue
            cp "$bc_jar" "$LIB_DIR/"
            echo "    copied $(basename "$bc_jar") -> altastata/lib/"
        done
    fi
else
    echo "==> SKIP_GRPC=1, leaving altastata-services uber jar untouched"
fi

if [[ -z "${SKIP_UI:-}" ]]; then
    if [[ -z "$CONSOLE_DIR" || ! -d "$CONSOLE_DIR/frontend" ]]; then
        echo "ERROR: altastata-console checkout not found." >&2
        echo "       Clone https://github.com/AltaStata/altastata-console next to this repo," >&2
        echo "       or set ALTASTATA_CONSOLE_DIR to that checkout." >&2
        exit 1
    fi
    echo "==> Building altastata-console SPA in $CONSOLE_DIR/frontend"
    (cd "$CONSOLE_DIR/frontend" && npm install --no-audit --no-fund && npm run build)

    DIST_DIR="$CONSOLE_DIR/frontend/dist"
    if [[ ! -f "$DIST_DIR/index.html" ]]; then
        echo "ERROR: $DIST_DIR/index.html missing after npm run build" >&2
        exit 1
    fi

    rm -rf "$STATIC_DIR"
    mkdir -p "$STATIC_DIR"
    cp -R "$DIST_DIR"/. "$STATIC_DIR"/
    echo "    copied $DIST_DIR/* -> altastata/lib/altastata-console-static/"
else
    echo "==> SKIP_UI=1, leaving altastata-console-static untouched"
fi

echo
echo "==> altastata/lib/ contents:"
ls -1 "$LIB_DIR" | sed 's/^/    /'
if [[ -d "$STATIC_DIR" ]]; then
    echo "==> altastata/lib/altastata-console-static/ summary:"
    if [[ -f "$STATIC_DIR/VERSION" ]]; then
        echo "    VERSION = $(cat "$STATIC_DIR/VERSION")"
    fi
    echo "    files  = $(find "$STATIC_DIR" -type f | wc -l | tr -d ' ')"
    echo "    bytes  = $(du -sh "$STATIC_DIR" | awk '{print $1}')"
fi
