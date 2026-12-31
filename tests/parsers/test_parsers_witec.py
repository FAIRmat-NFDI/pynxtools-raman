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
"""Tests for the WITec Alpha (.txt) parser."""

from pathlib import Path

import numpy as np
import pytest
from pynxtools.dataconverter.readers.parsers.parsed_data import ParsedData
from pynxtools.dataconverter.readers.parsers.probe import FileProbe

from pynxtools_raman.parsers.witec import WitecParser, raman_shift

WITEC_FIXTURE = (
    Path(__file__).parents[1] / "data" / "witec" / "Si-wafer-Raman-Spectrum-1.txt"
)
ROD_FIXTURE = Path(__file__).parents[1] / "data" / "rod" / "rod_file_1000679.rod"
LASER_KEY = "/ENTRY/instrument/beam_incident/wavelength"


@pytest.fixture(scope="module")
def witec_entry() -> ParsedData:
    """Read the WITec example file once and return its one entry."""
    parser = WitecParser()
    parser.parse(FileProbe.from_path(WITEC_FIXTURE))
    return parser.data["entry"]


@pytest.mark.parametrize(
    "file, accepted",
    [
        pytest.param(WITEC_FIXTURE, True, id="witec-file"),
        pytest.param(ROD_FIXTURE, False, id="rod-file"),
    ],
)
def test_witec_parser_accepts_only_witec_files(file, accepted):
    """WitecParser accepts the WITec example and turns down the .rod example."""
    assert bool(WitecParser.match(FileProbe.from_path(file))) is accepted


def test_witec_parser_rejects_other_text_files(tmp_path):
    """A .txt file without [Header] and [Data] is not read, and the reason says why."""
    file = tmp_path / "notes.txt"
    file.write_text("just some random text\n", encoding="utf-8")
    result = WitecParser.match(FileProbe.from_path(file))
    assert not result
    assert "expected format" in result.reason


def test_data_arrays_are_extracted(witec_entry):
    """The [Data] section gives two arrays of the same length."""
    x_values = witec_entry.data["data/x_values"]
    y_values = witec_entry.data["data/y_values"]
    assert isinstance(x_values, np.ndarray)
    assert len(x_values) == len(y_values) > 0


def test_header_fields_land_in_metadata(witec_entry):
    """The [Header] section gives the metadata, as text."""
    assert witec_entry.metadata["XAxisUnit"] == "nm"
    assert witec_entry.metadata["PositionUnit"] == "µm"
    assert witec_entry.metadata["SizeX"] == "1"


def test_data_unit_is_normalized(witec_entry):
    """The header value "CCD cts" is not a unit, so it becomes "counts"."""
    assert witec_entry.metadata["DataUnit"] == "counts"


def test_header_fields_start_out_unused(witec_entry):
    """No config file has used the header fields yet."""
    assert "PositionX" in witec_entry.unused_metadata


@pytest.mark.parametrize(
    "measured, expected",
    [
        pytest.param(500.0, 0.0, id="same-as-laser"),
        pytest.param(550.0, -(1e7 / 550.0 - 1e7 / 500.0), id="longer-wavelength"),
    ],
)
def test_raman_shift(measured, expected):
    """The Raman shift is 1e7 / laser wavelength - 1e7 / measured wavelength."""
    shift = raman_shift(500.0, np.array([measured]))
    assert shift == pytest.approx([expected], abs=1e-9)


def test_post_process_adds_the_raman_shift_axis():
    """post_process uses the laser wavelength from the ELN file."""
    parser = WitecParser()
    parser.data["entry"] = ParsedData(data={"data/x_values": np.array([550.0])})
    parser.post_process(eln_data={LASER_KEY: 500.0})
    expected = -(1e7 / 550.0 - 1e7 / 500.0)
    assert parser.data["entry"].data["data/x_values_raman"] == pytest.approx([expected])


def test_post_process_without_laser_wavelength_warns(caplog):
    """Without a laser wavelength there is no Raman shift axis, and a warning."""
    parser = WitecParser()
    parser.data["entry"] = ParsedData(data={"data/x_values": np.array([550.0])})
    parser.post_process(eln_data={})
    assert "data/x_values_raman" not in parser.data["entry"].data
    assert "has no laser wavelength" in caplog.text
