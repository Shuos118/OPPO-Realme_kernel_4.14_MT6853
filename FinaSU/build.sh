#!/bin/sh
# SPDX-License-Identifier: GPL-2.0
#
# finasu/build.sh — FinaSU 内核构建脚本（MT6853 4.14 arm64）
#
# 职责：
#   1. 调 finasu/setup.sh 完成接入（软链 + FinaSU 检出）
#   2. 在独立构建目录 out/ 里应用 mt6853-ss_defconfig 与 finasu/finasu.config
#   3. 按现有 workflow 的同一套 clang/LLVM 参数编译
#   4. 产物 out/arch/arm64/boot/Image.gz-dtb 供 AnyKernel3 打包
#
# 原源码零改动：所有配置写入 O=out 的 out/.config，不回写 arch/arm64/configs/。
#
# 用法（在内核源码根目录执行）：
#   ./finasu/build.sh                 # Tracepoint 后端，常规构建
#   ./finasu/build.sh --susfs-inline  # SUSFS Inline 后端（需内核侧 SUSFS patch 已应用）
#   ./finasu/build.sh --ref v2.1.1    # 指定 FinaSU 版本
#   ./finasu/build.sh --jobs 16      # 指定并行度
#
# 环境变量：
#   CC_PREFIX    交叉工具链前缀（默认 aarch64-linux-android-）
#   KSU_EXPECTED_SIZE / KSU_EXPECTED_HASH / KSU_EXPECTED_SIZE2 / KSU_EXPECTED_HASH2
#               FinaSU Manager 签名校验值，见 finasu/README.md

set -eu

ROOT=$(pwd)
[ -d "$ROOT/drivers" ] || { echo "[finasu][ERROR] 请在内核源码根目录执行" >&2; exit 1; }

SUSFS_INLINE=0
FINASU_REF="${FINASU_REF:-v2.1.1}"
JOBS="${JOBS:-$(nproc)}"

while [ $# -gt 0 ]; do
    case "$1" in
        --susfs-inline) SUSFS_INLINE=1; shift ;;
        --ref) FINASU_REF="$2"; shift 2 ;;
        --jobs) JOBS="$2"; shift 2 ;;
        -h|--help) sed -n '2,20p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "[finasu][ERROR] 未知参数：$1" >&2; exit 2 ;;
    esac
done

echo "[finasu] 步骤 1/4：接入 FinaSU"
FINASU_REF="$FINASU_REF" ./finasu/setup.sh --ref "$FINASU_REF"

echo "[finasu] 步骤 2/4：应用配置到 out/.config"
mkdir -p out
make -C "$ROOT" O=out ARCH=arm64 mt6853-ss_defconfig >/dev/null

CFG="$ROOT/finasu/finasu.config"
grep -vE '^[[:space:]]*(#|$)' "$CFG" | while read -r line; do
    make -C "$ROOT" O=out ARCH=arm64 scripts/config --file out/.config --set-str "$line"
done

if [ "$SUSFS_INLINE" -eq 1 ]; then
    echo "[finasu] 启用 SUSFS Inline 后端"
    make -C "$ROOT" O=out ARCH=arm64 scripts/config --file out/.config \
        --enable KSU_SUSFS --enable KSU_HOOK_SUSFS_INLINE
else
    make -C "$ROOT" O=out ARCH=arm64 scripts/config --file out/.config \
        --disable KSU_SUSFS --disable KSU_HOOK_SUSFS_INLINE
fi

echo "[finasu] 步骤 3/4：olddefconfig 收敛"
make -C "$ROOT" O=out ARCH=arm64 olddefconfig >/dev/null

# 硬校验，避免配置没生效还继续编译
grep -qx 'CONFIG_KSU=y' out/.config || { echo "[finasu][ERROR] CONFIG_KSU 未生效" >&2; exit 1; }
grep -qx 'CONFIG_KPROBES=y' out/.config || { echo "[finasu][ERROR] CONFIG_KPROBES 未生效" >&2; exit 1; }
grep -qx 'CONFIG_KALLSYMS_ALL=y' out/.config || { echo "[finasu][ERROR] CONFIG_KALLSYMS_ALL 未生效" >&2; exit 1; }
if [ "$SUSFS_INLINE" -eq 1 ]; then
    grep -qx 'CONFIG_KSU_HOOK_SUSFS_INLINE=y' out/.config || { echo "[finasu][ERROR] SUSFS Inline 未生效" >&2; exit 1; }
fi

echo "[finasu] 步骤 4/4：编译（clang + LLD）"
MAKE_ARGS="O=out ARCH=arm64 CC=clang CLANG_TRIPLE=aarch64-linux-gnu- \
CROSS_COMPILE=aarch64-linux-android- CROSS_COMPILE_ARM32=arm-linux-androideabi- \
CFLAGS_KERNEL=-fintegrated-as CFLAGS_MODULE=-fintegrated-as \
LD=ld.lld AR=llvm-ar NM=llvm-nm OBJCOPY=llvm-objcopy OBJDUMP=llvm-objdump \
STRIP=llvm-strip KSU_REQUIRE_PREINIT=1"

# 签名校验值：仅在提供时传入，未提供则用 FinaSU Kbuild 内置默认值
SIGN_ARGS=""
[ -n "${KSU_EXPECTED_SIZE:-}" ] && SIGN_ARGS="$SIGN_ARGS KSU_EXPECTED_SIZE=$KSU_EXPECTED_SIZE"
[ -n "${KSU_EXPECTED_HASH:-}" ] && SIGN_ARGS="$SIGN_ARGS KSU_EXPECTED_HASH=$KSU_EXPECTED_HASH"
[ -n "${KSU_EXPECTED_SIZE2:-}" ] && SIGN_ARGS="$SIGN_ARGS KSU_EXPECTED_SIZE2=$KSU_EXPECTED_SIZE2"
[ -n "${KSU_EXPECTED_HASH2:-}" ] && SIGN_ARGS="$SIGN_ARGS KSU_EXPECTED_HASH2=$KSU_EXPECTED_HASH2"

make -C "$ROOT" -j"$JOBS" $MAKE_ARGS $SIGN_ARGS

echo "[finasu] 完成。产物：$ROOT/out/arch/arm64/boot/Image.gz-dtb"
echo "[finasu] 回退接入：./finasu/setup.sh --cleanup"
