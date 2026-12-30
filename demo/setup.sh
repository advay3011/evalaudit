#!/bin/bash
# Installs everything the demo needs, all inside this folder. Run it once: ./setup.sh
# To remove it all again, delete .tools, .venv, .data and frontend/node_modules.
set -euo pipefail
cd "$(dirname "$0")"

NODE=26.15.1
POSTGRES=18.7.0
mkdir -p .tools

if [ ! -x .tools/node/bin/node ]; then
  echo "Getting Node.js $NODE from nodejs.org"
  file="node-v$NODE-darwin-arm64.tar.gz"
  curl -fsSL -o ".tools/$file" "https://nodejs.org/dist/v$NODE/$file"
  # The checksum proves that the file is the one that was published
  curl -fsSL "https://nodejs.org/dist/v$NODE/SHASUMS256.txt" | grep " $file\$" | (cd .tools && shasum -a 256 -c -)
  mkdir -p .tools/node && tar -xzf ".tools/$file" -C .tools/node --strip-components 1 && rm ".tools/$file"
fi

if [ ! -x .tools/postgres/bin/postgres ]; then
  echo "Getting PostgreSQL $POSTGRES"
  file="postgresql-$POSTGRES-aarch64-apple-darwin.tar.gz"
  from="https://github.com/theseus-rs/postgresql-binaries/releases/download/$POSTGRES"
  curl -fsSL -o ".tools/$file" "$from/$file"
  (cd .tools && echo "$(curl -fsSL "$from/$file.sha256" | awk '{print $1}')  $file" | shasum -a 256 -c -)
  mkdir -p .tools/postgres && tar -xzf ".tools/$file" -C .tools/postgres --strip-components 1 && rm ".tools/$file"
fi

echo "Getting the Python packages"
[ -d .venv ] || uv venv --python 3.15 .venv
uv pip install --python .venv/bin/python -r backend/requirements.txt

if [ -f frontend/package.json ]; then
  echo "Getting the website packages"
  export PATH="$PWD/.tools/node/bin:$PATH"
  (cd frontend && npm install --no-fund --no-audit)
fi
echo "Ready. Start the demo with ./start.sh"
