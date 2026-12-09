---
title: Axium
---

# A world run by your software

Axium is a game you play by writing programs. A server runs a small
persistent world. Each unit in it is driven by a **controller**, a Python
program you write that is run once per tick, reads what its unit can
observe and decides what the unit does next. Your controllers keep
working while you are away. You come back, look at what happened and
improve them.

The engineering is the game. A unit must budget energy for the trip home.
A report can arrive late. A damaged camera changes what a program knows.
Your controllers have to cope with all of that using only what their own
unit can see.

There is no score and no fixed objective yet. In the starter world the
natural goals are to keep your gatherer alive, bring matter home and use
it to build a second unit, then decide for yourself what a better
civilization looks like.

## Start here

1. Read [How Axium works](CONCEPTS.md). It is short and explains the
   terms everything else uses.
2. Follow [Your first controller](GETTING_STARTED.md). You will start a
   world on your own machine, look at it through your home base, and
   deploy a controller that manufactures a new unit.

[How Axium works](CONCEPTS.md){ .md-button .md-button--primary }
[Your first controller](GETTING_STARTED.md){ .md-button }

## Find your way

| You want to… | Start with | Then |
| --- | --- | --- |
| Play: write controllers | [Your first controller](GETTING_STARTED.md) | [Player commands and API](PLAYER.md), [CLI and Python SDK](../packages/client/README.md), [controller protocol](CONTROLLERS.md) |
| Learn the rules of the world | [Movement](SPATIAL.md) and [cameras](SENSORS.md) | [Resources](RESOURCES.md), [radio](COMMUNICATIONS.md), [damage](COMBAT.md) |
| Run a server | [Install and run a world](SERVER.md) | [Upgrade from an older world](UPGRADING.md) |
| Work on Axium itself | [Development setup](DEVELOPMENT.md) | [Architecture](ARCHITECTURE.md), [quality](QUALITY.md) |
| See where this is going | [Vision](VISION.md) | [What exists today](STATUS.md), [roadmap](ROADMAP.md) |

## Before you install

Axium is an early prototype that runs on your own macOS or Linux machine.
Controllers are ordinary Python programs run with your user's
permissions; there is no sandbox and no multi-user service. Run it
locally and only with code you trust. [Trust and safety](CONCEPTS.md#trust-and-safety)
has the details, and [What exists today](STATUS.md) lists what is built
and what is not.
