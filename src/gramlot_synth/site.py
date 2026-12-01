# Copyright 2026 Softwell S.r.l. - SPDX-License-Identifier: Apache-2.0
"""The Kajenn configuration recipe: `kajenn serve` reads it, `gramlot-synth` passes it."""

from pathlib import Path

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
        A deployment that keeps the samples in object storage declares `samples:` as an s3 mount."""
        section = cfg.storage(app=StorageManager, storage_key=self.storage_key)
        self.storage_mounts(section)
        section.local(name="samples", base_path=str(Path.cwd() / SAMPLES_FOLDER))
