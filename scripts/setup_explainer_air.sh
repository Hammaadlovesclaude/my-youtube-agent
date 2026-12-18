#!/bin/bash
# One-time setup of the nightly explainer job on the MacBook Air (run it ON the Air, as the user that owns the clone).
#   bash scripts/setup_explainer_air.sh
# Creates the Python 3.12 venv, downloads the voice models, and installs the LaunchAgent (daily 05:00 local time).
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
# The Air venv has no moviepy, so it takes a current Pillow (the repo pins <10 for moviepy, which has no 3.12 wheel). torch is the Apple-silicon (MPS) build.
uv pip install --python "$VENV/bin/python" "Pillow>=10" numpy soundfile requests "kokoro-onnx==0.4.7" \
    torch qwen-tts
uv pip install --python "$VENV/bin/python" pytest

echo "== Kokoro (fallback voice) model files"
KOKORO_DIR="${KOKORO_DIR:-$HOME/.cache/kokoro}"
mkdir -p "$KOKORO_DIR"
for f in kokoro-v1.0.onnx voices-v1.0.bin; do
  [ -s "$KOKORO_DIR/$f" ] || curl -L --fail -o "$KOKORO_DIR/$f" \
    "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/$f"
done

echo "== Qwen3-TTS model (about 4 GB, downloaded once)"
"$VENV/bin/python" - <<'PY'
from huggingface_hub import snapshot_download
print(snapshot_download("Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice"))
PY

echo "== Checks"
"$VENV/bin/python" -c "import PIL, numpy, soundfile, kokoro_onnx, torch, qwen_tts; print('python packages ok, MPS:', torch.backends.mps.is_available())"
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
  <dict><key>Hour</key><integer>5</integer><key>Minute</key><integer>0</integer></dict>
  <key>EnvironmentVariables</key>
  <dict>
    <key>PATH</key><string>$HOME/bin:$HOME/.local/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin</string>
    <key>HOME</key><string>$HOME</string>
  </dict>
  <key>StandardOutPath</key><string>$HOME/Library/Logs/explainer-nightly.launchd.log</string>
  <key>StandardErrorPath</key><string>$HOME/Library/Logs/explainer-nightly.launchd.log</string>
</dict>
</plist>
PLISTEOF
launchctl bootout "gui/$(id -u)/com.hammaad.explainer-nightly" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
echo "Installed. It runs every day at 05:00. Run it now with: launchctl kickstart -k gui/$(id -u)/com.hammaad.explainer-nightly"
echo "Log: ~/Library/Logs/explainer-nightly.log   Timings: ~/Library/Logs/explainer-timings.csv"
