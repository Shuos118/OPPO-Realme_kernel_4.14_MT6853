// 4.14 compatibility shim for FinaSU kernel-side helpers.
// Only built for the 4.14 MT6853 kernel tree of this repository.

#include <linux/version.h>
#include <linux/types.h>
#include <linux/kernel.h>
#include <linux/mm.h>
#include <linux/sched.h>
#include <linux/sched/task.h>
#include <linux/cred.h>
#include <linux/fs.h>
#include <linux/uaccess.h>
#include <linux/string.h>
#include <linux/vmalloc.h>
#include <linux/seccomp.h>
#include <linux/ptrace.h>
#include <linux/syscalls.h>
#include <linux/sched/mm.h>
#include <asm/cacheflush.h>
#include <asm/pgtable.h>
#include "objsec.h"

/* alloc_file_pseudo()/security_inode_init_security_anon() are 5.x APIs. */
struct file *alloc_file_pseudo(struct inode *inode, struct vfsmount *mnt, const char *name, int flags,
                               const struct file_operations *fops)
{
    return ERR_PTR(-ENOSYS);
}

int security_inode_init_security_anon(struct inode *inode, const struct qstr *name,
                                      const struct inode *context_inode)
{
    return 0;
}

/* 4.14 has no *_nofault copy helpers. */
long copy_from_user_nofault(void *dst, const void __user *src, size_t size)
{
    return copy_from_user(dst, src, size) ? -EFAULT : 0;
}

long copy_to_user_nofault(void __user *dst, const void *src, size_t size)
{
    return copy_to_user(dst, src, size) ? -EFAULT : 0;
}

long copy_to_kernel_nofault(void *dst, const void *src, size_t size)
{
    memcpy(dst, src, size);
    return 0;
}

long strncpy_from_user_nofault(char *dst, const void __user *src, long count)
{
    return strncpy_from_user(dst, src, count);
}

/* 4.18+ helper. */
void *kvcalloc(size_t n, size_t size, gfp_t flags)
{
    return kvmalloc_array(n, size, flags | __GFP_ZERO);
}

/* 4.19+ helper (4.14 has strscpy()). */
size_t strscpy_pad(char *dest, const char *src, size_t count)
{
    size_t written = strscpy(dest, src, count);

    if (count > 0) {
        if (written < 0)
            memset(dest, 0, count);
        else
            memset(dest + written, 0, count - written);
    }
    return written;
}

/* 5.x arm64 cache helper is flush_icache_range() in 4.14. */
void __flush_icache_range(unsigned long start, unsigned long end)
{
    flush_icache_range(start, end);
}

phys_addr_t __pte_to_phys(pte_t pte)
{
    return (phys_addr_t)(pte_val(pte) & PAGE_MASK);
}

/* 5.10-style path based mount helpers do not exist in 4.14. */
int path_mount(const char *dev_name, struct path *path, const char *type_page, unsigned long flags,
               void *data_page)
{
    return -ENOSYS;
}

int path_umount(struct path *path, int flags)
{
    return -ENOSYS;
}

/* 5.x selinux accessor helpers. */
struct task_security_struct *selinux_cred(const struct cred *cred)
{
    return cred->security;
}

struct inode_security_struct *selinux_inode(const struct inode *inode)
{
    return inode->i_security;
}

/* 4.14 has put_seccomp_filter() instead of seccomp_filter_release(). */
void seccomp_filter_release(struct task_struct *tsk)
{
    put_seccomp_filter(tsk);
}

/* 4.14 arm64 syscall wrappers are named sys_* not __arm64_sys_*. */
long __arm64_sys_close(const struct pt_regs *regs)
{
    return sys_close((unsigned int)regs->regs[0]);
}

long __arm64_sys_setns(const struct pt_regs *regs)
{
    return sys_setns((int)regs->regs[0], (int)regs->regs[1]);
}

long __arm64_sys_unshare(const struct pt_regs *regs)
{
    return sys_unshare(regs->regs[0]);
}
