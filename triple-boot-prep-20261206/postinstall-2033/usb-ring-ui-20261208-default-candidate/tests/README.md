# Candidate QEMU tests

`candidate_qemu.py` runs the actual undeployed candidate EFI in QEMU/OVMF. It never reads G:, attaches a host volume/raw disk/physical USB device, starts an operating system, or changes host NVRAM. It creates a 128 MiB disposable FAT32 file image and a private copy of OVMF variables for each guest. Only candidate `test-results` receives generated files. QMP and the guest have no external network.

The normal image contains the exact candidate `stage/EFI/TribootRing/Picker.efi`, `assets.bin`, and `choice.env`; parameterized test cases replace only the environment bytes inside the test image. The only reused helper is the reviewed deterministic `usb-motion-ui-20261207/tests/fat_image.py`. Neither `verify_ring.py` nor any other original runner is imported or executed.

Use the bundled Python with Pillow, after the candidate owner confirms its build is ready:

```powershell
$python = 'D:\DSH\Data\Next\dsh-runtimes\dsh-next-primary-runtime\dependencies\python\python.exe'
$tests = 'D:\Administrator\MyDocuments\deepseek-harness\default-workspace\triple-boot-prep-20261206\postinstall-2033\usb-ring-ui-20261208-default-candidate\tests'
& $python -B "$tests\candidate_qemu.py" --case ctrl-enter --choice macos --ctrl right
& $python -B "$tests\run_candidate_suite.py"
```

The bounded suite runs Ctrl+Enter for Windows/macOS/Ubuntu with both Ctrl keys, a one-shot Enter away from saved macOS, save plus reboot of the same image and macOS timeout, tools rejection, invalid/legacy fallback, malformed/read-only environment rejection, and left/right motion capture. Each case writes a JSON report with candidate EFI/assets/source hashes, QEMU arguments, environment readback, diagnostics, and actual screenshots. The suite index lists all individual reports. A failed assertion exits nonzero but leaves the report/evidence intact.

Individual examples:

```powershell
& $python -B "$tests\candidate_qemu.py" --case plain-enter --choice macos
& $python -B "$tests\candidate_qemu.py" --case reboot-timeout --choice macos
& $python -B "$tests\candidate_qemu.py" --case tools-ctrl-enter --ctrl left --variant install
& $python -B "$tests\candidate_qemu.py" --case tools-ctrl-enter --ctrl right --variant safe
& $python -B "$tests\candidate_qemu.py" --case tools-ctrl-enter --ctrl right --variant firpe
& $python -B "$tests\candidate_qemu.py" --case fallback --variant legacy
& $python -B "$tests\candidate_qemu.py" --case fallback --variant invalid-default
& $python -B "$tests\candidate_qemu.py" --case malformed
& $python -B "$tests\candidate_qemu.py" --case readonly
& $python -B "$tests\candidate_qemu.py" --case motion-gif
```

The actual selected GOP mode may be 2560×1600 even though QEMU initially requests 1280×800. The readiness check requires colored tiles at all three carousel positions and a white center logo in consecutive complete frames, preventing the TianoCore boot logo from being mistaken for the picker. The saved-default assertion requires the real EFI to remain in the menu, then reads `triboot_choice=none` and the selected `triboot_default` from the FAT file after escaping.

The generated GIF uses actual QEMU framebuffer images captured while injecting right/left and reversal keys. It is retimed for viewing; it does not establish physical display FPS. These tests establish only isolated emulated EFI behavior, not physical-machine boot success. Actual GRUB wrapper/stub integration is covered by the separate candidate `integration-tests` owned by the wrapper reviewer; native parser/fault mocks are covered by the candidate owner's `native-tests`.

The older `isolated_default_test.py`, `selfcheck_isolation.py`, and `snapshot_from_test_image.py` were present from the previous resumed work and were read for reference. The current direct runner and suite do not import or execute them.
