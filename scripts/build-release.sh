#!/bin/sh
# Builds dist/FundTrail.zip, the file attached to a GitHub release.
set -e
cd "$(dirname "$0")/.."
./mac/build-app.sh
codesign --verify --deep --strict mac/FundTrail.app
mkdir -p dist
rm -f dist/FundTrail.zip
ditto -c -k --keepParent mac/FundTrail.app dist/FundTrail.zip
echo "built dist/FundTrail.zip ($(du -h dist/FundTrail.zip | cut -f1))"
