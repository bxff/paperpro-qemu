/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Synthetic snapshot only: non-blocking file-event notification, not ptrace.
 * Mark one disposable directory; report only events for one exact page. */
#define _GNU_SOURCE
#include <sys/fanotify.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <fcntl.h>
#include <unistd.h>
#include <errno.h>
#include <limits.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

static long long now_ms(void) {
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC, &ts)) return -1;
    return (long long)ts.tv_sec * 1000 + ts.tv_nsec / 1000000;
}
int main(int argc, char **argv) {
    if (argc != 3 || argv[1][0] != '/' || !argv[2][0]) return 2;
    char target[PATH_MAX], parent[PATH_MAX], *end;
    if (!realpath(argv[1], target)) { perror("realpath"); return 2; }
    long editor = strtol(argv[2], &end, 10);
    if (*end || editor <= 1 || editor > INT_MAX) return 2;
    strcpy(parent, target);
    char *slash = strrchr(parent, '/');
    if (!slash || slash == parent) return 2;
    *slash = 0;
    setvbuf(stdout, NULL, _IOLBF, 0);
    int fd = fanotify_init(FAN_CLASS_NOTIF | FAN_CLOEXEC, O_RDONLY | O_LARGEFILE | O_CLOEXEC);
    if (fd < 0) { printf("UNAVAILABLE init errno=%d\n", errno); return 3; }
    uint64_t events = FAN_OPEN | FAN_ACCESS | FAN_CLOSE_NOWRITE | FAN_CLOSE_WRITE | FAN_MODIFY;
    if (fanotify_mark(fd, FAN_MARK_ADD | FAN_MARK_ONLYDIR, events | FAN_EVENT_ON_CHILD, AT_FDCWD, parent) < 0) {
        printf("UNAVAILABLE mark errno=%d\n", errno); close(fd); return 3;
    }
    printf("READY editor=%ld\n", editor);
    for (;;) {
        char buffer[16384] __attribute__((aligned(8)));
        ssize_t got = read(fd, buffer, sizeof(buffer));
        if (got < 0 && errno == EINTR) continue;
        if (got <= 0) { printf("ERROR read errno=%d\n", errno); break; }
        struct fanotify_event_metadata *m = (void *)buffer;
        while (FAN_EVENT_OK(m, got)) {
            if (m->vers != FANOTIFY_METADATA_VERSION) { printf("ERROR version\n"); close(fd); return 4; }
            if (m->mask & FAN_Q_OVERFLOW) printf("OVERFLOW\n");
            if (m->fd >= 0) {
                char link[64], resolved[PATH_MAX];
                snprintf(link, sizeof(link), "/proc/self/fd/%d", m->fd);
                ssize_t n = readlink(link, resolved, sizeof(resolved)-1);
                if (n >= 0) {
                    resolved[n] = 0;
                    size_t len = strlen(target);
                    /* Also identify an old generation that was atomically replaced. */
                    int old = !strncmp(resolved, target, len) && !strcmp(resolved+len, " (deleted)");
                    if (!strcmp(resolved, target) || old) {
                        struct stat st;
                        if (fstat(m->fd, &st) == 0)
                            printf("EVENT t=%lld actor=%s mask=%llx inode=%llu deleted=%d\n",
                                   now_ms(), m->pid == editor ? "editor" : "other",
                                   (unsigned long long)m->mask, (unsigned long long)st.st_ino, old);
                    }
                }
                close(m->fd);
            }
            m = FAN_EVENT_NEXT(m, got);
        }
    }
    close(fd);
    return 5;
}
