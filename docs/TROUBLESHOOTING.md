# RŪVI Troubleshooting Guide

## Microphone Issues

1. **Verify PipeWire sees your microphone:**
   ```bash
   pactl list short sources
   ```
   Look for a non-`.monitor` source such as `alsa_input.pci-0000_00_1f.3.analog-stereo`.
2. **Test raw capture:**
   ```bash
   parecord --rate=16000 --channels=1 --format=s16le --raw --latency-msec=50 /tmp/test.pcm
   ```
   Press `Ctrl+C` after 2 seconds and verify `/tmp/test.pcm` is non-empty, then remove `/tmp/test.pcm`.
3. **Select a specific device:** Open **Settings → Voice → Microphone** and pick your hardware input device instead of `default`.

## Wayland & COSMIC Limitations

- **Global hotkeys:** Pure Wayland sessions do not allow applications to register arbitrary X11 global keyhooks. To bind a system-wide shortcut in COSMIC:
  1. Open **COSMIC Settings → Keyboard → Custom Shortcuts**.
  2. Add a shortcut pointing to `/home/devxmohit/.gemini/antigravity/scratch/ruvi-desktop/scripts/run.sh`.
- **Always-on-top / click-through:** Not enforced by Wayland clients on COSMIC; RŪVI runs as a normal floating/tiling-compatible Wayland window with system tray support.

## Speech / TTS Issues

- If `Vosk speech model is missing` appears, run `./scripts/download-models.sh`.
- If Piper voice is missing, RŪVI automatically falls back to `spd-say` (`speech-dispatcher`).
- If you want text-only mode, click **Voice On** in the header to mute spoken responses.
