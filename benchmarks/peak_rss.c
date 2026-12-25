/* Linux-only minimal parent, avoiding a fork from the benchmark's large Python heap. */
#define _DEFAULT_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/resource.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>

int main(int argc, char **argv) {
    if (argc != 5) {
        fprintf(stderr, "usage: peak_rss ENGINE FIXTURE --output OUTPUT\n");
        return 2;
    }
    pid_t child = fork();
    if (child == -1) { perror("fork"); return 1; }
    if (child == 0) {
        int fd = open("/dev/null", O_WRONLY);
        if (fd == -1 || dup2(fd, STDOUT_FILENO) == -1 || dup2(fd, STDERR_FILENO) == -1) _exit(126);
        if (fd > STDERR_FILENO) close(fd);
        execv(argv[1], argv + 1);
        _exit(127);
    }
    struct rusage usage;
    int status;
    pid_t got;
    do { got = wait4(child, &status, 0, &usage); } while (got == -1 && errno == EINTR);
    if (got == -1) { perror("wait4"); return 1; }
    if (!WIFEXITED(status) || WEXITSTATUS(status)) {
        fprintf(stderr, "engine did not exit successfully: wait status %d\n", status);
        return 1;
    }
    printf("%ld\n", usage.ru_maxrss);  /* Linux KiB */
    return 0;
}
