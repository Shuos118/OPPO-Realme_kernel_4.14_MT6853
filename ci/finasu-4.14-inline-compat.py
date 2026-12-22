#!/usr/bin/env python3
"""
FinaSU 4.14 + SUSFS Inline 后处理：补齐 preinit runner 的两个 inline hook。

susfs_inline_hook_patches.sh 给 fs/exec.c 补了 sucompat 的 ksu_handle_* 调用点，
但 FinaSU 的 check_susfs_inline.sh 还要求：
  - ksu_setup_preinit_file()（在 do_execveat_common 开头，pid 1 的 selinux_setup）
  - ksu_preinit_handle_post_execveat()（exec_binprm 之后收尾）
本脚本在 susfs_inline_hook_patches.sh 之后执行，幂等。
"""
from pathlib import Path

PA = Path("fs/exec.c")

def subonce(s, old, new, what):
    if new in s:
        print(f"[ok]   fs/exec.c: {what} 已存在，跳过")
        return s
    n = s.count(old)
    if n != 1:
        raise SystemExit(f"[FAIL] fs/exec.c: {what} anchor 数量={n}")
    return s.replace(old, new, 1)

s = PA.read_text(encoding="utf-8")

s = subonce(s,
    "extern int ksu_handle_post_execveat_sucompat(int *fd, struct filename **filename_ptr, void *argv,\n"
    "\t\t\tvoid *envp, int *flags, int *retval);\n#endif\n",
    "extern int ksu_handle_post_execveat_sucompat(int *fd, struct filename **filename_ptr, void *argv,\n"
    "\t\t\tvoid *envp, int *flags, int *retval);\n"
    "extern int ksu_setup_preinit_file(struct filename **filename_ptr, struct user_arg_ptr *argv_user);\n"
    "extern int ksu_preinit_handle_post_execveat(int *fd, struct filename **filename_ptr,\n"
    "\t\t\t\tvoid *argv_user, void *envp_user,\n"
    "\t\t\t\tint *flags, int *retval, int *preinit_fd);\n#endif\n",
    "preinit extern 声明")

s = subonce(s,
    "\tbool is_su_session = false;\n#endif // #ifdef CONFIG_KSU_SUSFS\n",
    "\tbool is_su_session = false;\n"
    "#ifdef CONFIG_KSU_HOOK_SUSFS_INLINE\n"
    "\tbool is_ksu_preinit_session = false;\n"
    "\tint preinit_fd = 0;\n"
    "#endif // #ifdef CONFIG_KSU_HOOK_SUSFS_INLINE\n"
    "#endif // #ifdef CONFIG_KSU_SUSFS\n",
    "preinit 局部变量")

s = subonce(s,
    "\t\tis_su_session = !ksu_handle_execveat_sucompat(&fd, &filename, &argv, &envp, &flags);\n"
    "\t}\n"
    "orig_flow:\n"
    "#endif\n",
    "\t\tis_su_session = !ksu_handle_execveat_sucompat(&fd, &filename, &argv, &envp, &flags);\n"
    "\t}\n"
    "#ifdef CONFIG_KSU_HOOK_SUSFS_INLINE\n"
    "\tif (unlikely(current->pid == 1) && !is_su_session) {\n"
    "\t\tif (fd == AT_FDCWD || !(flags & AT_EMPTY_PATH)) {\n"
    "\t\t\tpreinit_fd = ksu_setup_preinit_file(&filename, &argv);\n"
    "\t\t\tif (preinit_fd > 0)\n"
    "\t\t\t\tis_ksu_preinit_session = true;\n"
    "\t\t}\n"
    "\t}\n"
    "#endif // #ifdef CONFIG_KSU_HOOK_SUSFS_INLINE\n"
    "orig_flow:\n"
    "#endif\n",
    "ksu_setup_preinit_file 调用")

s = subonce(s,
    "\tretval = exec_binprm(bprm);\n"
    "\tif (retval < 0)\n"
    "\t\tgoto out;\n",
    "\tretval = exec_binprm(bprm);\n"
    "#ifdef CONFIG_KSU_HOOK_SUSFS_INLINE\n"
    "\tif (unlikely(is_ksu_preinit_session)) {\n"
    "\t\tif (ksu_preinit_handle_post_execveat(&fd, &filename, &argv, &envp, &flags, &retval, &preinit_fd))\n"
    "\t\t\tpr_err(\"preinit: direct exec failed (%d), booting without preinit\\n\", retval);\n"
    "\t\tis_ksu_preinit_session = false;\n"
    "\t}\n"
    "#endif // #ifdef CONFIG_KSU_HOOK_SUSFS_INLINE\n"
    "\tif (retval < 0)\n"
    "\t\tgoto out;\n",
    "ksu_preinit_handle_post_execveat 调用")

PA.write_text(s, encoding="utf-8")
print("[ok]   fs/exec.c: FinaSU 4.14 inline preinit hooks 完成")