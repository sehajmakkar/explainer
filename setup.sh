#!/bin/zsh
# One-time setup on a new Mac (needs Homebrew). Safe to run again.
set -e
cd "${0:A:h}"
brew install cairo pkg-config ffmpeg uv ollama
[ -d .venv ] || uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt
mkdir -p models
B=https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0
for f in kokoro-v1.0.onnx voices-v1.0.bin; do [ -f models/$f ] || curl -fL -o models/$f $B/$f; done
echo "Ready. For the local model (6.6 GB), also run: ollama serve & ollama pull qwen3.5:9b"
