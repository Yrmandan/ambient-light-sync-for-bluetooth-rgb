# Bluetooth RGB Ambient Screen Sync Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a Windows system tray ambient screen-sync application that captures display colors in real time and streams smooth RGB updates over Bluetooth Low Energy to a Lotus Lantern LED strip (`ELK-BLEDOB`).

**Architecture:** A multi-threaded architecture with a main thread running the Windows System Tray loop (`pystray`) and a background thread running an asynchronous loop (`asyncio`) coordinating high-speed screen captures (`mss`), smart color filtering/smoothing, and reliable BLE writes (`bleak`).

**Tech Stack:** Python 3.11, `bleak` (WinRT Bluetooth LE), `mss` (DirectX screen capture), `pystray` & `Pillow` (System tray & dynamic icon generation), `pytest`.

**Spec:** `docs/superpowers/specs/2026-10-30-bluetooth-screen-sync-design.md`

## Global Constraints
- Target Device Address: `BE:37:0C:00:3F:54`
- Protocol Service UUID: `0000fff0-0000-1000-8000-00805f9b34fb`
- Protocol Characteristic UUID: `0000fff3-0000-1000-8000-00805f9b34fb`
- Color Packet: `bytearray([0x7E, 0x00, 0x05, 0x03, r, g, b, 0x00, 0xEF])`
- Power ON Packet: `bytearray([0x7E, 0x04, 0x04, 0xF0, 0x00, 0x01, 0xFF, 0x00, 0xEF])`
- Screen sampling rate: ~15-20 Hz.
- EMA smoothing: $\alpha \approx 0.25$.

## Review Focus
- Disconnect recovery: When the BLE connection is lost (strip powered off), the controller must safely handle exceptions without crashing and continuously attempt reconnection in the background.
- Letterbox filtering: Cinema widescreen videos with black bars on top and bottom must not drag the ambient color down to black.
- Pure black screen handling: When the screen is entirely black, the light strip must transition to black/off rather than division by zero or stuck color.
- Thread communication safety: Tray UI callbacks modifying active state, brightness, or mode must do so thread-safely with the worker loop.
- Clean exit: Exiting the tray icon must stop capture, send an off or restore signal, disconnect cleanly, and terminate the process without hanging threads.

---

### Task 1: Bluetooth Controller (`src/ble_controller.py`)

**Files:**
- Create: `src/ble_controller.py`
- Test: `tests/test_ble_controller.py`

**Interfaces:**
- Produces: `class BLEController`:
  - `__init__(address: str = "BE:37:0C:00:3F:54", char_uuid: str = "0000fff3-0000-1000-8000-00805f9b34fb")`
  - `async connect() -> bool`
  - `async disconnect() -> None`
  - `async send_color(r: int, g: int, b: int) -> bool`
  - `async ensure_connected() -> bool`
  - `is_connected: bool` (property)
  - Helper functions: `make_color_packet(r: int, g: int, b: int) -> bytearray`, `make_turn_on_packet() -> bytearray`

- [ ] **Step 1: Write test for packet formatting and BLEController**
- [ ] **Step 2: Run test to verify it fails**
- [ ] **Step 3: Implement `src/ble_controller.py` with auto-reconnect and packet generation**
- [ ] **Step 4: Run test to verify it passes**
- [ ] **Step 5: Commit**

---

### Task 2: High-Speed Screen Grabber (`src/screen_grabber.py`)

**Files:**
- Create: `src/screen_grabber.py`
- Test: `tests/test_screen_grabber.py`

**Interfaces:**
- Produces: `class ScreenGrabber`:
  - `__init__(target_width: int = 32, target_height: int = 18)`
  - `grab_thumbnail() -> list[tuple[int, int, int]]` (returns list of RGB pixel tuples)
  - `close() -> None`

- [ ] **Step 1: Write test for screen grabbing and thumbnail extraction**
- [ ] **Step 2: Run test to verify it fails**
- [ ] **Step 3: Implement `src/screen_grabber.py` using `mss` and `Pillow`**
- [ ] **Step 4: Run test to verify it passes**
- [ ] **Step 5: Commit**

---

### Task 3: Color Extraction, Filtering & Smoothing Engine (`src/color_processor.py`)

**Files:**
- Create: `src/color_processor.py`
- Test: `tests/test_color_processor.py`

**Interfaces:**
- Produces: `class ColorProcessor`:
  - `__init__(alpha: float = 0.25, min_luminance: int = 30)`
  - `process_frame(pixels: list[tuple[int, int, int]], mode: str = "vibrant", brightness: float = 1.0) -> tuple[int, int, int]`
  - `reset() -> None`

- [ ] **Step 1: Write tests for black-exclusion, vibrancy boost, brightness scaling, and EMA smoothing**
- [ ] **Step 2: Run test to verify it fails**
- [ ] **Step 3: Implement `src/color_processor.py`**
- [ ] **Step 4: Run test to verify it passes**
- [ ] **Step 5: Commit**

---

### Task 4: System Tray UI & App State (`src/tray_app.py`)

**Files:**
- Create: `src/tray_app.py`
- Test: `tests/test_tray_app.py`

**Interfaces:**
- Produces:
  - `class AppState`:
    - `active: bool`
    - `mode: str` ("vibrant", "balanced", "cinema")
    - `brightness: float` (1.0, 0.75, 0.5, 0.25)
    - `is_connected: bool`
    - `should_exit: bool`
    - `request_reconnect: bool`
  - `class TrayApp`:
    - `__init__(state: AppState, on_exit_callback=None)`
    - `create_icon(color: tuple[int, int, int] = (255, 200, 0))`
    - `run()`
    - `stop()`

- [ ] **Step 1: Write tests for `AppState` thread-safe mutations and tray icon builder**
- [ ] **Step 2: Run test to verify it fails**
- [ ] **Step 3: Implement `src/tray_app.py` using `pystray` and `Pillow`**
- [ ] **Step 4: Run test to verify it passes**
- [ ] **Step 5: Commit**

---

### Task 5: Main Orchestration & Silent Launcher (`src/main.py`, `run_ambient.pyw`, `start_ambient.bat`)

**Files:**
- Create: `src/main.py`
- Create: `run_ambient.pyw`
- Create: `start_ambient.bat`
- Test: `tests/test_main_coordinator.py`

**Interfaces:**
- Consumes: `BLEController`, `ScreenGrabber`, `ColorProcessor`, `AppState`, `TrayApp`
- Produces:
  - `async def ambient_sync_loop(state: AppState, ble: BLEController, grabber: ScreenGrabber, processor: ColorProcessor)`
  - `def main()`

- [ ] **Step 1: Write mock-based integration test for `ambient_sync_loop`**
- [ ] **Step 2: Run test to verify it fails**
- [ ] **Step 3: Implement `src/main.py`, `run_ambient.pyw`, and `start_ambient.bat`**
- [ ] **Step 4: Run full test suite with `pytest`**
- [ ] **Step 5: Commit**
