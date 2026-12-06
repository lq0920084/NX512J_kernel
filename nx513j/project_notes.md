# Nubia NX513J kernel build: project notes

Last updated: 2026-12-05

## Current status

- **Device:** Nubia **NX513J** (Z9 Max, msm8939)
  - DT model "Qualcomm Technologies, Inc. MSM 8939 MTP", board-id `<8 1>`.
  - Stock ROM NX513J_7.12_ROW (Android 5.1.1).
  - Bootloader unlocked, TWRP installed, root via `adb shell su -c`.
- **Flashed to the boot partition:** `boot_work/boot-nx513j-b17-srcdt.img`, which is kernel build #17 plus a DTB built from source.
- **Working:**
  - Boot (5 minutes stable)
  - GPU (Adreno 405, GLES 3.0)
  - Touch
  - LPM (`sleep_disabled=N`)
  - WiFi (5GHz connection confirmed)
  - Camera (preview confirmed)
- **Not tested yet:** audio, Bluetooth, NFC, sensors in detail, charging, deep sleep and battery drain.
- Kernel source changes are **not committed** (`NX512J_kernel` git has a single commit, "nx512j").

## Build and flash procedure

```bash
# 1. Kernel build (docker, NDK r17c gcc 4.9, output in NX512J_kernel/out513)
cd ~/android
docker run --rm -u $(id -u):$(id -g) -v ~/android:/work nx512j-build bash /work/build513.sh > build513.log 2>&1

# 2. Strip the WiFi module (must be redone after every kernel rebuild: modversions)
docker run --rm -u $(id -u):$(id -g) -v ~/android:/work nx512j-build \
  /work/toolchains/android-ndk-r17c/toolchains/aarch64-linux-android-4.9/prebuilt/linux-x86_64/bin/aarch64-linux-android-strip \
  --strip-debug -o /work/boot_work/wlan.ko /work/NX512J_kernel/out513/drivers/staging/prima/wlan.ko

# 3. Pack the boot image (pack_dt = stock ramdisk/header + source-built QCDT dt.img)
cd ~/android/boot_work/pack_dt
cp ../../NX512J_kernel/out513/arch/arm64/boot/Image kernel
../magiskboot repack ../boot.img ../boot-new.img

# 4. Install the WiFi module on the phone
adb push ../wlan.ko /sdcard/wlan.ko
adb shell su -c "'mount -o remount,rw /system && cp /sdcard/wlan.ko /system/lib/modules/pronto/pronto_wlan.ko && chmod 644 /system/lib/modules/pronto/pronto_wlan.ko'"

# 5. Test with a temporary boot first, flash once it works
adb reboot bootloader
fastboot boot ../boot-new.img          # temporary, non-destructive
fastboot flash boot ../boot-new.img    # permanent
```

### DTB build

```bash
cd ~/android/NX512J_kernel
D=arch/arm/boot/dts/qcom
cpp -nostdinc -I $D -I arch/arm/boot/dts -I arch/arm/boot/dts/include -I include -undef -D__DTS__ \
    -x assembler-with-cpp $D/msm8939-mtp-NX513J.dts -o ../boot_work/dtbuild/nx513j.pre.dts
out513/scripts/dtc/dtc -O dtb -o ../boot_work/dtbuild/nx513j.dtb -b 0 ../boot_work/dtbuild/nx513j.pre.dts
cd ../boot_work
python3 dtbuild/mkqcdt.py pack513/extra dtbuild/nx513j.dtb dtbuild/dt-nx513j.img   # reuses stock QCDT v3 entries (msm-id 239/241/263)
cp dtbuild/dt-nx513j.img pack_dt/extra
```

## Main files (`~/android`)

| Path | Description |
|---|---|
| `build513.sh` | Build script: NX513J defconfig, disables debug/panic options, MODULE_SIG and download mode, builds `-m PRONTO_WLAN` |
| `NX512J_kernel/` | Kernel 3.10.49 source (output in `out513/`) |
| `ref/nubia8939/` | Reference tree: github.com/Bauuuuu/android_kernel_nubia_msm8939 (cm-14.1, sparse clone) |
| `boot_work/boot.img` | **Stock** boot image (md5 575c8291cfb3f0f92378312e3eb0589e) |
| `boot_work/boot-nx513j-b17-srcdt.img` | **Currently flashed** (#17 + source DT) |
| `boot_work/boot-nx513j-b12-stockdt.img` | Earlier working image (#12 + stock DT, no camera fix) |
| `boot_work/pack513/` | Unpacked stock image (`extra` = stock QCDT dt.img) |
| `boot_work/pack_dt/` | Packing dir with the source-built DT |
| `boot_work/dtbuild/` | DTB build output, `mkqcdt.py`, decompiled DTs for comparison |
| `boot_work/dtbs/dt0.dts` | Decompiled stock DTB |
| `boot_work/wlan.ko` | Stripped WiFi module for #17 |
| `boot_work/capture5.sh`, `capture6.sh` | Temporary boot plus log capture and stability check |
| `boot_work/camtest.sh` | Reconnects adb, opens the camera, saves dmesg/logcat/screenshot |

## Kernel source changes (uncommitted; `git status` in `NX512J_kernel`)

### Boot stability
- `drivers/soc/qcom/scm.c`: **zero x6/r6 in the SMC asm** (ARMv8 SMC32). Without it TZ returns -13 and GPU, bootanim etc. fail.
- `drivers/platform/msm/msm_bus/msm_bus_of.c`: `msm_bus_cl_clear_pdata()` is now a no-op (the memory is devm-allocated; freeing it caused a vidc slab panic).
- `drivers/power/reset/msm-poweroff.c`: `download_mode = 0` (no dload on crash; reboots instead).
- `drivers/clk/qcom/clock-gcc-8936.c` and `include/dt-bindings/clock/msm-clocks-8936.h`: added `gcc_oxili_timer_clk` (0x1180db06, CBCR 0x59040) for kgsl `rbbmtimer_clk`.

### LPM (crash right after boot_completed)
- `drivers/cpuidle/lpm-workarounds.c/.h`: reads DT `qcom,lpm-wa-skip-l2-spm` and adds `lpm_wa_get_skip_l2_spm()`.
- `drivers/cpuidle/lpm-levels.c`: when that flag is set, sets only the L2 SPM address (TZ owns the enable bit).
- `drivers/soc/qcom/spm_devices.c` and `include/soc/qcom/spm.h`: added `msm_spm_config_low_power_mode_addr()`.

### Venus (video)
- `drivers/media/platform/msm/vidc/venus_hfi.c`: votes passive buses (venus-arm9-ddr) through `venus_hfi_vote_passive_buses()`.
- `drivers/media/platform/msm/vidc/msm_vidc_res_parse.c`: allows `bus-configs = 0`.

### WiFi (prima/pronto)
- `drivers/staging/prima/` (new, copied from the reference tree), wired in through `drivers/staging/Kconfig` and `Makefile`.
  - Kbuild defines `IEEE80211_CHAN_INDOOR_ONLY=0`.
- `drivers/net/wireless/wcnss/wcnss_wlan.c`, `wcnss_vreg.c` and `include/linux/wcnss_wlan.h`: replaced with the reference versions.
  - In `wcnss_vreg.c` the pronto-v2 vddmx is changed to `1287500` uV.
- `include/net/cfg80211.h`: vendor command `doit` takes `const void *data`.
- Built as a **module**, installed at `/system/lib/modules/pronto/pronto_wlan.ko` (`wlan.ko` is a symlink to it).

### Camera
- `drivers/media/platform/msm/camera_v2/isp/*`: replaced with the reference `isp` directory.
- `drivers/media/platform/msm/camera_v2/msm_sd.h`: added `MSM_SD_NOTIFY_FREEZE`.
- `include/media/msmb_isp.h`: **matched the struct layout to the stock camera HAL ABI.** The HAL sends a 104-byte `msm_vfe_input_cfg`.
  - Added `struct msm_vfe_camif_subsample_cfg` (4 words: period, pattern, sof_counter_step, vendor_reserved) after `camif_input` in `msm_vfe_camif_cfg`.
  - `input_pix_clk` stays `uint32_t`. Layout verified from a raw hex dump: input_format at 0x5c, input_src at 0x60, pix_clk at 0x64.
  - Also includes the reference header additions (PDAF bit, EVERY_9..15FRAME, compat event_data32, and so on).
  - `msm_isp_util.c`: the "Invalid ISP command" log now prints the cmd value.

### DT
- `arch/arm/boot/dts/qcom/msm8939-mtp-NX513J.dts`: appended a `qcom,lpm-workarounds` node (`qcom,lpm-wa-skip-l2-spm`).
- Remaining differences from the stock DT (the source DT has no `qcom,mincpubw`):
  - CPU frequency tables (stock has more top frequencies)
  - CPR fuse settings
  - The kgsl `rbbmtimer_clk` clock entry
  - The wcnss `snoc_qosgen` clock
  - venus-arm9 bus client
- Everything currently works, but check this list if performance or power problems appear.

## Phone-side state and restore steps

- `/system/lib/modules/pronto/pronto_wlan.ko` is **our #17 module**. The stock one is backed up as `pronto_wlan.ko.stock` in the same dir.
- To go back to the stock kernel: `fastboot flash boot boot_work/boot.img` and restore `pronto_wlan.ko.stock` to `pronto_wlan.ko`.

## Notes and pitfalls

- USB IDs:
  - `19d2:ffae` (QHSUSB__BULK) means the phone crashed into dload mode; long-press power to get out.
  - `19d2:ffc1` means fastboot; `19d2:ffcf` means adb.
- After a USB re-enumeration the adb server loses the device; run `adb kill-server; adb start-server`.
- After a crash, Android runs a full dex2oat (about 12 minutes). It looks like a hang on the boot animation but finishes.
- Camera tests must be run with the screen on; otherwise the app stops the preview right away.
- dmesg shows `stats_port_event: sanity fail`, `msm_cci/csid_init: Failed in getting TOP gdscr regulator handle` and imx214 EEPROM read failures. None of them are fatal.

## Next candidates

1. Test audio (sound card probe retries were seen in the logs), Bluetooth, NFC and sensors.
2. Check charging, deep sleep and battery drain.
3. Review whether to port the stock DT's CPU top frequencies and CPR settings into the source DT.
4. Commit the source changes to git, with a branch and split commits.
