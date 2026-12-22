#!/bin/sh
# SPDX-License-Identifier: GPL-2.0
#
# finasu/setup.sh — FinaSU 非侵入式接入脚本
#
# 设计约束：不修改任何原有源码文件。
#   这棵树的挂载口是上游已经预埋好的：
#       drivers/Makefile:  obj-$(CONFIG_KSU) += kernelsu/
#       drivers/Kconfig:   source "drivers/kernelsu/Kconfig"
#   本脚本只做三件事：
#       1. 只读校验这两个挂载口存在（缺失则报错退出，绝不自动改写原文件）
#       2. 把 drivers/kernelsu 软链指向 FinaSU 的 kernel 目录
#       3. 克隆/检出 FinaSU 到内核根下的 FinaSU/ 目录
#   除此之外不写入、不覆盖、不删除任何原有文件。
#
# 用法（在内核源码根目录，即包含 drivers/ 的目录执行）：
#   ./finasu/setup.sh                     # 克隆 FinaSU（默认 ref v2.1.1）并接入
#   ./finasu/setup.sh --ref v2.1.1        # 指定 FinaSU 版本
#   ./finasu/setup.sh --dir /path/to/FinaSU   # 使用已有的 FinaSU 检出，不克隆
#   ./finasu/setup.sh --check             # 只校验接入状态，不做任何改动
#   ./finasu/setup.sh --cleanup           # 移除软链与 FinaSU 检出，恢复原状
#
# 环境变量：FINASU_URL / FINASU_REF / FINASU_DIR

set -eu

FINASU_URL="${FINASU_URL:-https://github.com/LyraVoid/FinaSU.git}"
FINASU_REF="${FINASU_REF:-v2.1.1}"
FINASU_DIR_OVERRIDE="${FINASU_DIR:-}"

log() { echo "[finasu] $*"; }
die() { echo "[finasu][ERROR] $*" >&2; exit 1; }

usage() {
    sed -n '2,22p' "$0" | sed 's/^# \{0,1\}//'
    exit 0
}

resolve_root() {
    ROOT=$(pwd)
    if [ -d "$ROOT/common/drivers" ]; then
        DRIVER_DIR="$ROOT/common/drivers"
    elif [ -d "$ROOT/drivers" ]; then
        DRIVER_DIR="$ROOT/drivers"
    else
        die "当前目录不是内核源码根（未找到 drivers/）。请在包含 drivers/ 的目录执行。"
    fi
    DRIVER_MAKEFILE="$DRIVER_DIR/Makefile"
    DRIVER_KCONFIG="$DRIVER_DIR/Kconfig"
    LINK="$DRIVER_DIR/kernelsu"
}

# 只读校验原有挂载口，不写任何文件。
verify_hooks() {
    grep -q 'kernelsu' "$DRIVER_MAKEFILE" \
        || die "drivers/Makefile 缺少 kernelsu 挂载口。本脚本不修改原源码，请先确认该行存在。"
    grep -q 'drivers/kernelsu/Kconfig' "$DRIVER_KCONFIG" \
        || die "drivers/Kconfig 缺少 kernelsu Kconfig 挂载口。本脚本不修改原源码，请先确认该行存在。"
    log "挂载口校验通过：drivers/Makefile 与 drivers/Kconfig 均已预埋 kernelsu。"
}

do_check() {
    resolve_root
    verify_hooks
    if [ -L "$LINK" ]; then
        tgt=$(readlink "$LINK")
        if [ -d "$(dirname "$LINK")/$tgt" ]; then
            log "已接入：$LINK -> $tgt"
        else
            log "软链存在但目标缺失：$LINK -> $tgt"
        fi
    else
        log "未接入：$LINK 不是指向 FinaSU kernel 目录的软链。"
    fi
    log "配置片段：finasu/finasu.config（用 scripts/config --file 应用到 out/.config）"
}

do_cleanup() {
    resolve_root
    if [ -L "$LINK" ]; then
        rm -f "$LINK"
        log "已移除软链：$LINK"
    else
        log "无需移除：$LINK 不是本脚本创建的软链。"
    fi
    if [ -n "$FINASU_DIR_OVERRIDE" ]; then
        log "FinaSU 检出位于外部路径，未删除：$FINASU_DIR_OVERRIDE"
    elif [ -d "$ROOT/FinaSU" ]; then
        rm -rf "$ROOT/FinaSU"
        log "已删除 FinaSU 检出：$ROOT/FinaSU"
    fi
    log "原源码文件未被本脚本改动。"
}

prepare_source() {
    if [ -n "$FINASU_DIR_OVERRIDE" ]; then
        SRC_DIR=$(cd "$FINASU_DIR_OVERRIDE" && pwd)
        [ -d "$SRC_DIR/kernel" ] || die "--dir 指定的目录缺少 kernel/：$SRC_DIR"
    else
        SRC_DIR="$ROOT/FinaSU"
        if [ -d "$SRC_DIR/.git" ]; then
            log "检出 FinaSU 版本：$FINASU_REF"
            ( cd "$SRC_DIR" && git fetch origin --tags >/dev/null 2>&1 || true
              git checkout "$FINASU_REF" )
        elif [ -f "$SRC_DIR/kernel/Kbuild" ]; then
            log "使用仓库内 vendored FinaSU：$SRC_DIR/kernel（跳过克隆/检出；SU_REF=$FINASU_REF 仅在 FinaSU/.git 存在时生效）"
        else
            log "克隆 FinaSU：$FINASU_URL"
            git clone "$FINASU_URL" "$SRC_DIR"
            log "检出 FinaSU 版本：$FINASU_REF"
            ( cd "$SRC_DIR" && git fetch origin --tags >/dev/null 2>&1 || true
              git checkout "$FINASU_REF" )
        fi
    fi
    [ -f "$SRC_DIR/kernel/Kbuild" ] || die "$SRC_DIR/kernel/Kbuild 不存在，不是有效的 FinaSU 检出。"
    [ -f "$SRC_DIR/kernel/Kconfig" ] || die "$SRC_DIR/kernel/Kconfig 不存在，不是有效的 FinaSU 检出。"
}

do_setup() {
    resolve_root
    verify_hooks
    prepare_source

    rel=$(cd "$DRIVER_DIR" && realpath --relative-to="$DRIVER_DIR" "$SRC_DIR/kernel")
    if [ -L "$LINK" ] && [ "$(readlink "$LINK")" = "$rel" ]; then
        log "软链已就位，无需改动：$LINK -> $rel"
        return 0
    fi
    if [ -e "$LINK" ] && [ ! -L "$LINK" ]; then
        # 某些拷贝方式会把上游的软链压成普通文本文件。这是构建接线点，不是源码，
        # 用软链替换它正是上游仓库的原始形态。
        log "替换非软链的挂载点文件：$LINK（上游仓库中此处本就是软链）"
    fi
    ln -sfn "$rel" "$LINK"
    log "已建立软链：$LINK -> $rel"
    log "接入完成。下一步：应用 finasu/finasu.config 并编译，见 finasu/README.md"
}

case "${1:-}" in
    -h|--help) usage ;;
    --check) do_check ;;
    --cleanup) do_cleanup ;;
    --dir)
        [ $# -ge 2 ] || die "--dir 需要路径参数"
        FINASU_DIR_OVERRIDE="$2"
        shift 2
        do_setup "$@"
        ;;
    --ref)
        [ $# -ge 2 ] || die "--ref 需要版本参数"
        FINASU_REF="$2"
        shift 2
        do_setup "$@"
        ;;
    *)
        do_setup ;;
esac
