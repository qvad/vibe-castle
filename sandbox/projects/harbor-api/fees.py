"""Mooring fees."""

PER_METRE = 3


def fee(length, nights):
    return length * PER_METRE * nights
