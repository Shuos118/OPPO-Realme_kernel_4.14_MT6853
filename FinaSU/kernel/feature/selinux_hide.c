#include <linux/types.h>
#include <linux/fs.h>
#include "feature/selinux_hide.h"

/* 4.14: selinux_hide 依赖新版 selinux_policy 结构，整特性 disabled */
bool ksu_selinux_hide_enabled = false;
bool ksu_selinux_hide_running = false;

void ksu_selinux_hide_init(void) {}
void ksu_selinux_hide_exit(void) {}
void ksu_selinux_hide_drop_backup_if_unused(void) {}
void ksu_selinux_hide_handle_second_stage(void) {}
void ksu_selinux_hide_handle_post_fs_data(void) {}

ssize_t my_write_context(struct file *file, char *buf, size_t size) { return -EINVAL; }
ssize_t my_write_access(struct file *file, char *buf, size_t size) { return -EINVAL; }
