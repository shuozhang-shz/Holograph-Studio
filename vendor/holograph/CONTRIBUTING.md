# Contributing

Thank you for helping. Bug reports, homeworks that come out wrong, and pull requests are all welcome.

## Reporting a problem

Open an issue with:

- the command you ran and the full message (`--debug` prints the Python traceback);
- the smallest Markdown / LaTeX that shows the problem (please write your own example: do not attach someone else's homework);
- what you expected, and a screenshot of what you got.

## Working on the code

```bash
pip install -e ".[dev]"
holograph download
python -m pytest            # layout rules; plus an end-to-end render when the presets and XeLaTeX are there
```

- Keep changes small and focused; explain in the pull request what you changed and why.
- New layout rules come with a test in `tests/test_layout.py`.
- Code is MIT. By contributing you agree that your contribution is released under the MIT licence.

## Handwriting data

Do not submit anyone's handwriting, homework or glyph sheets: not yours, not anyone else's. Profiles built from a person's own writing stay on their machine (`data/`, ignored by git). The released preset hands are built only from public datasets and generated drafts.

## Conduct

Be kind and assume good faith. Harassment of any kind is not tolerated; maintainers may remove comments or contributors that break this.
