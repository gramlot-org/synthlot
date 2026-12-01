# Copyright 2026 Softwell S.r.l. - SPDX-License-Identifier: Apache-2.0
"""The Kajenn configuration recipe: `kajenn serve` reads it, `gramlot-synth` passes it."""

import os
from pathlib import Path

from genro_bag.resolvers import EnvResolver
from genro_storage import StorageManager
from kajenn.config.templates import DefaultConfiguration

from gramlot_synth.application import SynthApplication

# The folder of the sample sets, beside the deployment directory. `gramlot-synth samples build` writes it.
SAMPLES_FOLDER = "samples"


class Site(DefaultConfiguration):
    def applications_section(self, cfg):
        cfg.applications().application(code="synth", mount="synth", app_class=SynthApplication)

    def storage_section(self, cfg):
        """The default `site:` and `home:` mounts, and `samples:` for the sample sets of the sampler.

        With GRAMLOT_SYNTH_SAMPLES_BUCKET, `samples:` is that S3 bucket: the endpoint, the region and
        the keys come from GRAMLOT_SYNTH_SAMPLES_ENDPOINT, _REGION, _ACCESS_KEY and _SECRET_KEY.
        Without it, `samples:` is the folder `samples` of the deployment directory."""
        section = cfg.storage(app=StorageManager, storage_key=self.storage_key)
        self.storage_mounts(section)
        bucket = os.environ.get("GRAMLOT_SYNTH_SAMPLES_BUCKET")
        if bucket:
            section.s3(name="samples", bucket=bucket,
                       endpoint_url=EnvResolver("GRAMLOT_SYNTH_SAMPLES_ENDPOINT"),
                       region=os.environ.get("GRAMLOT_SYNTH_SAMPLES_REGION"),
                       access_key=EnvResolver("GRAMLOT_SYNTH_SAMPLES_ACCESS_KEY"),
                       secret_key=EnvResolver("GRAMLOT_SYNTH_SAMPLES_SECRET_KEY"))
        else:
            # genro-storage refuses a local mount on a missing folder: an empty folder is "no sample set".
            folder = Path.cwd() / SAMPLES_FOLDER
            folder.mkdir(exist_ok=True)
            section.local(name="samples", base_path=str(folder))
