"""AXI agent CLI that lets an agent read a YouTube video in small steps.

Attributes:
    domain: IO-free rules shared by every command.
    ports: Protocols for the external programs and the network.
    application: Use cases over the ports.
    adapters: Implementations of the ports and the TOON output boundary.
    cli: Composition root: argument validation, wiring and rendering.
    entry: Console entry point with the version fast path.
"""
