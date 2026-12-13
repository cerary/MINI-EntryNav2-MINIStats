#ifndef MINI_STATS_IPC_H
#define MINI_STATS_IPC_H

#include "stats_state.h"
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define STATS_DEFAULT_SOCK_PATH   "/tmp/mini_stats.sock"
#define STATS_DEFAULT_EXPORT_PATH "/tmp/mini_stats_last.txt"

typedef struct {
    int want_scan_all;
    int want_disconnect_most;
    int (*ensure_most_open)(void *user);
    void (*close_most)(void *user);
    void *user;
    const StatsTransport *tr;
    const char *export_path;
} StatsIpcHooks;

/* Open non-blocking AF_UNIX SOCK_STREAM listener. Returns fd >= 0 or -1. */
int stats_ipc_listen(const char *sock_path);

/* Send one line command over AF_UNIX and read reply until EOF or timeout.
 * Returns reply length >= 0, or -1 on transport error.
 */
int stats_ipc_ctl(const char *sock_path, const char *cmd,
                  char *out, size_t out_cap, unsigned timeout_ms);

/* Dispatch a single line IPC command into state & hooks.
 * Writes response text into out (NUL-terminated) and returns length.
 */
size_t stats_ipc_dispatch(StatsState *st, StatsIpcHooks *hooks,
                          const char *line, uint64_t now_ms,
                          char *out, size_t out_cap);

/* Accept and serve one pending client request (non-blocking).
 * Returns 1 if a client was handled, 0 if none pending, -1 on error.
 */
int stats_ipc_accept_once(int listen_fd, StatsState *st,
                          StatsIpcHooks *hooks, uint64_t now_ms);

#ifdef __cplusplus
}
#endif

#endif /* MINI_STATS_IPC_H */
