# Contributing

Thanks for helping improve the ESP32 Spotify Touch Controller.

## Development setup

Use Linux, macOS, or WSL with Python 3, `curl`, `tar`, `git`, and `g++`. From the repository root:

```bash
make bootstrap
make test
make build
```

The bootstrap command installs pinned tools under ignored repository directories.

For firmware that runs on a 7B, install ESP-IDF v5.5.5 and use `make build-idf`. Use `make flash-idf` with a verified device backup and `make provision` over UART1 for source-built testing. The [developer setup guide](docs/setup.md) covers platform prerequisites and the Windows PowerShell scripts. The [ESP-IDF build guide](firmware/idf/README.md) describes the memory settings used by the panel.

## Pull requests

- Keep each change focused and explain its user-visible effect.
- Run `make test` and `make build` before submitting. Run `make build-idf` for source-built firmware changes. CI compiles both targets.
- For changes to the hosted installer, run `npm ci --ignore-scripts` and `npm run lint` in `docs/flash`.
- Update documentation when setup, behavior, hardware support, or security assumptions change.
- Include physical test results for hardware-dependent changes and name the exact board revision and peripherals used.
- Do not commit generated build output, downloaded toolchains, local environments, or provisioning data.

## Bug reports

Use the bug report form and include reproducible steps, expected and actual behavior, board revision, build revision, and sanitized serial output. Never include Wi-Fi credentials, Spotify authorization codes, access tokens, refresh tokens, or client secrets.

## Hardware validation

Use the [hardware checklist](docs/hardware-checklist.md) for physical acceptance testing. Record results for the exact Waveshare ESP32-S3-Touch-LCD-7B revision tested. Mark untested hardware behavior **UNVERIFIED ON HARDWARE**.

## Releases and Pages

A pushed `v*` tag builds the 7B firmware and native setup tools, then publishes a GitHub Release. Tags containing `-rc` produce prereleases. Use the matching changelog heading, or leave the notes in Unreleased when testing with a scratch tag. Run `scripts/make-release-assets.sh v1.0.0-rc.4` after a local `make build-idf` to inspect the separate images and manifest without publishing. `sha256sum --check SHA256SUMS` verifies the generated checksums from inside `build/release-assets`.

To check standalone packaging before tagging, run CI manually with **Build and smoke-test the standalone release tools** selected. The workflow uploads the updater and provisioner for Linux, Apple silicon and Intel Macs, and Windows as CI artifacts.

For the first deployment, set **Settings → Pages → Build and deployment → Source** to **GitHub Actions**. The Deploy 7B flasher workflow can be run manually after Pages is enabled. It stages the newest compatible published release on the site, including prereleases. Verify a test tag from a fork and exercise the [physical setup checklist](docs/hardware-checklist.md#prebuilt-setup-acceptance) before relying on the public instructions.

## Security reports

Do not open a public issue for a vulnerability. Follow `SECURITY.md` instead.
