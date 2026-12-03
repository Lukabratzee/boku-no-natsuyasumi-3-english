# Contributing

Corrections and improvements are welcome: translation wording, terminology, image text, layout, reverse-engineering
notes, build tools and documentation all belong here.

## Ground rules

- Do not commit game files, decrypted executables, extracted Japanese assets, saves, screenshots containing private
  information, or generated `extract/`, `work/` and `build/` folders.
- Base technical changes on the Japanese disc release BCJS30010 version 01.03.
- Keep pull requests focused and explain what changed, why, and how it was checked.
- Treat other contributors respectfully. Translation choices can be subjective; evidence and in-game context are
  more useful than certainty.

## Improving the English

1. Read `docs/TRANSLATING.md`, `docs/translation/BATCH_CONTRACT.md` and
   `docs/translation/glossary.tsv`.
2. Edit the smallest relevant file under `translation/en/` or `translation/images/`. Keep keys and protected
   tokens unchanged.
3. Run:

   ```text
   py -3.12 tools/script.py check translation/en/*.tsv
   ```

4. If you have your own game dump, build and inspect the affected scene or screen. A screenshot is useful in a
   pull request, but is not required for a wording-only correction.
5. Describe the Japanese line or screen, the old English, the proposed English and the context supporting it.

Avoid rewriting a line in isolation when the change affects a name, recurring term or character voice. Update the
glossary and every affected occurrence together.

## Technical changes

Start with `docs/BUILDING.md` and the relevant file in `docs/findings/`. Each tool has a module docstring and most
run a self-check before touching outputs. Use `tools/build_all.py` for the complete validation path. Changes to file
formats, the EBOOT or the patcher should include the smallest reproducible check that would fail without the fix.

## Pull requests

Fork the repository, create a descriptive branch, commit your focused change and open a pull request. By
contributing, you agree that code is licensed under MIT and translation or translation-note contributions are
licensed under CC BY-SA 4.0, matching the repository.
