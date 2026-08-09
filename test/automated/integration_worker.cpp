// Dedicated worker executable used only by the pm_tiny integration test.
// Prints a marker line and waits for SIGTERM/SIGINT to exit.
#include <cstdio>
#include <cstring>
#include <csignal>
#include <unistd.h>

static volatile sig_atomic_t g_stop = 0;

static void handle_signal(int) {
    g_stop = 1;
}

int main(int argc, char *argv[]) {
    bool pty = false;
    for (int i = 1; i < argc; i++) {
        if (strcmp(argv[i], "--pty") == 0) {
            pty = true;
        }
    }
    signal(SIGTERM, handle_signal);
    signal(SIGINT, handle_signal);
    if (pty) {
        printf("worker ready (pty)\n");
    } else {
        printf("worker ready\n");
    }
    fflush(stdout);
    while (!g_stop) {
        pause();
    }
    return 0;
}
