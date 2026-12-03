# Improving the translation

The public English is deliberately stored as ordinary TSV files so a contributor can review and improve it without
understanding the game's binary formats.

## Where the words live

- `translation/en/*.tsv` — dialogue, narration, choices, menus, names, haiku, insect data, items and system text.
- `translation/images/diary.tsv` — picture-diary prose.
- `translation/images/diary_art.tsv` — lettering drawn into diary illustrations.
- `translation/images/ui.tsv` — menu and interface artwork.
- `translation/images/zukan.tsv` — insect-encyclopedia pages.
- `docs/translation/glossary.tsv` — recurring names, terms and style decisions.

The stable key in the first column identifies the Japanese source. Do not change it. Translation rows may also
carry protected values such as `{name}`, `{num}` or `<pXX>`; preserve each exactly and in the same order.

## Review workflow

1. Read the full scene or surrounding rows, not only the sentence being changed.
2. Check names and recurring terms against the glossary.
3. Write natural English that keeps the speaker's age, tone and relationship to the listener.
4. Preserve Japanese cultural details unless comprehension genuinely requires a short explanation.
5. Run the validator:

   ```text
   py -3.12 tools/script.py check translation/en/*.tsv
   ```

   It checks keys, protected tokens, available glyphs, page structure, printf fields and measured line widths.
6. When possible, build and play the affected scene. Text that validates can still be wrong in context.

`docs/translation/BATCH_CONTRACT.md` documents every column, validation class and screen-specific limit. The build
pipeline in `docs/BUILDING.md` explains how accepted TSVs become game files.

## Translation philosophy

The goal is to let an English-speaking player experience this Japanese game, not to relocate its setting. Keep the
Japanese voices, names, food, customs and rural Hokkaido texture. Prefer clear, characterful English over literal
word order, but do not add jokes, facts or relationships absent from the scene.

If a choice is uncertain, open an issue or pull request with the Japanese, the surrounding context and the options
you considered. Documented uncertainty is more useful than a confident guess.
