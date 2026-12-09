---
title: A world run by your software
---

# A world run by your software

Axium is a persistent, programmable world. You write the software that
runs a civilization: gathering resources, manufacturing units and deciding
how to act with incomplete information. Controllers keep working while you
are away. You return to observe, investigate and improve their behavior.

The engineering is the game. A unit must budget energy for the trip home.
A report can be late. A damaged camera can change what a program knows.
Better software means handling those conditions through the same limited
observations available to your units.

![Conceptual illustration: a home base and an autonomous unit share a world, while the player's knowledge covers only part of it.](assets/civilization-loop.svg)

*Conceptual illustration, not a live map. Local observations and delivered
reports establish knowledge; they do not reveal the complete world.*
[Open the illustration at full size](assets/civilization-loop.svg).

## Start with a small civilization

The current starter world gives you a protected home base, one gathering
unit and a finite resource deposit. Run it locally, inspect what home can
see, then publish and deploy your own controller. Your civilization source
can live in its own repository; changing behavior does not require editing
Axium.

[Deploy your first controller](GETTING_STARTED.md){ .md-button .md-button--primary }
[Run a persistent world](SERVER.md){ .md-button }

## Find your path

| You want to… | Start here | Keep nearby |
| --- | --- | --- |
| Write civilization software | [Your first controller](GETTING_STARTED.md) | [CLI and SDK](../packages/client/README.md), [controller protocol](CONTROLLERS.md) |
| Operate a world | [Server installation and controls](SERVER.md) | [Upgrading a civilization](UPGRADING.md), [persistence and recovery](PERSISTENCE.md) |
| Understand the mechanics | [Movement](SPATIAL.md) and [sensing](SENSORS.md) | [Resources](RESOURCES.md), [radio](COMMUNICATIONS.md), [combat](COMBAT.md) |
| Work on Axium | [Development](DEVELOPMENT.md) | [Architecture](ARCHITECTURE.md), [quality](QUALITY.md), [decisions](DECISIONS.md) |

## What you can use today

Milestone Zero has reached **increment 0.9c**. A single local server advances
one durable world, supports pause and single-step controls, and resumes
committed progress after restart. Players can publish immutable standalone
Python controllers, service eligible units near home, read current permitted
observations and keep engineering notes. Operators can deliberately
[upgrade a supported civilization](UPGRADING.md) into a separate paused world
while retaining its committed progress and original history.

The detailed mechanic references describe implemented rules and their
limits. The starter exercises gathering and manufacturing; it does not
include every mechanic demonstrated elsewhere in the repository. It has
finite resources and is an early playable foundation, not an endless economy.

**Still ahead:** historical player investigation and replay (0.9d), isolated
laboratory experiments (0.9e), gates, Obelisk archives and multiplayer.
The [vision](VISION.md) and [gameplay scenarios](GAMEPLAY_SCENARIOS.md)
explore that direction; the [roadmap](ROADMAP.md) distinguishes it from
completed increments.

## A trusted local installation

Axium currently runs trusted controller code with the server user's host
permissions. It is not a sandbox or a public multiplayer service. Keep the
management credential private and the service local. Read the
[trust boundary](PLAYER.md#access-and-knowledge) and
[world-retention requirements](SERVER.md#retaining-a-world) before keeping
important progress across development versions.

These pages are built from the [Axium repository](https://github.com/vhata/axium).
The same Markdown contracts remain readable there. See the
[documentation guide](DOCUMENTATION.md) to build or improve the site.
