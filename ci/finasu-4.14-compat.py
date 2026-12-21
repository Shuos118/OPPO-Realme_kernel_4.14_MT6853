#!/usr/bin/env python3
"""
FinaSU 在 Linux 4.14（非 GKI）上的头文件/内核 API 兼容修补。

在 workflow 的 "Setup KernelSU" 步骤里、FinaSU/setup.sh 之后执行：

    python3 ci/finasu-4.14-compat.py

FinaSU 的源码默认按较新的内核写：
  - 有几处 include 了 4.14 没有的 linux/*.h；
  - hook/lsm_hook.c 的 <6.12 分支按 hlist_head/hlist_node 写，4.14 的
    security_hook_list 是 list_head（next/prev），没有 first/pprev。
全部替换是幂等的，重复执行无副作用。
"""

import pathlib

KSU_KERNEL = pathlib.Path("FinaSU/kernel")

# (文件, 原 include, 4.14 可用的替代)
FIXES = [
    (
        "feature/sucompat.c",
        "#include <linux/pgtable.h>",
        "#include <asm/pgtable.h>",
    ),
    (
        "sulog/event.c",
        "#include <linux/minmax.h>",
        "#include <linux/kernel.h>",
    ),
    (
        "manager/apk_sign.c",
        "#include <linux/hex.h>",
        "/* 4.14: bin2hex 由 linux/kernel.h 提供，已 include */",
    ),
]

failed = 0
for rel, old, new in FIXES:
    path = KSU_KERNEL / rel
    src = path.read_text(encoding="utf-8")
    if new in src:
        print(f"[ok]   {rel}: 已修补，跳过")
        continue
    if old not in src:
        print(f"[FAIL] {rel}: 找不到 {old!r}")
        failed += 1
        continue
    path.write_text(src.replace(old, new, 1), encoding="utf-8")
    print(f"[ok]   {rel}: {old} -> {new}")

# lsm_hook.c：4.14 的 security_hook_list.list 是 struct list_head（next/prev），
# 没有新版 hlist_node 的 pprev / hlist_head 的 first。按 4.14 list API 改写。
lsm_path = KSU_KERNEL / "hook/lsm_hook.c"
lsm = lsm_path.read_text(encoding="utf-8")
pairs = [
    (
        "    struct hlist_head *head;\n",
        "    struct list_head *head;\n    /* KSU_4_14_LSM_HOOK_LIST_API */\n",
    ),
    ("    head = (struct hlist_head *)heads_addr;\n", "    head = (struct list_head *)heads_addr;\n"),
    (
        "    struct hlist_head *head_end = (struct hlist_head *)(heads_addr + heads_size);\n",
        "    struct list_head *head_end = (struct list_head *)(heads_addr + heads_size);\n",
    ),
    ("        hlist_for_each_entry (entry, head, list) {\n", "        list_for_each_entry (entry, head, list) {\n"),
    (
        "if (head < (struct hlist_head *)heads_addr || head >= head_end) {",
        "if (head < (struct list_head *)heads_addr || head >= head_end) {",
    ),
    (
        "                if (head->first) {\n",
        "                if (!list_empty(head)) {\n",
    ),
    (
        "                    hook->list.head = head;\n"
        "                    hook->list.list.next = NULL;\n"
        "                    hook->list.list.pprev = &head->first;\n",
        "                    hook->list.head = head;\n"
        "                    INIT_LIST_HEAD(&hook->list.list);\n"
        "                    list_add_tail(&hook->list.list, head);\n",
    ),
    (
        "selected_entry = hlist_entry(head->first, struct security_hook_list, list);",
        "selected_entry = list_entry(head->next, struct security_hook_list, list);",
    ),
    ("selected_slot = (void **)&head->first;", "selected_slot = (void **)&head->next;"),
    (
        "slot = (void **)&hook->list.head->first;",
        "slot = (void **)&hook->list.head->next;",
    ),
]
ok = True
for old, new in pairs:
    if new in lsm:
        continue
    if old not in lsm:
        print(f"[FAIL] hook/lsm_hook.c: 找不到 {old!r}")
        ok = False
        break
    lsm = lsm.replace(old, new)
if ok and "hlist" in lsm:
    print("[FAIL] hook/lsm_hook.c: 仍有 hlist 残留")
    ok = False
if ok:
    lsm_path.write_text(lsm, encoding="utf-8")
    print("[ok]   hook/lsm_hook.c: 4.14 list API 适配完成")
else:
    failed += 1

# infra/file_wrapper.c：4.14 的 struct file_operations 没有 iopoll / fadvise /
# remap_file_range / mmap_supported_flags，poll 的返回类型叫 unsigned int（无 __poll_t）。
fw_path = KSU_KERNEL / "infra/file_wrapper.c"
fw = fw_path.read_text(encoding="utf-8")

fw_pairs = [
    (
        "static __poll_t ksu_wrapper_poll(struct file *fp, struct poll_table_struct *pts)",
        "static unsigned int ksu_wrapper_poll(struct file *fp, struct poll_table_struct *pts)",
    ),
    (
        """#if LINUX_VERSION_CODE >= KERNEL_VERSION(6, 1, 0)
static int ksu_wrapper_iopoll(struct kiocb *kiocb, struct io_comp_batch *icb, unsigned int v)
{
    struct ksu_file_wrapper *data = kiocb->ki_filp->private_data;
    struct file *orig = data->orig;
    kiocb->ki_filp = orig;
    return orig->f_op->iopoll(kiocb, icb, v);
}
#else
static int ksu_wrapper_iopoll(struct kiocb *kiocb, bool spin)
{
    struct ksu_file_wrapper *data = kiocb->ki_filp->private_data;
    struct file *orig = data->orig;
    kiocb->ki_filp = orig;
    return orig->f_op->iopoll(kiocb, spin);
}
#endif
""",
        """#if LINUX_VERSION_CODE >= KERNEL_VERSION(5, 1, 0)
#if LINUX_VERSION_CODE >= KERNEL_VERSION(6, 1, 0)
static int ksu_wrapper_iopoll(struct kiocb *kiocb, struct io_comp_batch *icb, unsigned int v)
{
    struct ksu_file_wrapper *data = kiocb->ki_filp->private_data;
    struct file *orig = data->orig;
    kiocb->ki_filp = orig;
    return orig->f_op->iopoll(kiocb, icb, v);
}
#else
static int ksu_wrapper_iopoll(struct kiocb *kiocb, bool spin)
{
    struct ksu_file_wrapper *data = kiocb->ki_filp->private_data;
    struct file *orig = data->orig;
    kiocb->ki_filp = orig;
    return orig->f_op->iopoll(kiocb, spin);
}
#endif
#endif
""",
    ),
    (
        "    p->ops.iopoll = fp->f_op->iopoll ? ksu_wrapper_iopoll : NULL;\n",
        "#if LINUX_VERSION_CODE >= KERNEL_VERSION(5, 1, 0)\n"
        "    p->ops.iopoll = fp->f_op->iopoll ? ksu_wrapper_iopoll : NULL;\n"
        "#endif\n",
    ),
    (
        """#if LINUX_VERSION_CODE >= KERNEL_VERSION(6, 12, 0)
    p->ops.fop_flags = fp->f_op->fop_flags;
#else
    p->ops.mmap_supported_flags = fp->f_op->mmap_supported_flags;
#endif
""",
        """#if LINUX_VERSION_CODE >= KERNEL_VERSION(6, 12, 0)
    p->ops.fop_flags = fp->f_op->fop_flags;
#elif LINUX_VERSION_CODE >= KERNEL_VERSION(5, 10, 0)
    p->ops.mmap_supported_flags = fp->f_op->mmap_supported_flags;
#endif
""",
    ),
    (
        """static loff_t ksu_wrapper_remap_file_range(struct file *file_in, loff_t pos_in, struct file *file_out, loff_t pos_out,
                                           loff_t len, unsigned int remap_flags)
{
    if (remap_flags & REMAP_FILE_DEDUP) {
        struct ksu_file_wrapper *data = file_out->private_data;
        struct file *orig = data->orig;
        return orig->f_op->remap_file_range(file_in, pos_in, orig, pos_out, len, remap_flags);
    } else {
        struct ksu_file_wrapper *data = file_in->private_data;
        struct file *orig = data->orig;
        return orig->f_op->remap_file_range(orig, pos_in, file_out, pos_out, len, remap_flags);
    }
}

static int ksu_wrapper_fadvise(struct file *fp, loff_t off1, loff_t off2, int flags)
{
    struct ksu_file_wrapper *data = fp->private_data;
    struct file *orig = data->orig;
    if (orig->f_op->fadvise) {
        return orig->f_op->fadvise(orig, off1, off2, flags);
    }
    return -EINVAL;
}
""",
        """#if LINUX_VERSION_CODE >= KERNEL_VERSION(4, 20, 0)
static loff_t ksu_wrapper_remap_file_range(struct file *file_in, loff_t pos_in, struct file *file_out, loff_t pos_out,
                                           loff_t len, unsigned int remap_flags)
{
    if (remap_flags & REMAP_FILE_DEDUP) {
        struct ksu_file_wrapper *data = file_out->private_data;
        struct file *orig = data->orig;
        return orig->f_op->remap_file_range(file_in, pos_in, orig, pos_out, len, remap_flags);
    } else {
        struct ksu_file_wrapper *data = file_in->private_data;
        struct file *orig = data->orig;
        return orig->f_op->remap_file_range(orig, pos_in, file_out, pos_out, len, remap_flags);
    }
}
#endif

#if LINUX_VERSION_CODE >= KERNEL_VERSION(4, 19, 0)
static int ksu_wrapper_fadvise(struct file *fp, loff_t off1, loff_t off2, int flags)
{
    struct ksu_file_wrapper *data = fp->private_data;
    struct file *orig = data->orig;
    if (orig->f_op->fadvise) {
        return orig->f_op->fadvise(orig, off1, off2, flags);
    }
    return -EINVAL;
}
#endif
""",
    ),
    (
        "    p->ops.remap_file_range = fp->f_op->remap_file_range ? ksu_wrapper_remap_file_range : NULL;\n"
        "    p->ops.fadvise = fp->f_op->fadvise ? ksu_wrapper_fadvise : NULL;\n",
        "#if LINUX_VERSION_CODE >= KERNEL_VERSION(4, 20, 0)\n"
        "    p->ops.remap_file_range = fp->f_op->remap_file_range ? ksu_wrapper_remap_file_range : NULL;\n"
        "#endif\n"
        "#if LINUX_VERSION_CODE >= KERNEL_VERSION(4, 19, 0)\n"
        "    p->ops.fadvise = fp->f_op->fadvise ? ksu_wrapper_fadvise : NULL;\n"
        "#endif\n",
    ),
]
fw_ok = True
for old, new in fw_pairs:
    if new in fw:
        continue
    if old not in fw:
        print(f"[FAIL] infra/file_wrapper.c: 找不到 {old[:80]!r}")
        fw_ok = False
        break
    fw = fw.replace(old, new, 1)
if fw_ok:
    fw_path.write_text(fw, encoding="utf-8")
    print("[ok]   infra/file_wrapper.c: 4.14 file_operations 适配完成")
else:
    failed += 1

# 4.14 没有 __poll_t（4.16 才引入），poll 回调返回 unsigned int；
# EPOLLIN/EPOLLRDNORM/EPOLLHUP 需要显式 include <linux/eventpoll.h>。
poll_files = [
    "infra/event_queue.h",
    "infra/event_queue.c",
    "policy/uid_policy.c",
    "sulog/fd.c",
]
poll_ok = True
for rel in poll_files:
    ppath = KSU_KERNEL / rel
    psrc = ppath.read_text(encoding="utf-8")
    before = psrc
    psrc = psrc.replace("__poll_t", "unsigned int")
    if rel in ("infra/event_queue.c", "policy/uid_policy.c", "sulog/fd.c"):
        if "#include <linux/eventpoll.h>" not in psrc and "#include <linux/poll.h>\n" in psrc:
            psrc = psrc.replace("#include <linux/poll.h>\n", "#include <linux/poll.h>\n#include <linux/eventpoll.h>\n", 1)
    if psrc != before:
        ppath.write_text(psrc, encoding="utf-8")
        print(f"[ok]   {rel}: __poll_t/eventpoll.h 4.14 适配")
if poll_ok:
    pass
else:
    failed += 1

# seccomp_cache.c：4.14 的 struct seccomp_filter 没有 action_cache（无
# SECCOMP_ARCH_NATIVE_NR），整个文件退化为 no-op 版本。
sc_path = KSU_KERNEL / "infra/seccomp_cache.c"
sc = sc_path.read_text(encoding="utf-8")
if "KSU_4_14_SECCOMP_NOOP" not in sc and "struct action_cache {" in sc:
    idx = sc.index("struct action_cache {")
    noop = """#if LINUX_VERSION_CODE < KERNEL_VERSION(5, 10, 0)
/* KSU_4_14_SECCOMP_NOOP: 4.14 无 action_cache */
struct seccomp_filter;
void ksu_seccomp_clear_cache(struct seccomp_filter *filter, int nr)
{
    (void)filter;
    (void)nr;
}
void ksu_seccomp_allow_cache(struct seccomp_filter *filter, int nr)
{
    (void)filter;
    (void)nr;
}
#else
"""
    sc = sc[:idx] + noop + sc[idx:] + "\n#endif // KSU_4_14_SECCOMP_NOOP\n"
    sc_path.write_text(sc, encoding="utf-8")
    print("[ok]   infra/seccomp_cache.c: 4.14 no-op 分支")

# su_mount_ns.c：4.14 无 <uapi/linux/mount.h>，MS_PRIVATE/MS_REC 在 <linux/fs.h>（已 include）。
sm_path = KSU_KERNEL / "infra/su_mount_ns.c"
sm = sm_path.read_text(encoding="utf-8")
old_sm = "#include <uapi/linux/mount.h>\n"
new_sm = "/* 4.14: MS_PRIVATE/MS_REC 在 linux/fs.h（已 include） */\n"
if old_sm in sm:
    sm_path.write_text(sm.replace(old_sm, new_sm, 1), encoding="utf-8")
    print("[ok]   infra/su_mount_ns.c: 4.14 mount 头兼容")

# manager/pkg_observer.c：4.14 的 fsnotify_ops 只有 handle_event（10 参数），
# 没有 handle_inode_event；task_work_add 的第 3 参是 bool（无 TWA_RESUME）；
# fsnotify_add_inode_mark 不存在，用 fsnotify_add_mark(mark, inode, NULL, 0)。
po_path = KSU_KERNEL / "manager/pkg_observer.c"
po = po_path.read_text(encoding="utf-8")
po_old_fn = """static int ksu_handle_inode_event(struct fsnotify_mark *mark, u32 mask, struct inode *inode, struct inode *dir,
                                  const struct qstr *file_name, u32 cookie)
{
    if (!file_name)
        return 0;
    if (mask & FS_ISDIR)
        return 0;
    if (file_name->len == 13 && !memcmp(file_name->name, "packages.list", 13)) {
        pr_info("packages.list detected: %d\\n", mask);
        ksu_defer_track_throne();
    }
    return 0;
}
"""
po_new_fn = """static int ksu_handle_event(struct fsnotify_group *group, struct inode *inode,
                           struct fsnotify_mark *inode_mark, struct fsnotify_mark *vfsmount_mark,
                           u32 mask, const void *data, int data_type, const unsigned char *file_name,
                           u32 cookie, struct fsnotify_iter_info *iter_info)
{
    if (!file_name)
        return 0;
    if (mask & FS_ISDIR)
        return 0;
    if (strlen((const char *)file_name) == 13 && !memcmp(file_name, "packages.list", 13)) {
        pr_info("packages.list detected: %d\\n", mask);
        ksu_defer_track_throne();
    }
    return 0;
}
"""
po_pairs = [
    ("if (!task_work_add(current, cb, TWA_RESUME))", "if (!task_work_add(current, cb, true))"),
    (po_old_fn, po_new_fn),
    (".handle_inode_event = ksu_handle_inode_event,", ".handle_event = ksu_handle_event,"),
    ("fsnotify_add_inode_mark(m, inode, 0)", "fsnotify_add_mark(m, inode, NULL, 0)"),
]
po_ok = True
for old, new in po_pairs:
    if new in po:
        continue
    if old not in po:
        print(f"[FAIL] manager/pkg_observer.c: 找不到 {old[:80]!r}")
        po_ok = False
        break
    po = po.replace(old, new, 1)
if po_ok:
    po_path.write_text(po, encoding="utf-8")
    print("[ok]   manager/pkg_observer.c: 4.14 fsnotify 适配完成")
else:
    failed += 1

# 4.14 task_work_add 的第 3 参是 bool，无 TWA_RESUME（5.9+ 才有）。
for fpath in list(KSU_KERNEL.rglob("*.c")) + list(KSU_KERNEL.rglob("*.h")):
    try:
        fsrc = fpath.read_text(encoding="utf-8")
    except Exception:
        continue
    if "TWA_RESUME" in fsrc:
        fpath.write_text(fsrc.replace("TWA_RESUME", "true"), encoding="utf-8")
        print(f"[ok]   {fpath.relative_to(KSU_KERNEL)}: TWA_RESUME -> true")

# 4.14 没有 fallthrough 宏（5.4+）→ 用注释形式。
al_path = KSU_KERNEL / "policy/allowlist.c"
al = al_path.read_text(encoding="utf-8")
if "        fallthrough;\n" in al:
    al_path.write_text(al.replace("        fallthrough;\n", "        /* fall through */\n", 1), encoding="utf-8")
    print("[ok]   policy/allowlist.c: fallthrough -> comment")

# 4.14 struct seccomp 没有 filter_count（5.11+）→ 该 atomic_set 加版本守卫。
ap_path = KSU_KERNEL / "policy/app_profile.c"
ap = ap_path.read_text(encoding="utf-8")
ap_old = "    atomic_set(&current->seccomp.filter_count, 0);\n"
ap_new = (
    "#if LINUX_VERSION_CODE >= KERNEL_VERSION(5, 11, 0)\n"
    "    atomic_set(&current->seccomp.filter_count, 0);\n"
    "#endif\n"
)
if ap_old in ap:
    ap_path.write_text(ap.replace(ap_old, ap_new, 1), encoding="utf-8")
    print("[ok]   policy/app_profile.c: filter_count 5.11+ guard")

raise SystemExit(1 if failed else 0)
