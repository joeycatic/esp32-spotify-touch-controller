> **Demo video placeholder.** Owner footage will go here.

<div align="center">
  <h1>ESP32 Spotify Touch Controller</h1>
  <p>A standalone touchscreen remote for Spotify Connect, built for the Waveshare ESP32-S3-Touch-LCD-7B.</p>
  <p>
    <a href="https://github.com/joeycatic/esp32-spotify-touch-controller/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/joeycatic/esp32-spotify-touch-controller/actions/workflows/ci.yml/badge.svg"></a>
    <a href="LICENSE"><img alt="MIT License" src="https://img.shields.io/badge/license-MIT-blue.svg"></a>
    <img alt="Board: Waveshare ESP32-S3-Touch-LCD-7B" src="https://img.shields.io/badge/board-Waveshare%207B-1f6feb">
    <img alt="Status: release candidate" src="https://img.shields.io/badge/status-release%20candidate-orange">
  </p>
</div>

**Why this project?** After one-time USB setup, the 7B connects directly to Wi-Fi and Spotify without a computer, Raspberry Pi, or cloud relay. It controls a separate Spotify Connect device. **The ESP32 does not play audio.**

## At a glance

| | Details |
| --- | --- |
| **Board** | [Waveshare ESP32-S3-Touch-LCD-7B (SKU 31726)](https://www.waveshare.com/esp32-s3-lcd-7b.htm?sku=31726), 1024 × 600 touchscreen |
| **Playback** | Controls Spotify on a phone, computer, speaker, TV, or other Spotify Connect device |
| **Network** | 2.4 GHz Wi-Fi and internet access |
| **Account** | Spotify Premium and your own Spotify developer app. Development Mode (Personal) supports up to five allowlisted users. |
| **Setup** | USB-C data cable, Chrome or Edge for browser flashing, and a standalone provisioning executable |

**Release candidate.** On one physical 7B, the display, touch, playback controls, library, artwork loading, provisioning, and Wi-Fi recovery have been checked. A one-hour Spotify playback soak completed on **November 7, 2026** with a stable display and no recorded reset or panic. The prebuilt flashing and standalone provisioning path is **UNVERIFIED ON HARDWARE**. See the [hardware checklist](docs/hardware-checklist.md) for results and remaining checks.

## Quick start (no toolchain)

You need Spotify Premium, your own Spotify developer app, and 2.4 GHz Wi-Fi. Development Mode (Personal) supports up to five allowlisted users. [Spotify app requirements](https://developer.spotify.com/personal/documentation/web-api/concepts/apps)

1. Get the [Waveshare 7B touchscreen, SKU 31726](https://www.waveshare.com/esp32-s3-lcd-7b.htm?sku=31726), and a USB-C data cable.
2. Sign in to the [Spotify Developer Dashboard](https://developer.spotify.com/dashboard) with your Premium account. Create an app for personal use, select **Web API** if prompted, and add this exact redirect URI.

   ```text
   http://127.0.0.1:8765/callback
   ```

   Save the app, allowlist the account you’ll use under **User Management**, and copy the app’s **Client ID**. The provisioner uses PKCE and requires only the Client ID.

3. Open the [7B flasher](https://joeycatic.github.io/esp32-spotify-touch-controller/flash/) in desktop Chrome or Edge. Connect **UART1 / USB TO UART**, set its DIP switch to route the CH343 adapter to the ESP32, and follow the fresh install instructions. Flashing replaces the Waveshare demo. The page also has a terminal fallback and a checked update command for an already provisioned 7B. After flashing, disconnect all power for ten seconds and reconnect UART1.
4. Download the [standalone provisioner for your computer](docs/setup.md#provision-using-a-release-executable) from the same GitHub release as the firmware. Run it from a terminal, enter your Client ID and Wi-Fi details, and approve Spotify access in the browser. Wait for the board to accept setup and restart.
5. Open Spotify on a phone, computer, speaker, or another Spotify Connect device and play a song. The controller will pick up the session. Tap **Devices** to choose an audio output.

For serial and account troubleshooting, reset, and recovery, see the [setup guide](docs/setup.md).

## What it can do

- Control playback, seek, volume, shuffle, and repeat.
- Choose a Spotify Connect output and transfer playback to it.
- Browse playlists, songs, and Liked Songs. View the up-next queue and add songs to it.
- Save or remove the playing track or episode from your Spotify library.
- Show album art, load playlist thumbnails as needed, and open the current Spotify item with a QR code.
- Recover setup from the touchscreen or USB serial if Wi-Fi or Spotify authorization needs to be changed.

## Touch controls

| Action | How |
| --- | --- |
| Open the library | Tap **Library** in the bottom navigation or swipe up |
| Change track | Swipe left or right on Now Playing, or use the playback controls |
| Browse a playlist | Tap it; some playlists are play-only because of Spotify development-mode access limits |
| Choose an audio output | Tap **Devices** or the device name in the top bar |
| Adjust volume | Tap **Volume**, then use the slider |
| Seek | Drag the progress bar and release |
| Save or remove the playing item | Tap the checkmark beside its title; available for tracks and episodes, not local files |
| Open the current Spotify item | Tap **QR** or the Spotify attribution |
| Return to the previous view | Use the back arrow or swipe down |

The gear menu opens diagnostics, the four-corner touch test, and setup reset. Hold **Reset setup** for three seconds to erase the saved configuration.

## Known limits

- Spotify development mode may hide tracks in followed playlists that you neither own nor collaborate on. These playlists remain available as play-only entries.
- Liked Songs playback queues the selected item and up to 49 currently loaded following songs.
- Global search, playlist editing, lyrics, podcast-library browsing, camera, sensors, and battery operation are outside this release.

## Security and credentials

The provisioning utility requests access with OAuth PKCE, uses verified HTTPS, and does not use a Spotify client secret. Wi-Fi details, the Spotify Client ID, and the refresh token are stored in versioned NVS slots on the ESP32; access tokens are held in RAM. **Flash encryption and secure boot are not enabled**, so someone with physical access and suitable equipment may be able to extract stored credentials. Never commit or share provisioning data, tokens, or Wi-Fi passwords. See [architecture and security](docs/architecture.md) for details.

## Developing

Use Linux, macOS, or WSL with Python 3, `curl`, `tar`, `git`, and `g++`. The source-built ESP-IDF **v5.5.5** target rebuilds the SDK with the 7B display’s memory settings. Use it for firmware flashed to a 7B. `make build` uses the faster Arduino CLI compile for development. Follow the [setup guide](docs/setup.md) for installation, the verified-backup flash procedure, and Windows PowerShell equivalents.

| Command | Purpose |
| --- | --- |
| `make doctor` | Diagnose the source-build tools, ESP-IDF environment, and Linux UART1 access |
| `make bootstrap` | Install pinned Arduino libraries and the local provisioning environment |
| `make test` | Run native C++ and Python checks |
| `make build` | Compile the development target using Arduino CLI |
| `make build-idf` | Build the recommended 7B firmware with source-built ESP-IDF |
| `make flash-idf` | Flash the source-built firmware using the checked procedure |
| `make provision` | Configure Spotify and Wi-Fi over USB serial |
| `make monitor` | Open the sanitized 115200-baud serial monitor |

Read [contributing](CONTRIBUTING.md) before opening a pull request. Report security issues privately using [SECURITY.md](SECURITY.md).

## License

Released under the [MIT License](LICENSE).
