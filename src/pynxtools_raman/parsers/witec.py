#
# Copyright The NOMAD Authors.
#
# This file is part of NOMAD. See https://nomad-lab.eu for further info.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
"""The file parser for .txt exports of WITec Alpha Raman spectrometers."""

import logging
from typing import Any

import numpy as np
from pynxtools.dataconverter.readers.parsers.parsed_data import ParsedData
from pynxtools.dataconverter.readers.parsers.probe import FileProbe

from pynxtools_raman.parsers.base import _RamanParser

logger = logging.getLogger("pynxtools")

__all__ = ["WitecParser"]

# WITec's own DataUnit strings aren't always valid unit strings on their own
# (e.g. a CCD detector's counts are exported as "CCD cts", not "counts").
# Only entries actually observed in exported files should be added here.
_WITEC_ALIASES = {
    "DataUnit": ("CCD cts", "counts"),
}

# The ELN key that ends with this gives the wavelength of the laser.
_LASER_WAVELENGTH_KEY = "/beam_incident/wavelength"


class WitecParser(_RamanParser):
    """
    Reads .txt exports from WITec Alpha Raman spectrometers.

    The [Data] section gives the measured x and y arrays. The [Header]
    section gives the metadata, e.g. the units of the axes.
    """

    supported_file_extensions = (".txt",)
    supported_vendor = "WITec"
    config_file = "config_file_witec.json"
    unused_attrs_group_name = "unused_witec_keys"

    @classmethod
    def matches_file(cls, probe: FileProbe) -> bool:
        """A WITec export has a [Header] and a [Data] section in its first 50 lines."""
        if probe.text_head is None:
            return False
        head = "\n".join(probe.text_head.splitlines()[:50])
        return "[Header]" in head and "[Data]" in head

    def _parse(self, probe: FileProbe, **options: Any) -> dict[str, ParsedData]:
        """Read the header and the data of the file into the entry ``entry``."""
        with open(probe.path, encoding="utf-8") as witec_file:
            lines = witec_file.readlines()

        header_dict: dict[str, str] = {}
        data: list[list[float]] = []
        line_count = 0
        data_mini_header_length = 0

        # Track current section
        current_section = None

        for line in lines:
            line_count += 1
            # Remove any leading/trailing whitespace
            line = line.strip()
            # Go through the lines and define two different regions "Header" and
            # "Data", as these need different methods to extract the data.
            if line.startswith("[Header]"):
                current_section = "header"
                continue
            elif line.startswith("[Data]"):
                data_mini_header_length = line_count + 2
                current_section = "data"
                continue

            # Parse the header section
            if current_section == "header" and "=" in line:
                key, value = line.split("=", 1)
                header_dict[key.strip()] = value.strip()

            # Parse the data section
            elif current_section == "data" and "," in line:
                # The header is set exactly until the float-like column data starts
                if line_count > data_mini_header_length:
                    values = line.split(",")
                    data.append([float(values[0].strip()), float(values[1].strip())])

        # Transform: [[A, B], [C, D], [E, F]] into [[A, C, E], [B, D, F]]
        transposed = [list(item) for item in zip(*data)]

        # Convert values to a normalized representation.
        for key, (old, new) in _WITEC_ALIASES.items():
            if header_dict.get(key) == old:
                header_dict[key] = new

        # [Header] fields (e.g. XAxisUnit, DataUnit, PositionX, ...) are
        # metadata about the measurement, not the measurement itself.
        entry = ParsedData(
            data={
                "data/x_values": np.array(transposed[0]),
                "data/y_values": np.array(transposed[1]),
            },
            metadata=dict(header_dict),
        )
        return {"entry": entry}

    def post_process(self, eln_data: dict[str, Any]) -> None:
        """
        Add the Raman shift axis, ``data/x_values_raman``.

        It is calculated from the measured wavelengths and the laser
        wavelength in the ELN file (``instrument/beam_incident/wavelength``).
        Without a laser wavelength there is no Raman shift axis, and a
        warning says so.
        """
        laser_keys = [key for key in eln_data if key.endswith(_LASER_WAVELENGTH_KEY)]
        if not laser_keys:
            logger.warning(
                "The ELN file has no laser wavelength "
                "(instrument/beam_incident/wavelength), so the Raman shift "
                "axis x_values_raman is not written."
            )
            return
        laser_wavelength = eln_data[laser_keys[0]]
        for entry in self.data.values():
            entry.data["data/x_values_raman"] = raman_shift(
                laser_wavelength, entry.data["data/x_values"]
            )


def raman_shift(laser_wavelength: float, wavelengths: np.ndarray) -> np.ndarray:
    """
    Turn measured wavelengths (nm) into a Stokes Raman shift (1/cm).

    The shift is 1e7 / laser wavelength - 1e7 / measured wavelength.
    Example: a laser at 532 nm and a measured 550 nm give about 615 1/cm.
    """
    return -(1e7 / np.asarray(wavelengths) - 1e7 / np.asarray(laser_wavelength))
