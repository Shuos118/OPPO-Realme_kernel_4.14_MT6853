## sensor_vendor_fix.sh

风控 SDK 会统计 vendor 含 `AOSP` 的传感器数量（>3 判定模拟器）。HAL 缺融合传感器时
SensorService 会兜底注册 8 个 `AOSP` vendor 传感器，本脚本把 `libsensorservice.so`
里的 `AOSP` 等长改写为 `MTK!`，模块方式 systemless 挂载，不动 system 分区。

- `apply` 打补丁+生成模块 | `status` 查看计数 | `restore` 还原
- 64/32 位自动探测，SELinux 标签自动处理，重启生效
- 内核侧已内置 nanohub/sensorhub vendor 消毒，脚本管用户态，双层覆盖
- OTA 后：restore → 重启 → apply

***

## sensor_vendor_fix.sh

The risk control SDK will count the number of sensors in the vendor that contain "AOSP" (more than 3 indicates an emulator). When HAL lacks fused sensors,
SensorService will provide fallback registration for 8 `AOSP` vendor sensors, and this script handles `libsensorservice.so`.
Rename `AOSP` to `MTK!` in length, use a module-based systemless mounting approach, without modifying the system partition.

- `apply`: Apply patches and generate modules | `status`: View counts | `restore`: Restore
- 64/32-bit auto-detection, automatic handling of SELinux labels, takes effect after reboot.
The kernel side has built-in disinfection for nanohub/sensorhub vendors, with scripts managing user mode, providing dual-layer coverage.
After OTA: Restore → Restart → Apply

***
