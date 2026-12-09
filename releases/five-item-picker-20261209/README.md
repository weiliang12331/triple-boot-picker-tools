# Five-item UEFI Picker — 2026-12-09

Production source snapshot deployed to the previously authorized SanDisk USB. Main carousel: Windows, macOS, Ubuntu, FirPE, gear. Enter on gear opens install / safe / FirPE. Only the three operating systems can be persisted with Ctrl+Enter. Enter is one-shot; a readable key cancels the initial 15-second countdown.

Validated base EDID timing is preferred, followed by 2560×1600, 1920×1200, 1920×1080 and 1280×800. Larger countdown glyphs and an integrated gear tile retain RAM composition, dirty rectangles and the 60 Hz scheduling budget. GOP Blt does not guarantee vsync.

## Verification

- Native default: 54 cases; spring: 4,249 checks; motion: 26 groups / 2,780,875 checks.
- RAM rendering: four resolutions, 2,644 frames, 47,658 assertions, zero failures.
- Actual EFI in isolated QEMU: 24/24 menu cases.
- GRUB wrapper with stub OS dispatch: 5/5 cases.
- Continuous sampling: 259 raw samples, both five-item wrap directions, rapid reversal and default save; keyboard cancellation remained effective after 16,044 ms.
- USB update: only Picker replaced; 830 other protected files unchanged. Local and USB rollback backups retained.
- Exact unbuffered USB readback passed a separate 5/5 isolated GRUB verification.

Picker SHA256: `daa163d317903cf406620c96f7d02cca9e9fc496548139b983dfa5b94990bd50`.

No internal EFI, BCD, NVRAM, partition or boot order was modified. The host was not rebooted. QEMU uses private FAT images and OVMF variables, no real OS payloads or host disks. Physical display smoothness and actual OS boot remain hardware checks.

## Source snapshot usage

The C sources are built with Zig 0.14.1 targeting x86_64-uefi. Python build and test scripts preserve the audited workstation paths and require the existing local asset/compiler/OVMF/loader snapshots; this directory is not a standalone installer. Review and configure paths before reuse. Raw images, third-party binaries, USB identity/backup data, session records and large captures are intentionally not uploaded. The original build report records the source-to-EFI binding.
