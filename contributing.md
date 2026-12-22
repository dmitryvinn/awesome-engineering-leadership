# Contributing to Awesome Engineering Leadership

Thank you for your interest in contributing! This list is community-driven, and we welcome additions from engineering leaders at all levels.

## How to Contribute

### Adding a Resource

1. **Fork** this repository
2. **Edit** `README.md` to add your resource in the appropriate section
3. **Submit** a pull request with a clear description of what you're adding and why

### Resource Format

Each resource should follow this format:

```markdown
- [Title](URL) by *Author* — Brief description (under 200 characters)
```

For books:
```markdown
- [Book Title](URL) by *Author Name* — One-line description of the book's focus and value.
```

For articles:
```markdown
- [Article Title](URL) by *Author Name* — One-line description of the article's key insight.
```

### Quality Guidelines

Before submitting, please ensure your resource meets these criteria:

- **Relevant**: Directly related to engineering leadership, management, or technical leadership
- **High quality**: Well-written, insightful, and actionable
- **Accessible**: Available online (not behind a paywall, or clearly marked if it is)
- **Not a duplicate**: Check that the resource isn't already in the list
- **Correct section**: Place the resource in the appropriate type section (Books, Articles, Videos, etc.)
- **Alphabetical order**: Resources within each section are sorted alphabetically by title

### Adding Agent Skills

Link directly to a public skill source on GitHub. Verify the name and author against its SKILL.md and describe one task it helps with. Review the permissions and scripts it uses. A marketplace listing alone is insufficient.

Use `- [skill-name](https://github.com/owner/repo/tree/main/skill) by *author* — Description`.

### Checking the directory

Run `python3 -B -m unittest discover -s maintenance` from the repository root. See [resource maintenance](maintenance/README.md) for the automated review and how new public readings reach this list.

### Reporting Issues

- **Broken links**: Open an issue with the broken URL and suggested replacement
- **Incorrect information**: Open an issue or PR with the correction
- **Category suggestions**: Open an issue to discuss new categories or reorganization

## Code of Conduct

Please note that this project is released with a [Contributor Code of Conduct](code-of-conduct.md). By participating in this project you agree to abide by its terms.

## Questions?

Reach out at [hello@engleader.dev](mailto:hello@engleader.dev) or open an issue.
