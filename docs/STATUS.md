# What exists today

Axium is an early prototype. One small world is playable from the command
line. This page lists what is built, what the current limits are and what
is still an idea.

## What you can do now

- Run a server on macOS or Linux that hosts one world and keeps it on disk
  across restarts. See [Install and run a world](SERVER.md).
- Play the starter world: a home base, one unit and a deposit holding 30
  matter. Both the base and the unit start with working example
  controllers that you can replace. Follow
  [Your first controller](GETTING_STARTED.md).
- Write controllers in Python, publish versions of them and deploy them to
  your base and to your visible units on its cell or one step north,
  south, east or west.
- Read what your home base can see, and pause, step and resume the world's
  clock, from the `axium` command-line client or its Python library.
- Keep a list of notes with the world (`axium backlog`).

The game rules for movement, cameras, energy, gathering, manufacturing,
radio and damage are all implemented. The starter world uses movement,
cameras, energy, gathering and manufacturing. Radios, weapons and repair
tools exist in the rules, and in the example programs in the repository's
`examples/` directory, but are not yet installed on anything in the
starter world.

## Limits to know about

- There is no graphical interface. Everything is JSON on the command line.
- You cannot yet read a deployed controller's error output. If a
  controller crashes or takes longer than a second, its unit does nothing
  that tick and you have to work out why by testing the program yourself.
  [Debugging](WRITING_CONTROLLERS.md#debugging) shows how.
- You can see the present but not the past. There is no history of what
  your base observed on earlier ticks.
- The starter world is finite. Once the deposit is empty there is nothing
  more to gather.
- A world is tied to the exact copy of Axium that created it. Updating the
  code underneath an existing world stops that world from starting. Keep
  that checkout, its Python environment and the world's directory
  unchanged, and start a new world to try newer code. See
  [Retaining a world](OPERATING.md#retaining-a-world).
- Controllers are not sandboxed, and a server has one player and one
  credential. See
  [Trust and safety](CONCEPTS.md#trust-and-safety).

## Planned

These are directions the project intends to take. None of them exists yet
and the order may change. The [roadmap](ROADMAP.md) has the detail.

- Looking back at what your civilization observed and did on earlier
  ticks.
- A laboratory for running the same controller across many simulated
  scenarios and comparing the results.
- A browser view of what your civilization knows.
- Expeditions beyond the home area, into places where contact with home is
  unreliable.
- More hardware to build and more varied worlds.

The [vision](VISION.md) describes the game this is meant to become.
