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
"""The reader for Raman data: WITec .txt exports and Raman Open Database .rod files."""

from importlib.resources import files
from importlib.resources.abc import Traversable
from typing import ClassVar

from pynxtools.dataconverter.readers.multi.reader import MultiFormatReader
from pynxtools.dataconverter.readers.parsers.file_parser import FileParser
from pynxtools.dataconverter.template import Template

from pynxtools_raman.parsers import RodParser, WitecParser, _RamanParser


class RamanReader(MultiFormatReader):
    """Converts Raman data into NeXus files that follow NXraman."""

    supported_nxdls = ["NXraman"]

    # pynxtools finds the parser for each data file.
    file_parsers: ClassVar[list[type[FileParser]]] = [RodParser, WitecParser]
    # The default config file of each parser. A config file of the user
    # (-c or a .json input file) wins over these.
    parser_configs: ClassVar[dict[type[FileParser], Traversable]] = {
        parser: files("pynxtools_raman") / "config" / parser.config_file
        for parser in (RodParser, WitecParser)
    }

    def __init__(self, *args, **kwargs):
        """Let pynxtools read the ELN files and the config files of the user."""
        super().__init__(*args, **kwargs)
        self.extensions = {
            ".yml": self.handle_eln_file,
            ".yaml": self.handle_eln_file,
            ".json": self.set_config_file,
        }

    def post_process(self) -> None:
        """
        Let each parser add the values that need the ELN file.

        A .rod file with a theoretical spectrum gives no entry. Then nothing
        is written, also not the fixed values of the config file.
        """
        for parser, _ in self.parsed_files:
            if isinstance(parser, _RamanParser):
                parser.post_process(self.eln_data)
        if not self.parsed:
            self.config_dict.clear()

    def finalize(self, template: Template) -> None:
        """
        Write the metadata that no config key used into its own group.

        Example: an unused ROD key ``_rod_data_source.file`` is written to
        ``/ENTRY[entry]/COLLECTION[unused_rod_keys]/_rod_data_source.file``,
        as text. So no value of the file gets lost. Then the default steps of
        pynxtools follow.
        """
        for parser, _ in self.parsed_files:
            if not isinstance(parser, _RamanParser):
                continue
            group = parser.unused_attrs_group_name
            for name, entry in parser.data.items():
                for key in sorted(entry.unused_metadata):
                    path = f"/ENTRY[{name}]/COLLECTION[{group}]/{key}"
                    template[path] = f"{entry.metadata[key]}"
        super().finalize(template)


READER = RamanReader
