#!/usr/bin/env python3
"""FinaSU 4.14 SUSFS Inline: boot-time gate for the inline entry points.

The upstream SUSFS inline patch compiles direct `ksu_handle_*` calls into
filesystem hot paths (e.g. vfs_statx).  Those paths run from the earliest
initcalls, long before kernelsu_init() has initialized ksu_cred / SELinux and
the allowlist.  Calling them this early dereferences an initialized security
blob and panics (`is_ksu_domain+0x80` <- `__ksu_is_allow_uid_for_current`).

Add a global `ksu_inline_hook_ready` that kernelsu_init() sets only after all
init has completed, and make every inline entry point return harmlessly while
the gate is closed.  Idempotent; run after susfs_inline_hook_patches.sh.
"""
from pathlib import Path


def patch(path, old, new, what):
    p = Path(path)
    s = p.read_text(encoding="utf-8")
    if new in s:
        print(f"[ok]   {path}: {what} 已存在，跳过")
        return
    n = s.count(old)
    if n != 1:
        raise SystemExit(f"[FAIL] {path}: {what} anchor 数量={n}")
    p.write_text(s.replace(old, new, 1), encoding="utf-8")


# 1) The gate itself + set it at the very end of kernelsu_init() on success.
patch("FinaSU/kernel/core/init.c",
      "bool ksu_hook_backend_ready;\n",
      "bool ksu_hook_backend_ready;\nbool ksu_inline_hook_ready;\n",
      "ksu_inline_hook_ready 定义")

patch("FinaSU/kernel/core/init.c",
      "#ifdef MODULE\n#ifndef CONFIG_KSU_DEBUG\n    kobject_del(&THIS_MODULE->mkobj.kobj);\n#endif\n#endif\n    return 0;\n}\n\nvoid __exit kernelsu_exit(void)",
      "#ifdef MODULE\n#ifndef CONFIG_KSU_DEBUG\n    kobject_del(&THIS_MODULE->mkobj.kobj);\n#endif\n#endif\n\n"
      "    /* Inline SUSFS hooks live in filesystem hot paths and can run from the earliest initcalls.\n"
      "     * Keep every handler inert until kernelsu_init() has finished all setup. */\n"
      "    if (READ_ONCE(ksu_hook_backend_ready))\n"
      "        WRITE_ONCE(ksu_inline_hook_ready, true);\n\n"
      "    return 0;\n}\n\nvoid __exit kernelsu_exit(void)",
      "kernelsu_init 末尾置位")

patch("FinaSU/kernel/include/ksu.h",
      "extern bool ksu_hook_backend_ready;\n",
      "extern bool ksu_hook_backend_ready;\nextern bool ksu_inline_hook_ready;\n",
      "ksu.h 声明")

# 2) The allowlist hot check that crashed in vfs_statx().
patch("FinaSU/kernel/policy/allowlist.c",
      "bool __ksu_is_allow_uid_for_current(uid_t uid)\n{\n    if (unlikely(uid == SHELL_UID) && !ksu_shell_su_allowed_for_current()) {",
      "bool __ksu_is_allow_uid_for_current(uid_t uid)\n{\n    if (unlikely(!READ_ONCE(ksu_inline_hook_ready)))\n        return false;\n\n    if (unlikely(uid == SHELL_UID) && !ksu_shell_su_allowed_for_current()) {",
      "__ksu_is_allow_uid_for_current 早启返回")

# 3) Inline handlers in extension/susfs.c.
patch("FinaSU/kernel/extension/susfs.c",
      "static int inline_handle_execveat(int *fd, struct filename **filename_ptr, struct user_arg_ptr *argv,\n                                  struct user_arg_ptr *envp, int *flags)\n{\n    struct ksu_sulog_pending_event *pending_root = NULL;",
      "static int inline_handle_execveat(int *fd, struct filename **filename_ptr, struct user_arg_ptr *argv,\n                                  struct user_arg_ptr *envp, int *flags)\n{\n    if (unlikely(!READ_ONCE(ksu_inline_hook_ready)))\n        return -EINVAL;\n\n    struct ksu_sulog_pending_event *pending_root = NULL;",
      "inline_handle_execveat 早启返回")

patch("FinaSU/kernel/extension/susfs.c",
      "int ksu_handle_post_execveat_sucompat(int *fd, struct filename **filename_ptr, void *argv, void *envp, int *flags,\n                                      int *retval)\n{\n    int ret;\n\n    if (retval && *retval < 0)",
      "int ksu_handle_post_execveat_sucompat(int *fd, struct filename **filename_ptr, void *argv, void *envp, int *flags,\n                                      int *retval)\n{\n    int ret;\n\n    if (unlikely(!READ_ONCE(ksu_inline_hook_ready)))\n        return 0;\n\n    if (retval && *retval < 0)",
      "ksu_handle_post_execveat_sucompat 早启返回")

patch("FinaSU/kernel/extension/susfs.c",
      "int ksu_handle_faccessat(int *dfd, struct filename **filename, int *mode, int *unused_flags)\n{\n    if (!inline_filename_valid(filename) || strcmp((*filename)->name, SU_PATH) || !inline_sucompat_allowed() ||",
      "int ksu_handle_faccessat(int *dfd, struct filename **filename, int *mode, int *unused_flags)\n{\n    if (unlikely(!READ_ONCE(ksu_inline_hook_ready)))\n        return 0;\n\n    if (!inline_filename_valid(filename) || strcmp((*filename)->name, SU_PATH) || !inline_sucompat_allowed() ||",
      "ksu_handle_faccessat 早启返回")

patch("FinaSU/kernel/extension/susfs.c",
      "void ksu_handle_sys_read(unsigned int fd)\n{\n    ksu_handle_init_rc_read(fd);",
      "void ksu_handle_sys_read(unsigned int fd)\n{\n    if (unlikely(!READ_ONCE(ksu_inline_hook_ready)))\n        return;\n\n    ksu_handle_init_rc_read(fd);",
      "ksu_handle_sys_read 早启返回")

patch("FinaSU/kernel/extension/susfs.c",
      "void ksu_handle_vfs_fstat(int fd, loff_t *size)\n{\n    if (size)\n        ksu_handle_init_rc_fstat(fd, size);",
      "void ksu_handle_vfs_fstat(int fd, loff_t *size)\n{\n    if (unlikely(!READ_ONCE(ksu_inline_hook_ready)))\n        return;\n\n    if (size)\n        ksu_handle_init_rc_fstat(fd, size);",
      "ksu_handle_vfs_fstat 早启返回")

patch("FinaSU/kernel/extension/susfs.c",
      "int ksu_handle_sys_reboot(int magic1, int magic2, unsigned int cmd, void __user **arg)\n{\n    if (magic1 != KSU_INSTALL_MAGIC1)",
      "int ksu_handle_sys_reboot(int magic1, int magic2, unsigned int cmd, void __user **arg)\n{\n    if (unlikely(!READ_ONCE(ksu_inline_hook_ready)))\n        return -EINVAL;\n\n    if (magic1 != KSU_INSTALL_MAGIC1)",
      "ksu_handle_sys_reboot 早启返回")

# 4) setresuid handler (syscall path) in hook/setuid_hook.c.
patch("FinaSU/kernel/hook/setuid_hook.c",
      '#include "policy/allowlist.h"\n#include "hook/setuid_hook.h"',
      '#include "policy/allowlist.h"\n#include "ksu.h"\n#include "hook/setuid_hook.h"',
      "setuid_hook.c include ksu.h")

patch("FinaSU/kernel/hook/setuid_hook.c",
      "int ksu_handle_setresuid(uid_t ruid, uid_t euid, uid_t suid)\n{\n    (void)suid;",
      "int ksu_handle_setresuid(uid_t ruid, uid_t euid, uid_t suid)\n{\n    if (unlikely(!READ_ONCE(ksu_inline_hook_ready)))\n        return 0;\n\n    (void)suid;",
      "ksu_handle_setresuid 早启返回")

# 5) input handler in runtime/ksud_integration.c.
patch("FinaSU/kernel/runtime/ksud_integration.c",
      "int ksu_handle_input_handle_event(unsigned int *type, unsigned int *code, int *value)\n{\n    if (READ_ONCE(input_hook_stopped))\n        return 0;",
      "int ksu_handle_input_handle_event(unsigned int *type, unsigned int *code, int *value)\n{\n    if (unlikely(!READ_ONCE(ksu_inline_hook_ready)))\n        return 0;\n\n    if (READ_ONCE(input_hook_stopped))\n        return 0;",
      "ksu_handle_input_handle_event 早启返回")

# 6) preinit direct-exec hooks in preinit/preinit.c.
patch("FinaSU/kernel/preinit/preinit.c",
      '#include "preinit/preinit.h"\n#include "runtime/ksud.h"',
      '#include "preinit/preinit.h"\n#include "ksu.h"\n#include "runtime/ksud.h"',
      "preinit.c include ksu.h")

patch("FinaSU/kernel/preinit/preinit.c",
      "{\n#ifndef CONFIG_KSU_HOOK_SUSFS_INLINE\n    return 0;\n#else\n    const char __user *arg;\n    struct filename *next;",
      "{\n#ifndef CONFIG_KSU_HOOK_SUSFS_INLINE\n    return 0;\n#else\n    if (unlikely(!READ_ONCE(ksu_inline_hook_ready)))\n        return 0;\n\n    const char __user *arg;\n    struct filename *next;",
      "ksu_setup_preinit_file 早启返回")

patch("FinaSU/kernel/preinit/preinit.c",
      "{\n#ifndef CONFIG_KSU_HOOK_SUSFS_INLINE\n    return 0;\n#else\n    int failed;\n\n    if (!direct_orig_filename || !direct_swapped_filename)",
      "{\n#ifndef CONFIG_KSU_HOOK_SUSFS_INLINE\n    return 0;\n#else\n    int failed;\n\n    if (unlikely(!READ_ONCE(ksu_inline_hook_ready)))\n        return 0;\n\n    if (!direct_orig_filename || !direct_swapped_filename)",
      "ksu_preinit_handle_post_execveat 早启返回")

print("[ok]   FinaSU 4.14 SUSFS inline boot-time gate 完成")