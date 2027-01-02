# Source of `dgtpicom` and `dgtpicom.so`

This folder holds the source of the two programs in `etc/aarch64/`. They drive the built-in clock of a DGT Pi
(`install-dgtpi-clock.sh`); nothing else uses them. Copyright (C) 2015 DGT, written by Lucas van der Ploeg,
licence GPL-3.0-or-later, see `COPYING.txt`.

## Where it comes from

- `COPYING.txt`, `Makefile`, `README.md`, `dgtpicom.h` and `dgtpicom_dgt3000.h` are unchanged from
  <https://github.com/lucasvdp/dgtpi>, commit `6a5883e` of 2020-09-14, the newest one there.
- `dgtpicom.c` is from the same commit, with the changes below.

## The changes in `dgtpicom.c`

The two programs were not built from the published source as it stands: four functions differ. The Git history of
PicoChess shows where the changes came in. Ghislain Bourgeois (see `AUTHORS`) committed the 64-bit programs there, in
three versions:

- 2024-01-05, commit `60642dfb`: built from the published source, all functions are equal to it.
- 2024-01-13, commit `2b5eedd7`, "Fix dgtpi driver for 64bit": `dgt3000Receive()`, `i2cSend()` and `timer()` changed.
- 2024-01-16, commit `4c01aef8`, "Fix Pi4 memory map for DGTPi": `dgtpicom_init()` changed. These are the programs of
  today, byte for byte; later commits only renamed and moved them.

Only the programs were committed, not their changed source, and none was found elsewhere. Nothing says expressly that
Ghislain Bourgeois wrote the changes himself. On 2027-01-01 Andreas Rieger and Claude (AI by Anthropic) wrote them back
into the source, from the instructions in the programs:

- `dgtpicom_init()`: `base` is unsigned.
- `dgt3000Receive()`: the lock `receiveMutex` is held for the whole round, and every round ends with the short pause.
- `i2cSend()`: holds `receiveMutex` from clearing the last answer until it returns.
- `timer()`: both halves of the time are put together in one step.

Comments and names in the changed source of 2024 may differ.

## How it was checked

Built with GCC 12.4 for aarch64 (the programs were built with GCC 12.2 of Debian 12):

    aarch64-linux-gnu-gcc-12 -fno-stack-protector -fno-stack-clash-protection -mbranch-protection=none \
        -pthread -shared -fPIC -o dgtpicom.so dgtpicom.c

(without `-shared -fPIC` for `dgtpicom`). In both programs every function of `dgtpicom.c` then has the same
instructions, with the same variables and jump targets, and the same constants. Only the addresses at which the linker
puts things differ in `dgtpicom`; the machine code (`.text`) of `dgtpicom.so` is equal byte for byte. Without the
changes the four functions above do not match.

The programs themselves were not replaced. Nobody here has a DGT Pi to try new ones on.

## Building

`make` in this folder, on a 64-bit Raspberry Pi OS. SHA-256 of the programs that belong to this source:

    b4f7ed023c945833367d11d428ff1191bdd7cd348db87486f5dad63109a73ff2  etc/aarch64/dgtpicom
    386dcbdaee10663e084116c5022f299e521b2da33b6fe9292b7793b657162582  etc/aarch64/dgtpicom.so
