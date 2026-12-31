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
"""The shared base class of the raman file parsers (.rod, WITec .txt)."""

from typing import Any, ClassVar

from pynxtools.dataconverter.readers.parsers.file_parser import FileParser

__all__: list[str] = []


class _RamanParser(FileParser):
    """
    The base class of every raman file parser.

    pynxtools chooses the parser for each file and calls ``parse``. The
    parser returns one ``ParsedData`` for the entry ``entry``:

    - ``data`` holds the spectrum arrays, used by ``@data:`` in the config file.
    - ``metadata`` holds the other values from the file, used by ``@attrs:``.

    Metadata keys that come from the file but are not used by the config file
    are written by the reader into a group named ``unused_attrs_group_name``.
    So no value from the file gets lost. Values that the parser makes itself,
    and file values it has used already, are marked as used.
    """

    # The name of the default config file in the config folder.
    config_file: ClassVar[str] = ""
    # The group in the entry that gets the unused metadata of the file.
    unused_attrs_group_name: ClassVar[str] = "unused_data"

    def post_process(self, eln_data: dict[str, Any]) -> None:
        """
        Add values that need the ELN file.

        The reader calls this once, after all input files are read. It does
        nothing here. A parser that needs ELN values overrides it and changes
        its entries in ``self.data``.
        """
        return None
