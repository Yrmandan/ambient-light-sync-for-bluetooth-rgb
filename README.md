# DeskSync — Ambient Screen Light for Bluetooth RGB

[![Release](https://img.shields.io/github/v/release/Yrmandan/ambient-light-sync-for-bluetooth-rgb?style=flat-square)](https://github.com/Yrmandan/ambient-light-sync-for-bluetooth-rgb/releases/latest)
[![Download Zip](https://img.shields.io/badge/Download-DeskSync.zip-brightgreen?style=flat-square&logo=windows)](https://github.com/Yrmandan/ambient-light-sync-for-bluetooth-rgb/releases/latest/download/DeskSync-v1.1.0-Windows.zip)

**DeskSync** is a lightweight Windows application that captures whatever is displayed on your monitor in real time and instantly mirrors the colors onto your Bluetooth RGB light strip behind your desk.

---

### 💡 What is DeskSync for?
- **Real-Time Screen Ambilight**: Reads the colors playing on your screen (games like *Valorant*, *GTA*, *Cyberpunk*, YouTube videos, movies) and synchronizes your LED light strip to match them in ultra-low latency (~35–45ms).
- **No Expensive Hardware Needed**: Turn any budget Bluetooth Low Energy (BLE) analog 5050 RGB light strip (Lotus Lantern / ELK-BLEDOB) into an Ambilight setup without buying costly HDMI sync boxes or Raspberry Pi setups.
- **Hardware Color Calibration**: Fixes physical LED imbalances so White looks pure clean white (not cold blue/cyan), Yellow looks warm and golden, and Pinks and Violets look rich and accurate.
- **Zero Distraction**: Runs quietly in the Windows System Tray with almost zero CPU usage (<0.5% in Performance mode) and no mouse cursor flickering.

---

## 🚀 Quick Start (No Python Required)

1. Download **[DeskSync-v1.1.0-Windows.zip](https://github.com/Yrmandan/ambient-light-sync-for-bluetooth-rgb/releases/latest/download/DeskSync-v1.1.0-Windows.zip)** (Recommended Portable Package).
2. Extract the zip folder anywhere on your PC.
3. Double-click `DeskSync.exe`.
4. The app connects automatically to your Bluetooth RGB controller and appears in the Windows System Tray.
5. Right-click the tray icon to choose modes or open the **Interactive Control Panel**.

*(Or download the standalone [DeskSync.exe](https://github.com/Yrmandan/ambient-light-sync-for-bluetooth-rgb/releases/latest/download/DeskSync.exe) directly).*

---

## ✨ Features

- **⚡ Ultra-Low Latency Screen Sync**:
  - Direct 0.1ms strided frame-buffer sampling (no full-frame image copying).
  - 5 configurable Capture Rates: **30 FPS (Gaming)**, **15 FPS (Smooth)**, **10 FPS (Balanced)**, **5 FPS (Performance - <0.5% CPU)**, and **1 FPS (Eco)**.
  - Adaptive rate-limited smoothing: transitions glide smoothly without jerky pops, while large scene cuts and explosions react in ~35–45ms.
  - Zero mouse cursor flickering via pure `SRCCOPY` screen grabbing.

- **🎨 Hardware Color Calibration Engine**:
  - Corrects spectral luminous efficacy differences on analog 5050 RGB strips:
    - **True Clean White (`255, 59, 59`)**: Eliminates the cold blue-cyan glare that usually plagues analog strips.
    - **True Warm Yellow (`255, 59, 0`)**: Compensates for overpowering green diodes.
    - **True Pink & Violet**: Balances intense blue diodes.
    - **Live Gain Tuning Sliders**: Fine-tune green/blue balance in real time.
    - **Hardware Pinout Support**: 1-click calibration for `RGB`, `BGR`, `GRB`, `RBG`, and `BRG` wiring.

- **🖥️ 3 Ambilight Color Profiles**:
  - **💥 Vibrant**: Saturated highlight extraction ($S^3$ weighting) that aggressively prioritizes games/movies while staying calm and neutral when scrolling code or text documents.
  - **🎬 Cinema**: Warm 3000K projector bias lighting (boosts warm red/orange, attenuates harsh cold blue by 50%).
  - **⚖️ Balanced**: True 1:1 natural screen color average.

- **🎛️ Interactive Control Panel**:
  - **Live 2D HSV Spectrum**: Hover or drag your mouse across the palette to stream colors directly to the strip in real time with 0 latency (no "OK" dialogs).
  - **Precision RGB Sliders**: Manual sliders for Red, Green, and Blue (0–255).
  - **Quick Presets**: 1-click calibrated swatches for True White, Pink, Yellow, Violet, Warm White, Red, Green, Blue, and Cyan.
  - **Lighting Effects**: Rainbow Cycle, Breathing Pulse, Strobe Flash, Candle / Flame Flicker, Police Pursuit, Party Lights, with variable speed slider (0.2x – 3.0x).

- **🪟 Windows System Tray**:
  - Runs in background with dynamic glowing bulb icon reflecting strip color.
  - One-click reconnection and live status indicators.

---

## 🛠️ Hardware Compatibility

Tested and optimized for:
- **Controller Name**: `ELK-BLEDOB` / Lotus Lantern variants
- **Service UUID**: `0000fff0-0000-1000-8000-00805f9b34fb`
- **GATT Characteristic**: `0000fff3-0000-1000-8000-00805f9b34fb` (`write-without-response`)
- **Protocol**: 9-byte packet structure:
  - Static Color: `7e 00 05 03 [R] [G] [B] 00 ef`
  - Turn ON: `7e 04 04 f0 00 01 ff 00 ef`

---

## 🚀 Installation & Usage

### 1. Requirements
- Windows 10 / 11
- Python 3.10+
- Bluetooth enabled on PC

### 2. Install Dependencies
```bash
git clone https://github.com/Yrmandan/ambient-light-sync-for-bluetooth-rgb.git
cd ambient-light-sync-for-bluetooth-rgb
pip install -r requirements.txt
```

*(Or install core packages directly)*:
```bash
pip install bleak pystray Pillow mss pytest
```

### 3. Launching
- Double-click **`start_ambient.bat`** (or run `pythonw run_ambient.pyw` for silent background mode).
- A glowing bulb icon will appear in your Windows System Tray.
- Right-click the tray icon and select **Open Control Panel...** to adjust colors, capture rate, and effects.

---

## 🧪 Running Tests

The test suite covers BLE packet encoding, color calibration algorithms, screen grabbing, and tray UI state management:

```bash
pytest
```
*86 tests passing.*

---

## 📄 License

MIT License. Feel free to use, modify, and distribute.
