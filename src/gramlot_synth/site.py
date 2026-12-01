# Copyright 2026 Softwell S.r.l. - SPDX-License-Identifier: Apache-2.0
"""The Kajenn configuration recipe: `kajenn serve` reads it, `gramlot-synth` passes it."""

from kajenn.config.templates import DefaultConfiguration

from gramlot_synth.application import SynthApplication


class Site(DefaultConfiguration):
    def applications_section(self, cfg):
        cfg.applications().application(code="synth", mount="synth", app_class=SynthApplication)
