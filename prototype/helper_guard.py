# SPDX-License-Identifier: GPL-3.0-or-later
"""POSIX helper lifetime guard: orphaned helpers cannot outlive the broker.

Launched in the adapter's separate session. Helper descendants inherit that
process group. Windows uses nested kill-on-close Job Objects instead.
"""
import os
import signal
import sys

parent = int(sys.argv[1])
if os.getppid() != parent or os.getpgrp() != os.getpid():
    raise SystemExit(125)


def check_parent(signum, frame):
    if os.getppid() != parent:
        os.killpg(os.getpid(), signal.SIGKILL)


# The broker supplies a resolved executable path and starts this guard with
# only the standard streams. Restore the signals Python ignores for native
# children, as Popen does, and keep the helper in our cancellation group.
restore = [getattr(signal, name) for name in ('SIGPIPE', 'SIGXFZ', 'SIGXFSZ')
           if hasattr(signal, name)]
signal.signal(signal.SIGALRM, check_parent)
child = os.posix_spawn(sys.argv[2], sys.argv[2:], os.environ, setsigdef=restore)
# Wake immediately on exit, including fast directory probes. The periodic
# parent check still runs during a long wait and kills the entire group.
signal.setitimer(signal.ITIMER_REAL, .02, .02)
_, status = os.waitpid(child, 0)
signal.setitimer(signal.ITIMER_REAL, 0)
code = os.waitstatus_to_exitcode(status)
raise SystemExit(code if code >= 0 else 128 - code)
