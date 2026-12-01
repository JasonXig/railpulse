"""Helpers for tests that start from the sample feed and change it in memory."""

from dataclasses import replace

import pandas as pd


def with_tables(feed, **tables):
    """Return a copy of ``feed`` with some tables replaced."""
    return replace(feed, tables={**feed.tables, **tables})


def edit(table, position, **values):
    """Return a copy of ``table`` with new values in the row at ``position``."""
    table = table.copy()
    for column, value in values.items():
        table.loc[table.index[position], column] = value
    return table


def add_row(table, **values):
    """Return a copy of ``table`` with one more row; missing columns are empty."""
    return pd.concat([table, pd.DataFrame([values])], ignore_index=True)
