#include <linux/types.h>
#include <linux/fs.h>
#include <linux/kernel.h>
#include <linux/version.h>

#include "feature/selinux_hide.h"
#include "policy/feature.h"

/*
 * 4.14 SELinux 隐藏：库存 policydb 备份 + selinuxfs 查询过滤由
 * Patches/selinux-hide-4.14.patch 提供。本文件只提供 feature handler
 * 与补丁引用的全局开关（兼容 Nova 的 compat_features_4_14.c 语义）。
 */
bool ksu_selinux_hide_compat_enabled = false;

bool ksu_selinux_hide_enabled = false;
bool ksu_selinux_hide_running = false;

static int selinux_hide_compat_get(u64 *value)
{
    *value = ksu_selinux_hide_compat_enabled ? 1 : 0;
    return 0;
}

static int selinux_hide_compat_set(u64 value)
{
    ksu_selinux_hide_compat_enabled = !!value;
    pr_info("selinux_hide_compat: %s\n", ksu_selinux_hide_compat_enabled ? "on" : "off");
    return 0;
}

static const struct ksu_feature_handler selinux_hide_compat_handler = {
    .feature_id = KSU_FEATURE_SELINUX_HIDE,
    .name = "selinux_hide",
    .get_handler = selinux_hide_compat_get,
    .set_handler = selinux_hide_compat_set,
};

void ksu_selinux_hide_init(void)
{
    int ret = ksu_register_feature_handler(&selinux_hide_compat_handler);

    if (ret)
        pr_err("selinux_hide_compat: failed to register handler: %d\n", ret);
}

void ksu_selinux_hide_exit(void)
{
    ksu_unregister_feature_handler(KSU_FEATURE_SELINUX_HIDE);
}

void ksu_selinux_hide_drop_backup_if_unused(void) {}
void ksu_selinux_hide_handle_second_stage(void) {}
void ksu_selinux_hide_handle_post_fs_data(void) {}

ssize_t my_write_context(struct file *file, char *buf, size_t size) { return -EINVAL; }
ssize_t my_write_access(struct file *file, char *buf, size_t size) { return -EINVAL; }
