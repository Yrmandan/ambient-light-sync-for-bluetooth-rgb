# Design Document: Bluetooth RGB Ambient Screen Sync (System Tray)

**Date**: 2026-10-30  
**Status**: Draft  
**Target Hardware**: Lotus Lantern / ELK-BLEDOB RGB LED Strip (`BE:37:0C:00:3F:54`)  
**Platform**: Windows 11 / 10  

---

## 1. Intent and Why
The user has an analog RGB light strip controlled via Bluetooth (Lotus Lantern app) and wants to use it as an ambient backlight (Ambilight) for their Windows PC. When watching videos, playing games, or browsing, the PC should capture the screen display in real time, extract the dominant ambient color, and stream color updates over Bluetooth Low Energy (BLE) to the light strip seamlessly from a quiet background System Tray utility.

---

## 2. Goals, Non-Goals, and Anti-Goals

### Goals
- **Real-Time Display Sync**: Continuously grab display frames, compute representative color, and update the strip at 10–20 Hz.
- **Hardware Compatibility**: Connect reliably to the user's Lotus Lantern controller (`ELK-BLEDOB`, address `BE:37:0C:00:3F:54`, characteristic `0xFFF3`) using verified 9-byte packet protocol.
- **System Tray Interface**: Run silently in the Windows system tray with a clean icon. Provide right-click options:
  - Toggle Syncing (Enable / Pause)
  - Color Modes (Vibrant / Balanced / Soft Cinema)
  - Brightness adjustment (100%, 75%, 50%, 25%)
  - Reconnect / Status
  - Exit
- **Visual Smoothness**: Apply Exponential Moving Average (EMA) smoothing between color transitions to prevent harsh flashing/strobing during rapid screen changes.
- **Low Resource Usage**: Consume minimal CPU (<1%) and GPU resources by downsampling screen capture efficiently via `mss` and `Pillow`/`numpy`.

### Non-Goals
- Per-LED multi-zone spatial addressability (the hardware is an analog RGB strip where all LEDs share one parallel color).
- Mobile phone app emulation or cloud synchronization (all operations run locally between the PC and the BLE controller).

### Anti-Goals
- Intrusive popups or terminal windows remaining open during regular daily usage.
- Hard freezing or crashing when Bluetooth connection temporarily drops (e.g. strip powered off at the wall); the app must handle disconnects gracefully with auto-reconnect.

---

## 3. Constraints
- **Hardware**: Standard 4-pin analog RGB LED strip powered by ELK-BLEDOB BLE controller.
- **Connection**: Bluetooth Low Energy (BLE) on Windows (using Python `bleak` with WinRT backend).
- **Concurrency**: BLE operations are asynchronous (`asyncio`), whereas System Tray (`pystray`) requires an event loop or dedicated thread. The app must cleanly bridge the background `asyncio` loop with the tray thread.

---

## 4. Approaches Considered

### Approach 1: Lightweight Console Runner with Hotkeys
- A Python CLI script run from Windows Terminal / PowerShell with keyboard hotkeys.
- *Trade-offs*: Fast to develop and lightweight, but leaves a terminal window open or requires command-line interaction.

### Approach 2: Windows System Tray Background App (Selected)
- A background process (`pystray` + `Pillow`) living in the notification tray near the clock.
- *Trade-offs*: Requires clean threading between the UI tray and the async BLE loop, but delivers a seamless native desktop experience without terminal clutter.
- *Why Selected*: The user specifically chose the System Tray app for unobtrusive daily use.

---

## 5. Technical Architecture & Decisions

### 5.1 Bluetooth Protocol (Verified in Spike)
- **Target Device**: Address `BE:37:0C:00:3F:54` (Name: `ELK-BLEDOB`).
- **GATT Service**: `0000fff0-0000-1000-8000-00805f9b34fb`
- **GATT Characteristic**: `0000fff3-0000-1000-8000-00805f9b34fb` (`write-without-response`).
- **Command Packets**:
  - Power ON: `7e 04 04 f0 00 01 ff 00 ef`
  - Set Color: `7e 00 05 03 [R] [G] [B] 00 ef`

### 5.2 Screen Capture & Color Algorithm
- **Capture**: `mss` library takes full desktop screenshots in ~5-10ms.
- **Downsampling**: Frame resized to a small 32x18 thumbnail.
- **Letterbox & Black Exclusion**: Pixels with very low luminance ($R+G+B < 30$) are filtered out so movie letterbox black bars do not darken the scene.
- **Vibrancy & Saturation Tuning**: Mode selectable:
  - *Vibrant*: Enhances color saturation so ambient light pops.
  - *Cinema / Balanced*: True screen average for natural ambient lighting.
- **Smoothing (EMA)**:
  $$C_{\text{display}} = \alpha \cdot C_{\text{target}} + (1 - \alpha) \cdot C_{\text{current}}$$
  where $\alpha \approx 0.25$ providing smooth ~150ms transitions.

### 5.3 System Tray & Threading Model
- **Thread 1 (Tray UI)**: `pystray.Icon` runs tray loop on main thread (required by Windows message pump).
- **Thread 2 (Worker Loop)**: Dedicated background thread running an `asyncio` event loop. It manages:
  - BLE connection lifecycle (connect, reconnect on disconnect).
  - Screen capture loop at ~15-20 Hz.
  - Thread-safe state communication (active/paused, mode, brightness, exit event).

---

## 6. What's Left to the Builder
- Selection of tray icon graphic (dynamically generated colored lightbulb icon using `Pillow` or custom asset).
- Default brightness and EMA smoothing parameter tuning for optimal visual comfort.
- Packaging a `.bat` or `.vbs` launcher / `.pyw` script so the user can start it on Windows boot or with a single double-click without showing a command prompt.
