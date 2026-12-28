# Release packager contributor guide

The release packager is a Python 3 standard-library CLI. It can be tested
without the game, launcher, real DLLs, external services or API credentials.

## Commands

From the repository root:

```sh
python tools/make-release.py --universal --loader path/to/xinput1_4.dll --payload path/to/bbc_mods.dll --plugin path/to/example.dll --version 1.2.3 --out dist
python tools/make-release.py --exe path/to/launcher.exe --version 1.2.3 --out dist
```

These examples are placeholders for files produced by the existing build.

| Option | Contract |
|---|---|
| `--universal` | Select universal DLL packaging. |
| `--loader`, `--payload` | Required regular files in universal mode. Archive paths are fixed. |
| `--plugin` | Repeatable file paths; basenames must be unique ignoring case because archive paths are flattened into `bin/mods/`. |
| `--exe` | Required regular file in legacy mode. |
| `--version` | Release version string used in artifact names and catalog. Use a simple release version, e.g. 1.2.3. |
| `--out` | Destination directory. |
| `--manager`, `--manager-version` | Optional manager metadata; supply both to update manager information. |
| `--runtime` | Optional legacy runtime directory copied under `bin/`. |

Optional asset flags are listed by `python tools/make-release.py --help`.

## Output and API contract

- Universal mode writes `bbc-mods-universal-<version>.zip`; legacy mode
  writes `bbc-launcher-<version>.zip`.
- Both write `catalog.json` in the output directory and update
  `manager/catalog.json` in the checkout. Use a disposable checkout for
  packaging experiments.
- Universal catalog fields include file name, SHA-256, byte size, loader
  and payload hashes, and a plugin map keyed by `mods/<basename>`.
- Legacy metadata is stored under `package`.
- Invalid required files and case-insensitive duplicate plugin basenames
  exit with an argparse error before creating or truncating the archive.
- Optional file handling is unchanged; this validation does not make
  packaging transactional or guarantee recovery from disk/permission
  errors during writes.

The loader's existing public README documents a separate native plugin
entry point: `extern "C" fn bbc_mod_init(base: usize, tls_index: u32)`.
The packager only bundles files; it does not validate DLL contents or
runtime ABI compatibility.

## Verification

```sh
python -m unittest discover -s tests -p test_make_release.py -v
```

Tests operate on temporary directories, using synthetic bytes and a
minimal catalog. The suite validates rejection of invalid input,
preservation of existing release files, archive entries, catalog hashes,
and both universal and legacy modes. CI runs the suite on Windows.
Actual runtime validation remains a separate maintainer task.
