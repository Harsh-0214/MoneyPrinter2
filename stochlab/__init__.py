"""Stochastic strategy lab (Dec 2026): strategies S0-S6 from the stochastic research brief.

Each strategy is its own module (s0_baseline ... s6_atr_trend) exposing NAME, PARAM_COUNT,
GRID (list of parameter dicts; entries with "sanity": True are reported but never selected),
DEFAULT, and signals(ctx, **params). harness.py simulates, measures and validates them.
Run everything with: python run_stochlab.py
"""
