#!/bin/bash
# One-time setup of the nightly explainer job on the MacBook Air (run it ON the Air, as the user that owns the clone).
#   bash scripts/setup_explainer_air.sh
# Creates the Python 3.12 venv, downloads the Kokoro fallback voice, and installs the LaunchAgent (daily 05:00 local time).
# The main narration (Qwen3-TTS) is made on GitHub's runner, so the Air needs no torch and no 4 GB model.
set -euo pipefail

REPO="${EXPLAINER_REPO:-$HOME/Developer/my-youtube-agent}"
VENV="$REPO/.venv-explainer"
export PATH="$HOME/bin:$HOME/.local/bin:$PATH"
cd "$REPO"

command -v uv >/dev/null || { echo "uv not found in ~/.local/bin"; exit 1; }
command -v gh >/dev/null || { echo "gh not found in ~/bin"; exit 1; }
[ -x "$HOME/bin/ffmpeg" ] || { echo "~/bin/ffmpeg not found"; exit 1; }
[ -x "$HOME/Applications/Blender.app/Contents/MacOS/Blender" ] || { echo "Blender not found in ~/Applications"; exit 1; }

echo "== Python 3.12 venv"
[ -x "$VENV/bin/python" ] || uv venv --python 3.12 "$VENV"
# The Air venv has no moviepy, so it takes a current Pillow (the repo pins <10 for moviepy, which has no 3.12 wheel).
uv pip install --python "$VENV/bin/python" "Pillow>=10" numpy soundfile requests "kokoro-onnx==0.4.7"
uv pip install --python "$VENV/bin/python" pytest

echo "== Kokoro (fallback voice) model files"
KOKORO_DIR="${KOKORO_DIR:-$HOME/.cache/kokoro}"
mkdir -p "$KOKORO_DIR"
for f in kokoro-v1.0.onnx voices-v1.0.bin; do
  [ -s "$KOKORO_DIR/$f" ] || curl -L --fail -o "$KOKORO_DIR/$f" \
    "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/$f"
done

echo "== Checks"
"$VENV/bin/python" -c "import PIL, numpy, soundfile, kokoro_onnx; print('python packages ok')"
"$HOME/bin/ffmpeg" -version | head -1
"$HOME/Applications/Blender.app/Contents/MacOS/Blender" --version | head -1
gh auth status

echo "== LaunchAgent"
PLIST="$HOME/Library/LaunchAgents/com.hammaad.explainer-nightly.plist"
mkdir -p "$HOME/Library/LaunchAgents" "$HOME/Library/Logs"
cat > "$PLIST" <<PLISTEOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>com.hammaad.explainer-nightly</string>
  <key>ProgramArguments</key>
  <array><string>/bin/bash</string><string>$REPO/scripts/explainer_nightly.sh</string></array>
  <key>StartCalendarInterval</key>
  <array>
    <dict><key>Hour</key><integer>5</integer><key>Minute</key><integer>0</integer></dict>
    <dict><key>Hour</key><integer>15</integer><key>Minute</key><integer>0</integer></dict>
  </array>
  <key>EnvironmentVariables</key>
  <dict>
    <key>PATH</key><string>$HOME/bin:$HOME/.local/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin</string>
    <key>HOME</key><string>$HOME</string>
  </dict>
  <key>Nice</key><integer>10</integer>
  <key>StandardOutPath</key><string>$HOME/Library/Logs/explainer-nightly.launchd.log</string>
  <key>StandardErrorPath</key><string>$HOME/Library/Logs/explainer-nightly.launchd.log</string>
</dict>
</plist>
PLISTEOF
launchctl bootout "gui/$(id -u)/com.hammaad.explainer-nightly" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
echo "Installed. It runs every day at 05:00, and again at 15:00 only if the day's video did not go up. Run it now with: launchctl kickstart -k gui/$(id -u)/com.hammaad.explainer-nightly"
echo "Log: ~/Library/Logs/explainer-nightly.log   Timings: ~/Library/Logs/explainer-timings.csv"
