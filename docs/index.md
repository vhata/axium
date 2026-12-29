---
title: Axium
---

# A world run by your software

Axium is a game you play by writing programs. A server runs a small
persistent world on your machine. In it you have a home base and units
that move around, gather matter and bring it home. Each
of them is driven by a **controller**: a Python file you write, run once
per tick (one step of world time, five seconds by default), that reads
what its unit can observe and decides what the unit does next.

Your controllers keep working while you are away. You come back, look at
what happened and improve them. A controller only knows what its own unit
can see a couple of cells around it, and every move costs battery, so the
work is in writing software that makes good decisions with little
information and gets its unit home before the energy runs out.

There is no score and no fixed objective yet. The starter world gives you
a base, one unit and a deposit of 30 matter, with simple example
controllers already running. Reasonable goals are to replace them with
your own, collect all the matter without stranding a unit, and program
the new units your base builds.

## Start here

1. Read [How Axium works](CONCEPTS.md). It is short and explains the
   terms everything else uses.
2. Follow [Your first controller](GETTING_STARTED.md). You will start a
   world, look at it through your home base, and deploy a controller that
   manufactures a new unit. You need Git, Python 3.12 and uv on macOS or
   Linux; the tutorial covers installation.

## Find your way

| If you want to | Start with | Then |
| --- | --- | --- |
| Play: write controllers | [Your first controller](GETTING_STARTED.md) | [Write your own controller](WRITING_CONTROLLERS.md), [your starter world](STARTER_WORLD.md), [controller protocol](CONTROLLERS.md), [player commands and API](PLAYER.md) |
| Learn the rules of the world | [Movement](SPATIAL.md) and [cameras](SENSORS.md) | [Resources](RESOURCES.md), [radio](COMMUNICATIONS.md), [damage](COMBAT.md) |
| Run a server | [Install and run a world](SERVER.md) | [Look after a world](OPERATING.md), [upgrade from an older world](UPGRADING.md) |
| Work on Axium itself | [Development setup](DEVELOPMENT.md) | [Architecture](ARCHITECTURE.md), [Quality and review](QUALITY.md) |
| See where this is going | [Vision](VISION.md) | [What exists today](STATUS.md), [roadmap](ROADMAP.md) |

## Before you install

Axium is an early prototype for one player on their own machine. The
server runs your controllers with your user's permissions and does not
sandbox them, so run it locally and only with code you trust.
[Trust and safety](CONCEPTS.md#trust-and-safety) has the details, and
[What exists today](STATUS.md) lists what is built and what is not.
