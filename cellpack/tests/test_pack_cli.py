"""
Integration tests for the `pack` CLI entry point (`cellpack/bin/pack.py`).

Two input types are covered:

    1. A string file path — the existing local CLI workflow invoked as
        `pack -r RECIPE_PATH -c CONFIG_PATH`. Accepting a recipe dict must not change anything about this
        path.

    2. A json dict — the new flow used by the docker server's
        `pack_handler` when it receives a json body. The dict must flow
        through `RecipeLoader` and the rest of the pipeline remains the same to a
        recipe loaded.

The packing config can be supplied as a file path or omitted entirely, in
which case `ConfigLoader` falls back to its built-in default values.
"""

import json
from pathlib import Path
import copy
import hashlib
import pytest

from cellpack import autopack
from cellpack.bin.pack import pack

_RECIPE = {
    "version": "1.0.0",
    "format_version": "2.0",
    "name": "test_pack_cli",
    "bounding_box": [[0, 0, 0], [50, 50, 1]],
    "objects": {
        "sphere_5": {
            "type": "single_sphere",
            "radius": 5,
            "max_jitter": [1, 1, 0],
            "place_method": "jitter",
        }
    },
    "composition": {
        "space": {"regions": {"interior": ["A"]}},
        "A": {"object": "sphere_5", "count": 1},
    },
}


@pytest.fixture
def recipe_data():
    # RecipeLoader mutates the dict it receives, so each test gets a fresh copy to stay independent of run order.
    return copy.deepcopy(_RECIPE)


def _write_config(tmp_path: Path) -> Path:
    config = {
        "name": "test_pack_cli",
        "out": f"{tmp_path}/",
        "place_method": "jitter",
        "inner_grid_method": "raytrace",
        "save_analyze_result": False,
        "save_plot_figures": False,
        "number_of_packings": 1,
        "show_progress_bar": False,
        "load_from_grid_file": False,
    }
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps(config))
    return config_path


def test_pack_with_recipe_path(tmp_path, recipe_data):
    recipe_path = tmp_path / "recipe.json"
    recipe_path.write_text(json.dumps(recipe_data))
    config_path = _write_config(tmp_path)
    pack(recipe=str(recipe_path), config_path=str(config_path))


def test_pack_with_recipe_dict(tmp_path, recipe_data):
    """
    `pack()` also accepts a recipe dict directly, so
    the docker server can forward a parsed JSON body without writing it to
    db first.
    """
    config_path = _write_config(tmp_path)
    pack(recipe=recipe_data, config_path=str(config_path))


def test_pack_with_default_config(tmp_path, monkeypatch, recipe_data):
    """Omitting `config_path` falls back to `ConfigLoader.default_values`."""
    # default `out: "out/"` is relative, monkeypatch.chdir keeps outputs inside tmp_path.
    monkeypatch.chdir(tmp_path)
    pack(recipe=recipe_data)


def _grid_settings_seen_by_environment(monkeypatch, **pack_kwargs):
    seen = {}

    def fake_environment(config, recipe):
        seen["load"] = config["load_from_grid_file"]
        seen["path"] = recipe["grid_file_path"]
        raise StopIteration  # the arguments are all these tests need

    monkeypatch.setattr("cellpack.bin.pack.Environment", fake_environment)
    with pytest.raises(StopIteration):
        pack(docker=True, **pack_kwargs)
    return seen


def test_pack_docker_builds_grid(monkeypatch, recipe_data):
    """Without a grid file, docker packings turn off `load_from_grid_file`, which defaults to True."""
    seen = _grid_settings_seen_by_environment(monkeypatch, recipe=recipe_data)
    assert seen == {"load": False, "path": None}


_GRID_BYTES = b"example grid"


@pytest.mark.parametrize(
    "cached_bytes, config_loads_grids, expect_loaded",
    [
        (_GRID_BYTES, True, True),
        (_GRID_BYTES, False, False),
        (b"something else", True, False),
        (None, True, False),
    ],
    ids=["known digest", "config says no", "unknown digest", "not cached"],
)
def test_pack_docker_only_loads_prefetched_example_grids(
    tmp_path, monkeypatch, recipe_data, cached_bytes, config_loads_grids, expect_loaded
):
    """
    Docker packings load a grid file only when it is already in the local cache
    and its bytes match a known example grid, wherever the recipe points. They
    never turn on `load_from_grid_file` when the config turns it off.
    """
    cache = tmp_path / "grids"
    cache.mkdir()
    monkeypatch.setitem(autopack.CACHE_DIR, "grids", cache)
    monkeypatch.setattr(
        "cellpack.bin.pack.TRUSTED_GRIDS", {hashlib.sha256(_GRID_BYTES).hexdigest()}
    )
    if cached_bytes is not None:
        (cache / "grid.dat").write_bytes(cached_bytes)
    recipe_data["grid_file_path"] = "https://example.com/anywhere/grid.dat"

    seen = _grid_settings_seen_by_environment(
        monkeypatch,
        recipe=recipe_data,
        # the default config loads grid files, this one does not
        config_path=None if config_loads_grids else str(_write_config(tmp_path)),
    )
    assert seen == {
        "load": expect_loaded,
        "path": str(cache / "grid.dat") if cached_bytes == _GRID_BYTES else None,
    }
