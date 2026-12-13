#!/usr/bin/env python3
"""Writes the mod's sound effects next to this file. Run again after changing a note."""
import math
import os
import random
import struct
import wave

RATE = 22050
HERE = os.path.dirname(os.path.abspath(__file__))


def tone(freq, ms, volume=0.25, drop=1.0):
    """One note with a quick attack and an exponential fade; `drop` < 1 slides the pitch down."""
    n = int(RATE * ms / 1000)
    out, phase = [], 0.0
    for i in range(n):
        t = i / n
        phase += 2 * math.pi * freq * (drop ** t) / RATE
        env = min(1.0, i / (RATE * 0.004)) * math.exp(-4 * t)
        out.append(volume * env * math.sin(phase))
    return out


def save(name, samples):
    with wave.open(os.path.join(HERE, f"{name}.wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(b"".join(struct.pack("<h", int(s * 32767)) for s in samples))


save("hit", tone(880, 60) + tone(1320, 90))
save("miss", tone(160, 220, volume=0.35, drop=0.6))
save("win", tone(523, 90) + tone(659, 90) + tone(784, 90) + tone(1047, 260))
save("lose", tone(392, 160) + tone(330, 160) + tone(262, 320, drop=0.8))


def swish(ms, volume=0.12):
    """Soft noise that fades in and out, a card sliding onto the table."""
    rng = random.Random(7)
    n = int(RATE * ms / 1000)
    return [volume * math.sin(math.pi * i / n) * rng.uniform(-1, 1) for i in range(n)]


save("flip", tone(600, 40, volume=0.2))
save("card", swish(90))
save("chips", tone(2093, 50, volume=0.12) + tone(2637, 80, volume=0.12))
save("type", tone(1500, 25, volume=0.15))  # a key strike, for BUST typed out
