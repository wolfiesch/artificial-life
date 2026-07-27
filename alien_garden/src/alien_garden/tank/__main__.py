"""Command-line entry point for the always-on alien tank."""

from __future__ import annotations

import argparse
import signal
from pathlib import Path

from .ecosystem import DEFAULT_CASE
from .server import serve
from .world import LivingTank, TankConfig


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run a persistent Flow-Lenia tank.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8770)
    parser.add_argument("--size", type=int, default=512)
    parser.add_argument("--channels", type=int, default=2)
    parser.add_argument("--seed", type=int, default=101)
    parser.add_argument("--steps-per-second", type=float, default=30.0)
    parser.add_argument(
        "--case",
        default="reference_world.json",
        help="curated reference-case file under configs/, or an absolute path",
    )
    parser.add_argument("--kernel-radius", type=int, default=24)
    parser.add_argument(
        "--season-depth",
        type=float,
        default=None,
        help=(
            "environmental drift depth. Defaults to 0.45 for an unstocked tank, "
            "whose fixed rule would otherwise relax to a static attractor, and "
            "to 0.0 for a stocked tank, because drifting growth parameters "
            "perturbs the exact rule a searched glider was confirmed under. "
            "Measured: seasons cut stocked travel from 4.98 to 0.40 cells "
            "per 1024 steps."
        ),
    )
    parser.add_argument("--season-period", type=int, default=900)
    parser.add_argument("--patches", type=int, default=5)
    parser.add_argument("--patch-size", type=int, default=30)
    parser.add_argument("--patch-amplitude", type=float, default=0.45)
    parser.add_argument(
        "--stock",
        type=Path,
        default=None,
        help="tank stock file from the motion search; overrides --case",
    )
    parser.add_argument(
        "--state-dir",
        type=Path,
        default=Path("alien_garden/output/tank-v0"),
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Parse configuration and run the tank until interrupted."""

    arguments = _parser().parse_args(argv)
    config = TankConfig(
        height=arguments.size,
        width=arguments.size,
        channels=arguments.channels,
        kernel_radius=arguments.kernel_radius,
        seed=arguments.seed,
        target_steps_per_second=arguments.steps_per_second,
        case_name=arguments.case,
        season_depth=(
            arguments.season_depth
            if arguments.season_depth is not None
            else (0.0 if arguments.stock else 0.45)
        ),
        season_period_steps=arguments.season_period,
        patch_count=arguments.patches,
        patch_size=arguments.patch_size,
        patch_amplitude=arguments.patch_amplitude,
        stock_path=arguments.stock,
        state_dir=arguments.state_dir,
    )
    tank = LivingTank(config)
    tank.start()
    # SIGTERM is what a service manager sends on deploy or reboot, and its
    # default action ends the process outright, so the `finally` below never
    # runs and the world loses everything since the last snapshot. Routing it
    # through the interrupt path means a planned shutdown saves.
    def _request_shutdown(signal_number: int, frame: object) -> None:
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, _request_shutdown)
    try:
        serve(tank, arguments.host, arguments.port)
    except KeyboardInterrupt:
        pass
    finally:
        tank.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
