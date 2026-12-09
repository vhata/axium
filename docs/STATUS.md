# What exists today

Axium is an early prototype. One small world is playable from the command
line. This page is the one place that lists what is built and what is
still an idea, so other pages do not have to repeat it.

## What you can do now

- Run a server on macOS or Linux that hosts one world and keeps it on disk
  across restarts. See [Install and run a world](SERVER.md).
- Play the starter world: a home base, one gathering unit and a deposit
  with a fixed amount of matter. Follow
  [Your first controller](GETTING_STARTED.md).
- Write controllers in Python, publish versions of them and deploy them to
  units near your base.
- Read what your home base can see, and pause, step and resume the world's
  clock, from the `axium` command-line client or its Python library.
- Keep short engineering notes on the server alongside your world.

The game rules for movement, cameras, energy, gathering, manufacturing,
radio and damage are all implemented. The starter world uses movement,
cameras, energy, gathering and manufacturing. Radios, weapons and repair
tools exist in the rules and in runnable demonstrations but are not yet
installed on anything in the starter world. The pages under World rules
say which is which.

## Limits to know about

- There is no graphical interface. Everything is JSON on the command line.
- You cannot yet read a deployed controller's error output. If a
  controller crashes, its unit does nothing that tick and you have to work
  out why by testing the program yourself.
- You can see the present but not the past. There is no history of what
  your base observed on earlier ticks.
- The starter world is finite. Once the deposit is empty there is nothing
  more to gather.
- A world is tied to the exact copy of Axium that created it. Updating the
  code underneath an existing world stops that world from starting. See
  [Retaining a world](SERVER.md#retaining-a-world).
- Controllers are not sandboxed and there is one shared credential. See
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
