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
"""Tests for the ROD (.rod / CIF-based) parser."""

from pathlib import Path

import pytest
from pynxtools.dataconverter.readers.parsers.probe import FileProbe

from pynxtools_raman.parsers.rod import (
    RodParser,
    _join_authors,
    _strip_cif_quotes,
    build_citation_fields,
)

ROD_FIXTURE = Path(__file__).parents[1] / "data" / "rod" / "rod_file_1000679.rod"
WITEC_FIXTURE = (
    Path(__file__).parents[1] / "data" / "witec" / "Si-wafer-Raman-Spectrum-1.txt"
)


@pytest.fixture(scope="module")
def parsed_rod_data() -> dict:
    """Parse the real K-cymrite fixture once and reuse it across tests.

    Deriving expectations from the actual fixture (rather than a hand-typed
    copy of its contents) keeps the tests honest if the fixture ever changes.
    """
    parser = RodParser()
    parser.get_cif_file_content(str(ROD_FIXTURE))
    return parser.extract_keys_and_values_from_cif()


class TestRodParser:
    """RodParser.extract_keys_and_values_from_cif against a real .rod file.

    Covers the different value shapes a .rod (CIF) file can contain: plain
    scalars, quoted scalars, multi-line semicolon-delimited text, loops of
    quoted strings, and numeric loops (which get cast to float).
    """

    def test_bare_numeric_scalar_stays_a_string(self, parsed_rod_data):
        # Non-loop values are never cast to float, only loop values are.
        assert parsed_rod_data["_journal_page_first"] == "114"
        assert parsed_rod_data["_journal_year"] == "2012"

    def test_quoted_scalar_is_unquoted(self, parsed_rod_data):
        assert parsed_rod_data["_journal_name_full"] == (
            "Journal of Mineralogical and Petrological Sciences"
        )

    def test_multiline_semicolon_value_is_joined_to_one_line(self, parsed_rod_data):
        assert parsed_rod_data["_publ_section_title"] == (
            "Raman and NMR spectroscopic characterization of high-pressure "
            "K-cymrite  (KAlSi3O8 H2O) and its anhydrous form (kokchetavite) : "
            "K-cymrite"
        )

    def test_loop_of_quoted_strings_stays_quoted(self, parsed_rod_data):
        # RodParser does not strip quotes from loop values; that is left to
        # downstream consumers such as build_citation_fields/_join_authors.
        assert parsed_rod_data["_publ_author_name"] == [
            "'Kanzaki, M.'",
            "'Xue, X.'",
            "'Amalberti, J.'",
            "'Zhang, Q.'",
        ]

    def test_numeric_loop_is_parsed_as_floats(self, parsed_rod_data):
        shifts = parsed_rod_data["_raman_spectrum.raman_shift"]
        intensities = parsed_rod_data["_raman_spectrum.intensity"]

        assert shifts[:3] == [50.0, 51.262, 52.523]
        assert intensities[:3] == [429.0, 438.0, 441.0]
        assert all(isinstance(value, float) for value in shifts)
        assert len(shifts) == len(intensities) == 1159

    def test_rod_and_publication_identifiers_are_parsed(self, parsed_rod_data):
        assert parsed_rod_data["_rod_database.code"] == "1000679"
        assert parsed_rod_data["_journal_paper_doi"] == "10.2465/jmps.111020i"


class TestCifQuoteHelpers:
    @pytest.mark.parametrize(
        "raw, expected",
        [
            ("'Kanzaki, M.'", "Kanzaki, M."),
            ('"Kanzaki, M."', "Kanzaki, M."),
            ("Kanzaki, M.", "Kanzaki, M."),
            ("  'Kanzaki, M.'  ", "Kanzaki, M."),
            ("", ""),
        ],
    )
    def test_strip_cif_quotes(self, raw, expected):
        assert _strip_cif_quotes(raw) == expected

    @pytest.mark.parametrize(
        "author_names, expected",
        [
            (
                ["'Kanzaki, M.'", "'Xue, X.'", "'Amalberti, J.'", "'Zhang, Q.'"],
                "Kanzaki, M.; Xue, X.; Amalberti, J.; Zhang, Q.",
            ),
            ("'Kanzaki, M.'", "Kanzaki, M."),
            (["'Kanzaki, M.'", "", None], "Kanzaki, M."),
            ([], None),
            (None, None),
            ("", None),
        ],
    )
    def test_join_authors(self, author_names, expected):
        assert _join_authors(author_names) == expected


class TestBuildCitationFields:
    def test_real_rod_entry_produces_both_citations(self, parsed_rod_data):
        fields = build_citation_fields(parsed_rod_data)

        assert fields["rod_citation_publication_author"] == (
            "Kanzaki, M.; Xue, X.; Amalberti, J.; Zhang, Q."
        )
        assert fields["rod_citation_publication_description"] == (
            "Raman and NMR spectroscopic characterization of high-pressure "
            "K-cymrite  (KAlSi3O8 H2O) and its anhydrous form (kokchetavite) : "
            "K-cymrite. Journal of Mineralogical and Petrological Sciences, "
            "114, 114-119 (2012)."
        )
        assert fields["rod_citation_rod_url"] == (
            "https://solsa.crystallography.net/rod/1000679.html"
        )
        assert (
            "Entry 1000679 in the Raman Open Database (ROD)"
            in (fields["rod_citation_rod_description"])
        )
        assert "CC0 1.0" in fields["rod_citation_rod_description"]
        assert "10.1107/S1600576719004229" in fields["rod_citation_rod_description"]

    def test_empty_input_produces_no_citations(self):
        assert build_citation_fields({}) == {}

    @pytest.mark.parametrize(
        "raman_data, expected_missing_keys",
        [
            # No publication data at all: only the (always-available) ROD
            # record citation should be built.
            (
                {"_rod_database.code": "1000679"},
                [
                    "rod_citation_publication_author",
                    "rod_citation_publication_description",
                ],
            ),
            # No ROD code: only the publication citation should be built.
            (
                {
                    "_publ_author_name": "'Kanzaki, M.'",
                    "_journal_paper_doi": "10.2465/jmps.111020i",
                },
                ["rod_citation_rod_url", "rod_citation_rod_description"],
            ),
        ],
    )
    def test_partial_input_only_builds_available_citations(
        self, raman_data, expected_missing_keys
    ):
        fields = build_citation_fields(raman_data)

        for key in expected_missing_keys:
            assert key not in fields

    def test_single_author_string_is_accepted(self):
        fields = build_citation_fields(
            {
                "_publ_author_name": "'Kanzaki, M.'",
                "_journal_paper_doi": "10.2465/jmps.111020i",
            }
        )

        assert fields["rod_citation_publication_author"] == "Kanzaki, M."

    def test_doi_alone_produces_no_description(self):
        # `doi` itself is mapped directly from `_journal_paper_doi` in
        # config_file_rod.json (not synthesized here). With no title/journal/
        # volume/pages/year to build a sentence from, no description key
        # should be added, and this must not raise.
        fields = build_citation_fields({"_journal_paper_doi": "10.2465/jmps.111020i"})

        assert fields == {}

    def test_pages_fall_back_to_whichever_page_is_available(self):
        fields = build_citation_fields(
            {
                "_publ_section_title": "Some title",
                "_journal_page_first": "114",
            }
        )
        assert "114" in fields["rod_citation_publication_description"]

        fields = build_citation_fields(
            {
                "_publ_section_title": "Some title",
                "_journal_page_last": "119",
            }
        )
        assert "119" in fields["rod_citation_publication_description"]


def rod_entry(file: Path = ROD_FIXTURE):
    """Read a .rod file with RodParser and return its one entry."""
    parser = RodParser()
    parser.parse(FileProbe.from_path(file))
    return parser.data["entry"]


@pytest.mark.parametrize(
    "file, accepted",
    [
        pytest.param(ROD_FIXTURE, True, id="rod-file"),
        pytest.param(WITEC_FIXTURE, False, id="witec-file"),
    ],
)
def test_rod_parser_accepts_only_rod_files(file, accepted):
    """RodParser accepts the .rod example and turns down the WITec example."""
    assert bool(RodParser.match(FileProbe.from_path(file))) is accepted


def test_rod_parser_rejects_a_rod_file_that_is_not_cif(tmp_path):
    """A .rod file without a data_ line is not read, and the reason says why."""
    file = tmp_path / "not_cif.rod"
    file.write_text("this is not a CIF file\n", encoding="utf-8")
    result = RodParser.match(FileProbe.from_path(file))
    assert not result
    assert "expected format" in result.reason


def test_spectrum_goes_to_data_and_the_rest_to_metadata():
    """The two spectrum arrays are data; the other CIF values are metadata."""
    entry = rod_entry()
    assert set(entry.data) == {
        "_raman_spectrum.intensity",
        "_raman_spectrum.raman_shift",
    }
    assert entry.data["_raman_spectrum.intensity"].dtype == float
    assert entry.metadata["_rod_database.code"] == "1000679"
    assert "_raman_spectrum.intensity" not in entry.metadata


def test_rod_id_stays_text():
    """The ROD id is not turned into a number, so it is written as 1000679."""
    assert rod_entry().get_metadata("_rod_database.code") == "1000679"


def test_resolution_and_grating_are_added():
    """The resolution in 1/cm becomes a resolution in nm, the groove density a period."""
    metadata = rod_entry().metadata
    assert metadata["wavelength_resolution/physical_quantity"] == "wavelength"
    assert metadata["wavelength_resolution/resolution"] == pytest.approx(0.0238144)
    assert metadata["wavelength_resolution/resolution/@units"] == "nm"
    assert metadata["grating/period"] == pytest.approx(1 / 1200)


@pytest.mark.parametrize(
    "key, unused",
    [
        pytest.param("_rod_data_source.file", True, id="file-key-not-used-yet"),
        pytest.param("_publ_author_name", False, id="used-for-citation"),
        pytest.param("_raman_measurement_device.resolution", False, id="used-for-nm"),
        pytest.param("rod_citation_rod_url", False, id="made-by-the-parser"),
        pytest.param("wavelength_resolution/resolution", False, id="made-too"),
    ],
)
def test_only_file_keys_that_are_not_used_count_as_unused(key, unused):
    """
    Only keys of the file that the parser did not use itself start as unused.

    The reader writes these keys into the group unused_rod_keys, unless the
    config file uses them.
    """
    assert (key in rod_entry().unused_metadata) is unused


def test_theoretical_spectrum_gives_no_entry(tmp_path, caplog):
    """A .rod file with a theoretical spectrum is skipped with a warning."""
    text = ROD_FIXTURE.read_text(encoding="utf-8")
    text = text.replace(
        "_raman_spectrum.intensity", "_raman_theoretical_spectrum.intensity"
    )
    file = tmp_path / "theoretical.rod"
    file.write_text(text, encoding="utf-8")
    parser = RodParser()
    parser.parse(FileProbe.from_path(file))
    assert parser.data == {}
    assert "Theoretical Raman data .rod file found" in caplog.text
