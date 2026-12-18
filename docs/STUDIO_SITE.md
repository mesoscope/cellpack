# cellPACK Studio Site

cellPACK studio allows users to edit example recipes, run packings, and visualize results in the browser.

* Production site: https://cellpack.allencell.org/
* GitHub repository: https://github.com/AllenCell/cellpack-client

### Publishing Recipes to cellPACK Studio
To add new example recipes to the client site, the recipe and its associated metadata must be uploaded to Firebase.

1. Set up access to the staging Firebase account, following [these instructions](https://github.com/mesoscope/cellpack/blob/main/docs/REMOTE_DATABASES.md#firebase-firestore)
2. Determine which recipe fields should be editable in the client, and create a JSON file specifying these editable fields following the schema outlined in [this example](https://github.com/mesoscope/cellpack/blob/0f140859824086d73edab008ff381b5e5717db8b/examples/client-data/example_editable_fields.json)
3. Follow cellPACK installation requirements [in README](https://github.com/mesoscope/cellpack?tab=readme-ov-file#installation)
4. Run the following script to upload necessary files to Firebase: `upload -s -r <path_to_recipe_file> -c <path_to_config_file> -f <path_to_editable_fields_file> -n "Name of Recipe" -o <local_path_to_simularium_result_file>`
5. If the recipe has a `grid_file_path`, add the SHA-256 of that grid file (`shasum -a 256 <grid_file>`) to `TRUSTED_GRIDS` in [`cellpack/bin/pack.py`](https://github.com/mesoscope/cellpack/blob/main/cellpack/bin/pack.py) and redeploy the server. The server only loads grid files listed there, and rebuilds the grid for any other recipe.
