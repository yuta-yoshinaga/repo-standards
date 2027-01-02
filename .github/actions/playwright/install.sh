#!/usr/bin/env bash
# Install a Playwright browser and its system packages. Usage: install.sh chromium|webkit <command of Playwright>
# Runs in the folder where Playwright is installed, on an Ubuntu runner of GitHub.
set -euo pipefail
browser=${1:?usage: install.sh chromium|webkit <command of Playwright>}
playwright=("${@:2}")
[[ ${#playwright[@]} -gt 0 ]] || { echo 'the command of Playwright is missing' >&2; exit 2; }
cache=$HOME/.cache/playwright-packages
settings=/etc/apt/apt.conf.d/99playwright-packages
mkdir -p "$cache/partial"

# Playwright calls apt-get itself, so the options for it go into a file.
sudo tee "$settings" > /dev/null <<EOF
Dir::Cache::Archives "$cache";
APT::Keep-Downloaded-Packages "true";
APT::Sandbox::User "root";
Acquire::Retries "3";
Acquire::http::Timeout "20";
EOF
trap 'sudo rm -f "$settings" "$settings-download"' EXIT

# As root, so that timeout can also stop the apt-get that Playwright starts.
packages() { sudo env "PATH=$PATH" timeout "$1" "${playwright[@]}" install-deps "$browser"; }

# Only the download has a time limit: stopping an installation would leave it half done.
echo 'APT::Get::Download-Only "true";' | sudo tee "$settings-download" > /dev/null
if ! packages 75; then
  echo "::warning::The package mirror is slow. Going on with another one."
  # The list names the mirror of Azure first and the one of Ubuntu after it.
  if [[ -f /etc/apt/apt-mirrors.txt ]]; then sudo sed -i '/azure/d' /etc/apt/apt-mirrors.txt; fi
  packages 300
fi
sudo rm "$settings-download"
packages 0
"${playwright[@]}" install --only-shell "$browser"

# The cache action runs as this user, and needs neither the lock nor the unfinished files.
sudo rm -rf "$cache/partial" "$cache/lock"
sudo chown -R "$(id -u):$(id -g)" "$cache"
