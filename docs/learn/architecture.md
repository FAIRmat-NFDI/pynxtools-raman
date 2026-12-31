# Reader architecture

`pynxtools-raman` is a `pynxtools` reader plugin. This page explains how it is put together: how the input files are read, and how the config file maps the data onto `NXraman` concepts. It assumes that you know `pynxtools` a little. The `pynxtools` pages on the [multi-format reader](https://fairmat-nfdi.github.io/pynxtools/learn/pynxtools/multi-format-reader.html){:target="_blank" rel="noopener"} and on [file parsers](https://fairmat-nfdi.github.io/pynxtools/learn/pynxtools/file-parsers.html){:target="_blank" rel="noopener"} explain the parts that all plugins share.

## One reader with two file parsers

`pynxtools-raman` registers one reader, `RamanReader`, as the `raman` entry point of `pynxtools`. It is built on the `MultiFormatReader` of `pynxtools`. The reader lists two file parsers, and `pynxtools` chooses the parser for each data file by looking at its content, not only at its extension:

| Input file | Read by | What it does |
| ---------- | ------- | ------------ |
| `.rod` | `RodParser` | Reads a Raman Open Database record (see [The WITec and ROD parsers](readers.md#the-rod-parser)). |
| `.txt` | `WitecParser` | Reads a WITec Alpha export (see [The WITec and ROD parsers](readers.md#the-witec-parser)). |
| `.yaml` / `.yml` | `pynxtools` | Reads an ELN file with metadata. |
| `.json` | `pynxtools` | Uses this config file instead of the default one. |

You don't choose a parser yourself. You pass your files to `pynx convert`, and each data file goes to the parser that recognizes it. A file that no parser recognizes stops the conversion with an error that says why. To skip such files instead, add `--skip-unsupported`. One conversion reads one data file: a `.rod` file brings its own metadata, while a WITec `.txt` file needs an ELN file for everything the export does not contain.

Each parser has a default config file, `config_file_rod.json` or `config_file_witec.json` in `src/pynxtools_raman/config/`. So you only give a config file (with `-c`, or as a `.json` input file) if you want to use your own.

## The config file

The config file is a flat JSON dictionary. Each key is a NeXus concept path; each value tells the converter where to get the data for that path from.

```json
{
  "/ENTRY[entry]/INSTRUMENT[instrument]/beam_incident/wavelength": "@eln",
  "/ENTRY[entry]/INSTRUMENT[instrument]/beam_incident/wavelength/@units": "nm"
}
```

### Config file keys are NeXus paths

A key like `/ENTRY[entry]/INSTRUMENT[instrument]/beam_incident/wavelength` is read segment by segment:

- `ENTRY[entry]` — creates a group named `entry`, tagged `NX_class=NXentry` (the uppercase word before the brackets is the NeXus base class, minus its `NX` prefix).
- `INSTRUMENT[instrument]` — inside `entry`, a group named `instrument`, tagged `NXinstrument`.
- `beam_incident` — no brackets, so the converter looks up what class this concept has in the application definition being used (`NXraman`, which says `beam_incident` is an `NXbeam`) rather than requiring you to spell it out.
- `wavelength` — a field inside `beam_incident`.

A trailing `/@name` segment sets an attribute instead of a field — e.g. `.../wavelength/@units` sets the `units` attribute on the `wavelength` field.

### Config file values select where the data comes from

A value has the form `@<PREFIX>:<PATH>`, where `<PREFIX>` is `eln`, `attrs`, `data`, or omitted entirely:

- `@eln:<PATH>` looks `<PATH>` up in the ELN file.
- `@attrs:<PATH>` looks `<PATH>` up in the metadata that the parser read: instrument settings, sample information and values that the parser calculated. Most of `config_file_rod.json` uses this, since almost everything in a `.rod` file (unit cell, instrument fields, citations, ...) is metadata *about* the measurement.
- `@data:<PATH>` looks `<PATH>` up in the measured data, the spectrum arrays (intensity, Raman shift, WITec's x and y columns). Only the `NXdata` fields use this.
- A plain value without `@`, e.g. `"nm"` or `532`, is written as it is.

A bare `"@eln"` without a path finds the ELN value with the same names as the config key, without the class names in front of the brackets. So `/ENTRY[entry]/INSTRUMENT[instrument]/beam_incident/wavelength` finds `instrument: beam_incident: wavelength:` in the ELN file. This is why most keys in `config_file_witec.json` are just `"@eln"`. See the `pynxtools` page on the [multi-format reader](https://fairmat-nfdi.github.io/pynxtools/learn/pynxtools/multi-format-reader.html){:target="_blank" rel="noopener"} for the details.

`pynxtools` also converts each value to the type that `NXraman` asks for. For example, the ROD id `1000679` is written as text, and a wavelength `488` as a number.

### Fallback lists

A value can also be a JSON-encoded list of `@`-prefixed candidates, tried in order until one resolves to something non-empty:

```json
"/ENTRY[entry]/SAMPLE[sample]/name": "['@attrs:_chemical_name_mineral','@attrs:_chemical_name_systematic']"
```

`config_file_rod.json` uses this for fields that different Raman Open Database records populate differently — see [How-to > Adjust the config file](../how-tos/adjust_the_config_file.md#add-a-fallback-chain-for-a-field-that-comes-from-different-sources-depending-on-the-record).

## The file parsers

`RodParser` and `WitecParser` are file parsers of `pynxtools` (`FileParser`). They share a small base class, `_RamanParser`, in `src/pynxtools_raman/parsers/base.py`. Each parser has:

- `matches_file`: a quick check of the start of the file. A `.rod` file must have a `data_` line, and a WITec export must have a `[Header]` and a `[Data]` section. So a `.txt` file that is not a WITec export is not read by mistake.
- `_parse`: reads the file into one entry, `entry`, with the spectrum arrays as data (for `@data:`) and all other values as metadata (for `@attrs:`).
- `post_process`: adds values that need the ELN file. The reader calls it after all input files are read.

The reader itself does not know the details of either format. After the config file is applied, it writes every metadata key of the file that no config key used into a group `COLLECTION[unused_rod_keys]` or `COLLECTION[unused_witec_keys]`. So no value of the file gets lost. See [Reference > Raman Open Database reader](../reference/rod.md) and [Reference > WITec Alpha reader](../reference/witec.md).

## Values that need more than one source

Some values are calculated, because they don't exist as a single field in the file. `RodParser` turns the spectral resolution in 1/cm into a wavelength resolution in nm, and the groove density of the grating into a grating period. It does this while reading the file. `WitecParser` turns the measured wavelength axis into a Raman shift axis, using the laser wavelength from the ELN file. It does this in `post_process`, because it needs the ELN file. See [Learn > The WITec and ROD parsers](readers.md) for the details.
