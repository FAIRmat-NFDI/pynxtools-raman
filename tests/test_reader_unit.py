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
"""Tests for how RamanReader uses the file parsers of pynxtools, as opposed
to tests/test_reader.py's end-to-end conversion test."""

import shutil
from pathlib import Path

import pytest
from pynxtools.dataconverter.readers.parsers.registry import UnsupportedFileError
from pynxtools.dataconverter.template import Template

from pynxtools_raman.reader import RamanReader

DATA = Path(__file__).parent / "data"
ROD_FILE = DATA / "rod" / "rod_file_1000679.rod"
WITEC_FILE = DATA / "witec" / "Si-wafer-Raman-Spectrum-1.txt"
WITEC_ELN = DATA / "witec" / "eln_data.yaml"
UNUSED_ROD = "/ENTRY[entry]/COLLECTION[unused_rod_keys]"


def read(*files: Path, **kwargs) -> Template:
    """Read the files with the raman reader and return the filled template."""
    return RamanReader().read(
        template=Template(), file_paths=tuple(str(file) for file in files), **kwargs
    )


def test_rod_id_is_written_as_text():
    """The ROD id 1000679 is written as it is, not as 1000679.0."""
    template = read(ROD_FILE)
    assert template["/ENTRY[entry]/identifierNAME[identifier_entry]"] == "1000679"


@pytest.mark.parametrize(
    "key, written",
    [
        pytest.param("_rod_data_source.file", True, id="unused-file-key"),
        pytest.param("_rod_database.code", False, id="used-by-the-config"),
        pytest.param("_publ_author_name", False, id="used-for-the-citation"),
    ],
)
def test_unused_rod_keys_are_kept(key, written):
    """Keys of the .rod file that nothing used go into the unused_rod_keys group."""
    template = read(ROD_FILE)
    assert (template.get(f"{UNUSED_ROD}/{key}") is not None) is written


def test_unused_values_are_written_as_text():
    """The unused values are written as text, as they are in the file."""
    template = read(ROD_FILE)
    assert template[f"{UNUSED_ROD}/_raman_measurement.range_min"] == "50.000"


def test_eln_values_are_found_by_instance_names():
    """
    A bare @eln finds the ELN value with the same instance names.

    The config key .../detector_TYPE[detector_ccd]/detector_channel_type
    finds instrument/detector_ccd/detector_channel_type in the ELN file.
    """
    template = read(WITEC_FILE, WITEC_ELN)
    key = (
        "/ENTRY[entry]/INSTRUMENT[instrument]/detector_TYPE[detector_ccd]"
        "/detector_channel_type"
    )
    assert template[key] == "multichannel"


def test_witec_raman_shift_axis_is_written():
    """The Raman shift axis is calculated from the ELN laser wavelength."""
    template = read(WITEC_FILE, WITEC_ELN)
    axis = template["/ENTRY[entry]/DATA[data]/AXISNAME[x_values_raman]"]
    assert len(axis) == len(template["/ENTRY[entry]/DATA[data]/AXISNAME[x_values]"])


def test_two_data_files_are_an_error():
    """One conversion reads one data file, so a second one is an error."""
    with pytest.raises(ValueError, match="more than one file"):
        read(ROD_FILE, WITEC_FILE, WITEC_ELN)


def test_unknown_text_file_is_an_error(tmp_path):
    """A .txt file that is not a WITec export stops the conversion."""
    notes = tmp_path / "notes.txt"
    notes.write_text("just some random text\n", encoding="utf-8")
    with pytest.raises(UnsupportedFileError):
        read(ROD_FILE, notes)


def test_unknown_text_file_can_be_skipped(tmp_path, caplog):
    """With skip_unsupported, the unknown file is skipped with a warning."""
    notes = tmp_path / "notes.txt"
    notes.write_text("just some random text\n", encoding="utf-8")
    template = read(ROD_FILE, notes, skip_unsupported=True)
    assert template["/ENTRY[entry]/identifierNAME[identifier_entry]"] == "1000679"
    assert "Ignoring file" in caplog.text


def test_upper_case_extension_is_read(tmp_path):
    """A file named .ROD is read like a .rod file."""
    upper = tmp_path / "record.ROD"
    shutil.copy(ROD_FILE, upper)
    template = read(upper)
    assert template["/ENTRY[entry]/identifierNAME[identifier_entry]"] == "1000679"


def test_physical_form_is_written():
    """
    The ROD key _[local]_chemical_compound_state gives the physical form.

    The parser renames it to _local_chemical_compound_state, so the config
    file must use that name. Then the key is no longer in the unused group.
    """
    template = read(ROD_FILE)
    assert template["/ENTRY[entry]/SAMPLE[sample]/physical_form"] == "powder"
    assert template.get(f"{UNUSED_ROD}/_local_chemical_compound_state") is None
