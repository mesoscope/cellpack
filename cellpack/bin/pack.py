import hashlib
import logging
import logging.config
import time
from pathlib import Path

import fire

from cellpack import autopack
from cellpack.autopack import upy
from cellpack.autopack.Analysis import Analysis
from cellpack.autopack.DBRecipeHandler import DBUploader
from cellpack.autopack.Environment import Environment
from cellpack.autopack.interface_objects.database_ids import DATABASE_IDS
from cellpack.autopack.IOutils import format_time
from cellpack.autopack.loaders.analysis_config_loader import AnalysisConfigLoader
from cellpack.autopack.loaders.config_loader import ConfigLoader
from cellpack.autopack.loaders.recipe_loader import RecipeLoader

###############################################################################
log_file_path = Path(__file__).parent.parent / "logging.conf"
logging.config.fileConfig(log_file_path, disable_existing_loggers=False)
log = logging.getLogger()
###############################################################################

# SHA-256 of the grid files of the cellPACK Studio example recipes, the only
# grid files the server loads. Add the digest of a new example's grid file here.
TRUSTED_GRIDS = {
    "0931ea31f91e311c764c6a38fbda27ad63781a2e870708538793d166441d4f4d",  # 742470_grid.dat
    "e4587f3e8c83d2793203d803bec8a5097f2870753f00649f02f6b0af448c3a88",  # 370574_grid.dat
    "24897b19cd47fb7dac9636bb92013fd83592fb07af2d5bfb4ad85475a605f694",  # 417472_grid.dat
    "b9fdfb33d749bc9fc6c3dda4523bb20ec49721b1aa8ba78b11d510c1702d7991",  # 743916_grid.dat
}


def _prefetched_example_grid(grid_file_path):
    """
    Return the local path of an already cached grid file whose bytes match a
    known example grid, or None. Never downloads.
    """
    if not isinstance(grid_file_path, str):
        return None
    local_path = autopack.CACHE_DIR["grids"] / grid_file_path.split("/")[-1]
    if not local_path.is_file():
        return None
    with open(local_path, "rb") as grid_file:
        digest = hashlib.file_digest(grid_file, "sha256").hexdigest()
    if digest not in TRUSTED_GRIDS:
        log.warning("Cached grid %s has unknown SHA-256 %s", local_path, digest)
        return None
    return str(local_path)


def pack(
    recipe,
    config_path=None,
    analysis_config_path=None,
    docker=False,
    hash=None,
):
    """
    Initializes an autopack packing from the command line
    :param recipe: string argument, path to recipe file, or a dictionary representing a recipe
    :param config_path: string argument, path to packing config file
    :param analysis_config_path: string argument, path to analysis config file
    :param docker: boolean argument, are we using docker
    :param hash: string argument, dedup hash identifier for tracking/caching results

    :return: void
    """
    packing_config_data = ConfigLoader(config_path, docker).config

    recipe_loader = RecipeLoader(
        recipe, packing_config_data["save_converted_recipe"], docker
    )
    recipe_data = recipe_loader.recipe_data
    if docker:
        # the server only loads example grid files it prefetched
        grid_file = _prefetched_example_grid(recipe_data.get("grid_file_path"))
        recipe_data["grid_file_path"] = grid_file
        if grid_file is None:
            packing_config_data["load_from_grid_file"] = False
    analysis_config_data = {}
    if analysis_config_path is not None:
        analysis_config_data = AnalysisConfigLoader(analysis_config_path).config

    helper_class = upy.getHelperClass()
    helper = helper_class(vi="nogui")
    autopack.helper = helper
    env = Environment(config=packing_config_data, recipe=recipe_data)
    env.helper = helper
    env.dedup_hash = hash

    log.info("Packing recipe: %s", recipe_data["name"])
    log.info("Outputs will be saved to %s", env.out_folder)

    if (
        packing_config_data["save_analyze_result"]
        or packing_config_data["number_of_packings"] > 1
    ):
        analyze = Analysis(
            env=env,
        )

        analyze.doloop(
            recipe_data,
            packing_config_data,
            env.boundingBox,
        )
        if analysis_config_path is not None:
            analyze.run_analysis_workflow(
                analysis_config=analysis_config_data,
                recipe_data=recipe_data,
            )
    else:
        env.buildGrid(rebuild=True)
        env.pack_grid(verbose=0, usePP=False)

    # Upload results to S3 for server-initiated packings (docker and hash are both provided)
    if docker and hash:
        handler = DATABASE_IDS.handlers().get(DATABASE_IDS.AWS)
        # temporarily using demo bucket before permissions are granted
        initialized_handler = handler(
            bucket_name="cellpack-demo",
            sub_folder_name="runs",
            region_name="us-west-2",
        )
        uploader = DBUploader(db_handler=initialized_handler)
        uploader.upload_packing_results_workflow(
            source_folder=env.out_folder,
            recipe_name=recipe_data["name"],
            dedup_hash=hash,
            config_data=packing_config_data,
            recipe_data=recipe_loader.serializable_recipe_data,
        )


def main():
    start_time = time.time()
    fire.Fire(pack)
    log.info(f"Workflow completed in {format_time(time.time() - start_time)}")


if __name__ == "__main__":
    main()
