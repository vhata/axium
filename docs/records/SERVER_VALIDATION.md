# Server validation record

This page records the evidence that the server's lifecycle behaves as the
operator pages say: starting, pausing, stepping, stopping, restarting and
failing without losing or resetting a world. It is for maintainers and
reviewers. To run a server, read
[Install and run a world](../SERVER.md); for exact behaviour, read the
[Server reference](../SERVER_REFERENCE.md).

Two things were validated: the supplied container image, and the server
as ordinary local processes. The full measurements are in the
[development history](../DEVELOPMENT_HISTORY.md); this page says what was
checked, what the checks do not show, and how to repeat the local one.

## Container lifecycle

The supplied Dockerfile and Compose file, and the life of a world kept in
a named volume, were validated on December 8, 2026 on Colima, a local
Linux virtual machine for running containers on macOS. The guest was
Linux/arm64. The complete table of checks, tool versions and the image
identifier are under
[Container lifecycle verification](../DEVELOPMENT_HISTORY.md#container-lifecycle-verification).

The validation covered:

- the service and `init` running as a non-root user, with the data
  directory, database and controller files owned by that user;
- the container reporting healthy while the world was paused or running,
  and unhealthy when a deployed controller file was removed, with
  `/livez` still answering;
- removing and recreating the container against the same volume, with the
  recovered world matching the one that was stopped;
- time spent stopped adding no ticks.

One observation from that run matters when reading container logs. In
that image, a handled `SIGTERM` produces exit status 143 after the line
`Application shutdown complete.` Exit status 143 alone does not mean a
graceful shutdown failed. The same exit status was seen for a handled
`SIGTERM` outside a container, on macOS, on December 9, 2026, and the
[Server reference](../SERVER_REFERENCE.md#shutdown-and-interruption)
states it as the normal result. When investigating a stop that was
interrupted, keep the shutdown logs and compare the world's last saved
tick with what was expected.

What this does not show: it was one local Colima host. It is not evidence
about a forced host reboot, power loss, other platforms or unattended
restart policies.

## Local lifecycle demonstration

`examples.server_lifecycle` is a developer demonstration that starts real
server processes and sends them real HTTP requests. It creates its own
world in a temporary directory, picks a free port, and removes the
directory when it finishes. Run it from the repository root:

```bash
uv run --no-sync python -m examples.server_lifecycle
```

It runs for a little over 60 seconds by default and prints one JSON
object. `--duration SECONDS` changes how long the world is left to tick
by itself.

In order, it checks that:

1. a new world is served paused at tick 0, alive and ready;
2. a paused world does not advance;
3. one step request advances exactly one tick;
4. a resumed world ticks without further requests;
5. the server shuts down in an orderly way, and time spent stopped adds
   no ticks;
6. a second server process on the same data directory continues from the
   same tick;
7. with a deployed controller file removed, a third server process
   reports the world as failed and not ready, stays alive, and does not
   reset the world.

For the restart comparison it reads the stopped world directly from the
database, which an operator can do and a player cannot. It compares the
session hash, a fingerprint of the complete saved world including every
controller's memory, and the controllers' private memories before and
after. None of that information is available over HTTP.

The output includes timings and sizes (`step_http_latency_median_seconds`,
`final_database_bytes` and others) labelled with the run's duration and
workload. They describe one small fixed scenario on one machine: the
`starter-v1` world, seed 11, with the two starter controllers. They do
not establish performance for a large number of units or a bound on
storage growth.

The recorded 60-second run, with its measurements and their limits, is
under
[0.9b - Production session coordination](../DEVELOPMENT_HISTORY.md#09b--production-session-coordination).

The demonstration was run again on December 9, 2026 with `--duration 2`
on macOS 26.7.3 arm64 and Python 3.12.12. It completed, reporting 20
ticks during the unattended stretch, a last committed tick of 32 and
three server processes. That short run confirms the command still works;
it is not a replacement for the recorded measurements.
